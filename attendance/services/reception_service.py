"""出席受付の開始と出欠確定（設計書 3.4 / 14.2）.

* 受付開始: 履修者の出欠行を作成し、対象時限を未判定（pending）にする。授業回は open
* 出欠確定: 未判定の時限のみ欠席にし、教師等が確定した区分は保持する。授業回は closed
"""

from __future__ import annotations

from ..domain.errors import InvalidStateError
from ..repositories import Repositories
from .authorization import AuthorizationService
from .principal import Principal


class ReceptionService:
    def __init__(self, repos: Repositories, authz: AuthorizationService):
        self.repos = repos
        self.authz = authz

    def open(self, principal: Principal, session_id: int) -> int:
        session = self.authz.require_session_manager(principal, session_id)
        if session["status"] == "closed":
            raise InvalidStateError("出欠確定済みの授業は受付を再開できません")
        consecutive = session["second_half_start_time"] is not None
        students = self.repos.enrollments.list_students(session["course_id"])
        with self.repos.db.transaction():
            for student in students:
                self.repos.attendances.create_pending(student["student_id"], session_id, consecutive)
            self.repos.sessions.set_status(session_id, "open")
        return len(students)

    def close(self, principal: Principal, session_id: int) -> int:
        """出欠を確定し、欠席にした時限数を返す."""
        session = self.authz.require_session_manager(principal, session_id)
        if session["status"] != "open":
            raise InvalidStateError("受付中の授業のみ出欠を確定できます")
        with self.repos.db.transaction():
            changed = self.repos.attendances.finalize_pending(session_id)
            self.repos.sessions.set_status(session_id, "closed")
        return changed
