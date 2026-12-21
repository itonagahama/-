"""教室PCでの出席登録（F02〜F04, F16〜F18 / 設計書 4.1 出席登録業務フロー）.

    学生証読み取り → 受付中の授業を特定 → カード判定（未登録 / 無効）
      → 履修確認 → 重複確認 → 出欠判定 → 出欠・写真を記録 → 判定結果を返す

撮影のみ失敗した場合は、出欠を登録したうえで「写真を撮影できませんでした」を返す（11.1）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time

from ..clock import Clock, from_db, to_db
from ..domain.errors import (
    CardReadError,
    DuplicateCheckinError,
    InvalidCardError,
    NoOpenSessionError,
    NotEnrolledError,
    UnregisteredCardError,
)
from ..domain.judgement import Judgement, PeriodSchedule, judge
from ..domain.status import AttendanceStatus
from ..repositories import Repositories
from .photo_service import PhotoService, PhotoStorageError
from .settings_service import SettingsService

PHOTO_FAILED_MESSAGE = "写真を撮影できませんでした"


def schedule_of(session) -> PeriodSchedule:
    def t(value):
        return time.fromisoformat(value) if value else None

    return PeriodSchedule(
        held_date=date.fromisoformat(session["held_date"]),
        start_time=t(session["start_time"]),
        second_half_start_time=t(session["second_half_start_time"]),
    )


@dataclass
class CheckinResult:
    """教室PCの判定結果画面（C2）に表示する内容."""

    student_id: str
    course_name: str
    checked_at: datetime
    first_half: AttendanceStatus
    second_half: AttendanceStatus | None
    absent_periods: list[int]
    photo_saved: bool
    repeated: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def headline(self) -> AttendanceStatus:
        """画面中央に大きく表示する区分。連続授業で1限目が欠席なら2限目の判定を表示する."""
        if self.second_half is None:
            return self.first_half
        if self.first_half != AttendanceStatus.ABSENT:
            return self.first_half
        return self.second_half

    def to_dict(self) -> dict:
        def s(status):
            return None if status is None else {"value": status.value, "label": status.label}

        return {
            "ok": True,
            "student_id": self.student_id,
            "course_name": self.course_name,
            "checked_at": self.checked_at.strftime("%H:%M:%S"),
            "headline": s(self.headline),
            "first_half": s(self.first_half),
            "second_half": s(self.second_half),
            "absent_periods": self.absent_periods,
            "photo_saved": self.photo_saved,
            "repeated": self.repeated,
            "warnings": self.warnings,
        }


class CheckinService:
    def __init__(self, repos: Repositories, clock: Clock, settings: SettingsService, photos: PhotoService):
        self.repos = repos
        self.clock = clock
        self.settings = settings
        self.photos = photos

    # ---------------------------------------------------------------- 受付中の授業（F15）
    def current_session(self, room_id: int):
        """教室で受付中（open）の授業回を返す。複数ある場合は現在時刻に最も近いもの."""
        sessions = self.repos.sessions.find_open_in_room(room_id)
        if not sessions:
            return None
        now = self.clock.now()

        def distance(s):
            start = datetime.combine(date.fromisoformat(s["held_date"]), time.fromisoformat(s["start_time"]))
            return abs((start - now).total_seconds())

        return min(sessions, key=distance)

    # ---------------------------------------------------------------- 出席登録（F03）
    def checkin(self, room_id: int, card_uid: str | None, photo: bytes | None) -> CheckinResult:
        card_uid = (card_uid or "").strip()
        if not card_uid:
            raise CardReadError()

        session = self.current_session(room_id)
        if session is None:
            raise NoOpenSessionError()

        card = self.repos.cards.find_by_uid(card_uid)
        if card is None:
            raise UnregisteredCardError()
        if card["status"] != "active":
            raise InvalidCardError()
        student_id = card["student_id"]

        now = self.clock.now()
        attendance = self.repos.attendances.get(student_id, session["session_id"])
        if attendance is None:
            # 受付開始後に履修登録された学生にも対応する
            if not self.repos.enrollments.exists(student_id, session["course_id"]):
                raise NotEnrolledError()
            self.repos.attendances.create_pending(
                student_id, session["session_id"], session["second_half_start_time"] is not None
            )
            attendance = self.repos.attendances.get(student_id, session["session_id"])

        if attendance["checked_at"] is not None:
            return self._handle_repeat(session, attendance, now)

        judgement = judge(now, schedule_of(session), self.settings.late_limit_minutes)
        return self._record(session, student_id, judgement, now, photo)

    def _record(self, session, student_id: str, judgement: Judgement, now: datetime, photo: bytes | None):
        warnings: list[str] = []
        relative_path = None
        try:
            relative_path = self.photos.store_file(session["session_id"], student_id, photo)
        except PhotoStorageError:
            warnings.append(PHOTO_FAILED_MESSAGE)

        db = self.repos.db
        try:
            with db.transaction():
                recorded = self.repos.attendances.record_checkin(
                    student_id,
                    session["session_id"],
                    judgement.first_half.value,
                    judgement.second_half.value if judgement.second_half else None,
                    to_db(now),
                    "card",
                )
                if not recorded:
                    raise DuplicateCheckinError()
                if relative_path:
                    self.photos.register(session["session_id"], student_id, relative_path)
        except Exception:
            if relative_path:
                self.photos.discard_file(relative_path)
            raise

        return CheckinResult(
            student_id=student_id,
            course_name=session["course_name"],
            checked_at=now,
            first_half=judgement.first_half,
            second_half=judgement.second_half,
            absent_periods=judgement.absent_periods,
            photo_saved=relative_path is not None,
            warnings=warnings,
        )

    def _handle_repeat(self, session, attendance, now: datetime) -> CheckinResult:
        """同一カードの再読取: 抑止時間内なら前回の結果を再表示し、それ以外は重複登録エラー."""
        checked_at = from_db(attendance["checked_at"])
        if (now - checked_at).total_seconds() > self.settings.duplicate_read_seconds:
            raise DuplicateCheckinError()
        first = AttendanceStatus(attendance["first_half_status"])
        second = AttendanceStatus(attendance["second_half_status"]) if attendance["second_half_status"] else None
        absent = [i for i, s in ((1, first), (2, second)) if s == AttendanceStatus.ABSENT]
        photo_saved = attendance["photo_id"] is not None
        return CheckinResult(
            student_id=attendance["student_id"],
            course_name=session["course_name"],
            checked_at=checked_at,
            first_half=first,
            second_half=second,
            absent_periods=absent,
            photo_saved=photo_saved,
            repeated=True,
            warnings=[] if photo_saved else [PHOTO_FAILED_MESSAGE],
        )
