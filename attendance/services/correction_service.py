"""出欠情報の修正（F13 / 設計書 4.2 教師による修正フロー）.

カード忘れ・読み取り失敗・早退・公欠などを教師（または管理者）が手動で記録する。
修正理由は必須とし、出欠情報と修正履歴（attendance_corrections）を同一トランザクションで保存する。
"""

from __future__ import annotations

from ..clock import Clock, to_db
from ..domain.errors import NotFoundError, ValidationError
from ..domain.status import CORRECTABLE_STATUSES, AttendanceStatus
from ..repositories import Repositories
from .audit_service import AuditService, Operation
from .authorization import AuthorizationService
from .principal import Principal

MAX_REASON_LENGTH = 500


class CorrectionService:
    def __init__(self, repos: Repositories, clock: Clock, audit: AuditService, authz: AuthorizationService):
        self.repos = repos
        self.clock = clock
        self.audit = audit
        self.authz = authz

    def correct(
        self,
        principal: Principal,
        student_id: str,
        session_id: int,
        target_half: int,
        after_status: str,
        reason: str,
    ) -> int:
        session = self.authz.require_session_manager(principal, session_id)
        attendance = self.repos.attendances.get(student_id, session_id)
        if attendance is None:
            raise NotFoundError("出欠情報が見つかりません。先に受付を開始してください")

        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("修正理由を入力してください")
        if len(reason) > MAX_REASON_LENGTH:
            raise ValidationError(f"修正理由は{MAX_REASON_LENGTH}文字以内で入力してください")

        try:
            after = AttendanceStatus(after_status)
        except ValueError:
            raise ValidationError("修正後の出欠区分を選択してください") from None
        if after not in CORRECTABLE_STATUSES:
            raise ValidationError("修正後の出欠区分を選択してください")

        if target_half not in (1, 2):
            raise ValidationError("修正対象の時限が不正です")
        if target_half == 2 and session["second_half_start_time"] is None:
            raise ValidationError("通常授業には後半の時限がありません")

        column = "first_half_status" if target_half == 1 else "second_half_status"
        before = attendance[column]
        if before == after.value:
            raise ValidationError("修正前と同じ出欠区分です")

        with self.repos.db.transaction():
            self.repos.attendances.update_status(student_id, session_id, target_half, after.value, "manual")
            correction_id = self.repos.corrections.add(
                student_id,
                session_id,
                target_half,
                before,
                after.value,
                reason,
                principal.user_id,
                to_db(self.clock.now()),
            )
            self.audit.log(
                principal.user_id,
                Operation.ATTENDANCE_CORRECTION,
                f"student={student_id} session={session_id} half={target_half} {before}->{after.value}",
            )
        return correction_id

    def history(self, principal: Principal, student_id: str, session_id: int):
        self.authz.require_session_manager(principal, session_id)
        return self.repos.corrections.list_for(student_id, session_id)
