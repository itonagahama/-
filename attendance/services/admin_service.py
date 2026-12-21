"""管理者によるマスタ管理（設計書 10章・14.1・14.3・14.4）.

学生・教員・カード・講義・時間割（授業回）・履修・学科・クラス・教室を管理する。
"""

from __future__ import annotations

import re
from datetime import date, time

from ..clock import Clock, to_db
from ..domain.errors import NotFoundError, ValidationError
from ..repositories import Repositories
from .audit_service import AuditService, Operation
from .auth_service import hash_password
from .authorization import AuthorizationService
from .principal import Principal

MIN_PASSWORD_LENGTH = 8
_CARD_UID_PATTERN = re.compile(r"^[0-9A-Fa-f]{8,32}$")


def _require_text(value: str | None, label: str, max_length: int) -> str:
    value = (value or "").strip()
    if not value:
        raise ValidationError(f"{label}を入力してください")
    if len(value) > max_length:
        raise ValidationError(f"{label}は{max_length}文字以内で入力してください")
    return value


def _require_password(password: str | None) -> str:
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(f"パスワードは{MIN_PASSWORD_LENGTH}文字以上で入力してください")
    return password


def normalize_card_uid(card_uid: str | None) -> str:
    """PaSoRi で読み取ったカード固有ID（IDm 等）を大文字16進に正規化する."""
    uid = (card_uid or "").strip().replace(" ", "").replace(":", "").upper()
    if not _CARD_UID_PATTERN.match(uid):
        raise ValidationError("カード固有IDは8〜32桁の16進数で入力してください")
    return uid


def _parse_time(value: str | None, label: str, required: bool = True) -> str | None:
    value = (value or "").strip()
    if not value:
        if required:
            raise ValidationError(f"{label}を入力してください")
        return None
    try:
        return time.fromisoformat(value).strftime("%H:%M:%S")
    except ValueError:
        raise ValidationError(f"{label}の形式が不正です（例: 09:00）") from None


