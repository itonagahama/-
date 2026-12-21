"""操作ログ（設計書 12.5 / operation_logs）."""

from __future__ import annotations

from enum import Enum

from ..clock import Clock, to_db
from ..repositories import Repositories


class Operation(str, Enum):
    LOGIN = "login"
    LOGOUT = "logout"
    ATTENDANCE_CORRECTION = "attendance_correction"
    PHOTO_VIEW = "photo_view"
    STUDENT_REGISTER = "student_register"
    CARD_REGISTER = "card_register"
    RULE_CHANGE = "rule_change"
    DATA_EXPORT = "data_export"
    PHOTO_DELETE = "photo_delete"


class AuditService:
    def __init__(self, repos: Repositories, clock: Clock):
        self.repos = repos
        self.clock = clock

    def log(self, user_id: int | None, operation: Operation, detail: str | None = None) -> None:
        if detail is not None:
            detail = detail[:500]
        self.repos.logs.add(user_id, operation.value, detail, to_db(self.clock.now()))

    def recent(self, limit: int = 200):
        return self.repos.logs.list_recent(limit)
