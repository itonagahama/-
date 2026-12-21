"""出欠状況の参照と欠課時数の集計（F09〜F12, F14 / 画面 S2・S3・T2・T4・T5・T6）."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, timedelta

from ..domain.absence import AbsenceSummary, summarize
from ..domain.errors import NotFoundError
from ..repositories import Repositories
from .audit_service import AuditService, Operation
from .authorization import AuthorizationService
from .principal import Principal
from .settings_service import SettingsService


def period_statuses(rows) -> list[str]:
    """出欠行の列を時限ごとの区分の列に展開する（連続授業は2時限分）."""
    result = []
    for row in rows:
        result.append(row["first_half_status"])
        if row["second_half_status"] is not None:
            result.append(row["second_half_status"])
    return result


@dataclass
class SessionCounts:
    present: int = 0
    late: int = 0
    absent: int = 0
    early_leave: int = 0
    excused: int = 0
    pending: int = 0

    @property
    def total(self) -> int:
        return self.present + self.late + self.absent + self.early_leave + self.excused + self.pending

    @classmethod
    def of(cls, rows) -> "SessionCounts":
        counts = cls()
        for status in period_statuses(rows):
            setattr(counts, status, getattr(counts, status) + 1)
        return counts


class ReportService:
    def __init__(
        self,
        repos: Repositories,
        settings: SettingsService,
        audit: AuditService,
        authz: AuthorizationService,
    ):
        self.repos = repos
        self.settings = settings
        self.audit = audit
        self.authz = authz

    def _summary(self, rows) -> AbsenceSummary:
        return summarize(period_statuses(rows), self.settings.absence_conversion_count)

    # ================================================================ 学生向け（S2・S3）
    def student_courses(self, principal: Principal):
        """履修講義と科目ごとの累積欠課時数（F11）."""
        self.authz.require_role(principal, "student")
        result = []
        for course in self.repos.courses.list_by_student(principal.student_id):
            rows = self.repos.attendances.list_by_student_course(principal.student_id, course["course_id"])
            result.append({"course": course, "summary": self._summary(rows)})
        return result

    def student_timetable(self, principal: Principal, today: date):
        """今日の授業と週間時間割（S2）."""
        self.authz.require_role(principal, "student")
        monday = today - timedelta(days=today.weekday())
        sessions = self.repos.sessions.list_for_student_between(
            principal.student_id, monday, monday + timedelta(days=6)
        )
        week = {monday + timedelta(days=i): [] for i in range(7)}
        for s in sessions:
            week[date.fromisoformat(s["held_date"])].append(s)
        return {"today": week.get(today, []), "week": week}

    def student_history(self, principal: Principal, course_id: int):
        """出欠状況一覧と累積欠課時数（S3 / F10・F11）."""
        course = self.authz.require_own_course(principal, course_id)
        rows = self.repos.attendances.list_by_student_course(principal.student_id, course_id)
        return {"course": course, "rows": rows, "summary": self._summary(rows)}

    # ================================================================ 教師向け（T2〜T6）
    def teacher_home(self, principal: Principal, today: date):
        """本日の担当授業と出席・遅刻・欠席人数（T2）."""
        self.authz.require_role(principal, "teacher", "admin")
        teacher_id = principal.teacher_id if principal.is_teacher else None
        result = []
        for session in self.repos.sessions.list_on_date(today, teacher_id):
            rows = self.repos.attendances.list_by_session(session["session_id"])
            enrolled = len(self.repos.enrollments.list_students(session["course_id"]))
            result.append({"session": session, "counts": SessionCounts.of(rows), "enrolled": enrolled})
        return result

    def manageable_courses(self, principal: Principal):
        self.authz.require_role(principal, "teacher", "admin")
        if principal.is_admin:
            return self.repos.courses.list()
        return self.repos.courses.list_by_teacher(principal.teacher_id)

    def course_sessions(self, principal: Principal, course_id: int):
        course = self.authz.require_course_manager(principal, course_id)
        return course, self.repos.sessions.list_by_course(course_id)

    def session_roster(self, principal: Principal, session_id: int):
        """クラス名簿・出欠一覧（T4 / F12・F14）."""
        session = self.authz.require_session_manager(principal, session_id)
        rows = self.repos.attendances.list_by_session(session_id)
        return {"session": session, "rows": rows, "counts": SessionCounts.of(rows)}

    def attendance_detail(self, principal: Principal, student_id: str, session_id: int):
        """出欠詳細（T5）: 打刻時刻・顔写真・修正履歴."""
        session = self.authz.require_session_manager(principal, session_id)
        attendance = self.repos.attendances.get(student_id, session_id)
        if attendance is None:
            raise NotFoundError("出欠情報が見つかりません")
        return {
            "session": session,
            "student": self.repos.students.get(student_id),
            "attendance": attendance,
            "photo": self.repos.photos.find(student_id, session_id),
            "corrections": self.repos.corrections.list_for(student_id, session_id),
        }

    def course_summary(self, principal: Principal, course_id: int):
        """出欠集計（T6 / F09）: 学生ごとの累積欠課時数."""
        course = self.authz.require_course_manager(principal, course_id)
        rows = self.repos.attendances.list_by_course(course_id)
        by_student: dict[str, list] = {}
        for row in rows:
            by_student.setdefault(row["student_id"], []).append(row)
        result = []
        for student in self.repos.enrollments.list_students(course_id):
            summary = self._summary(by_student.get(student["student_id"], []))
            result.append({"student": student, "summary": summary})
        return {"course": course, "students": result, "conversion_count": self.settings.absence_conversion_count}

    def export_course_summary_csv(self, principal: Principal, course_id: int) -> tuple[str, str]:
        """出欠集計をCSVで出力する（データ出力は操作ログに残す）."""
        data = self.course_summary(principal, course_id)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["学籍番号", "氏名", "出席", "遅刻", "早退", "欠席", "公欠", "換算欠課", "累積欠課時数"])
        for item in data["students"]:
            s = item["summary"]
            writer.writerow([
                item["student"]["student_id"], item["student"]["name"], s.present, s.late,
                s.early_leave, s.absent, s.excused, s.converted_hours, s.total_absence_hours,
            ])
        self.audit.log(principal.user_id, Operation.DATA_EXPORT, f"course_summary course={course_id}")
        filename = f"attendance_summary_course{course_id}.csv"
        return filename, "\ufeff" + buf.getvalue()  # Excel で文字化けしないよう BOM を付ける