class AdminService:
    def __init__(self, repos: Repositories, clock: Clock, audit: AuditService, authz: AuthorizationService):
        self.repos = repos
        self.clock = clock
        self.audit = audit
        self.authz = authz

    # ---------------------------------------------------------------- 学科・クラス・教室
    def add_department(self, principal: Principal, name: str) -> int:
        self.authz.require_admin(principal)
        return self.repos.departments.add(_require_text(name, "学科名", 100))

    def add_class(self, principal: Principal, department_id: int, school_year: int, grade: int, class_name: str) -> int:
        self.authz.require_admin(principal)
        return self.repos.classes.add(department_id, school_year, grade, _require_text(class_name, "組名", 20))

    def add_room(self, principal: Principal, name: str) -> int:
        self.authz.require_admin(principal)
        return self.repos.rooms.add(_require_text(name, "教室名", 50))

    # ---------------------------------------------------------------- 利用者
    def register_student(self, principal: Principal, student_id: str, name: str, class_id: int, password: str) -> str:
        """学生を登録する。利用者IDは学籍番号と同じ値を用いる."""
        self.authz.require_admin(principal)
        student_id = _require_text(student_id, "学籍番号", 20)
        name = _require_text(name, "氏名", 100)
        _require_password(password)
        if self.repos.users.find_by_login_id(student_id) is not None:
            raise ValidationError("この学籍番号は既に登録されています")
        with self.repos.db.transaction():
            user_id = self.repos.users.add(student_id, hash_password(password), name, "student")
            self.repos.students.add(student_id, user_id, class_id)
            self.audit.log(principal.user_id, Operation.STUDENT_REGISTER, f"student={student_id}")
        return student_id

    def register_staff(self, principal: Principal, login_id: str, name: str, password: str, role: str) -> int:
        """教師または管理者の利用者IDを発行する."""
        self.authz.require_admin(principal)
        if role not in ("teacher", "admin"):
            raise ValidationError("ロールが不正です")
        login_id = _require_text(login_id, "利用者ID", 255)
        name = _require_text(name, "氏名", 100)
        _require_password(password)
        if self.repos.users.find_by_login_id(login_id) is not None:
            raise ValidationError("この利用者IDは既に使われています")
        with self.repos.db.transaction():
            user_id = self.repos.users.add(login_id, hash_password(password), name, role)
            if role == "teacher":
                self.repos.teachers.add(user_id)
        return user_id

    def set_user_active(self, principal: Principal, user_id: int, active: bool) -> None:
        """卒業・退職時に利用者を無効化する（14.3 年度更新）."""
        self.authz.require_admin(principal)
        if self.repos.users.get(user_id) is None:
            raise NotFoundError("利用者が見つかりません")
        if user_id == principal.user_id and not active:
            raise ValidationError("自分自身は無効化できません")
        self.repos.users.set_active(user_id, active)

    def reset_password(self, principal: Principal, user_id: int, password: str) -> None:
        self.authz.require_admin(principal)
        if self.repos.users.get(user_id) is None:
            raise NotFoundError("利用者が見つかりません")
        self.repos.users.set_password_hash(user_id, hash_password(_require_password(password)))

    def change_student_class(self, principal: Principal, student_id: str, class_id: int) -> None:
        """年度更新時のクラス変更（カードはそのまま引き継ぐ）."""
        self.authz.require_admin(principal)
        if self.repos.students.get(student_id) is None:
            raise NotFoundError("学生が見つかりません")
        self.repos.students.update_class(student_id, class_id)

    # ---------------------------------------------------------------- 学生証（14.4）
    def register_card(self, principal: Principal, student_id: str, card_uid: str) -> int:
        """学生証を登録する。既に有効なカードがあれば無効化してから新カードを紐付ける（再発行）."""
        self.authz.require_admin(principal)
        uid = normalize_card_uid(card_uid)
        if self.repos.students.get(student_id) is None:
            raise NotFoundError("学生が見つかりません")
        if self.repos.cards.find_by_uid(uid) is not None:
            raise ValidationError("このカードは既に登録されています")
        now = to_db(self.clock.now())
        with self.repos.db.transaction():
            old = self.repos.cards.find_active_by_student(student_id)
            if old is not None:
                self.repos.cards.invalidate(old["card_id"], now)
            card_id = self.repos.cards.add(student_id, uid, now)
            detail = f"student={student_id} card={uid}"
            if old is not None:
                detail += f" (reissue: invalidated {old['card_uid']})"
            self.audit.log(principal.user_id, Operation.CARD_REGISTER, detail)
        return card_id

    def invalidate_card(self, principal: Principal, card_id: int) -> None:
        """紛失時などにカードを無効化する。無効カードでの受付は拒否される."""
        self.authz.require_admin(principal)
        self.repos.cards.invalidate(card_id, to_db(self.clock.now()))
        self.audit.log(principal.user_id, Operation.CARD_REGISTER, f"invalidate card_id={card_id}")

    # ---------------------------------------------------------------- 講義・時間割・履修
    def add_course(self, principal: Principal, name: str, teacher_id: int, year: int, term: str) -> int:
        self.authz.require_admin(principal)
        return self.repos.courses.add(_require_text(name, "講義名", 200), teacher_id, year, _require_text(term, "学期", 10))

    def add_session(
        self,
        principal: Principal,
        course_id: int,
        held_date: str,
        start_time: str,
        end_time: str,
        room_id: int,
        second_half_start_time: str | None = None,
    ) -> int:
        """授業回を登録する。後半開始時刻を指定すると連続授業になる."""
        self.authz.require_admin(principal)
        if self.repos.courses.get(course_id) is None:
            raise NotFoundError("講義が見つかりません")
        try:
            held = date.fromisoformat((held_date or "").strip()).isoformat()
        except ValueError:
            raise ValidationError("開催日の形式が不正です（例: 2026-04-10）") from None
        start = _parse_time(start_time, "開始時刻")
        second = _parse_time(second_half_start_time, "後半開始時刻", required=False)
        end = _parse_time(end_time, "終了時刻")
        if not start < end:
            raise ValidationError("終了時刻は開始時刻より後にしてください")
        if second is not None and not start < second < end:
            raise ValidationError("後半開始時刻は開始時刻と終了時刻の間にしてください")
        session_no = self.repos.sessions.next_session_no(course_id)
        return self.repos.sessions.add(course_id, session_no, held, start, second, end, room_id)

    def enroll(self, principal: Principal, student_id: str, course_id: int) -> None:
        self.authz.require_admin(principal)
        if self.repos.students.get(student_id) is None:
            raise NotFoundError("学生が見つかりません")
        if self.repos.courses.get(course_id) is None:
            raise NotFoundError("講義が見つかりません")
        self.repos.enrollments.add(student_id, course_id)

    def unenroll(self, principal: Principal, student_id: str, course_id: int) -> None:
        self.authz.require_admin(principal)
        self.repos.enrollments.remove(student_id, course_id)
