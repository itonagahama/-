"""利用者認証（F01 / 設計書 12.1）."""

from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash

from ..domain.errors import AuthenticationError
from ..repositories import Repositories
from .audit_service import AuditService, Operation
from .principal import Principal

# 存在しない利用者IDでも照合時間を揃えるためのダミーハッシュ
_DUMMY_HASH = generate_password_hash("dummy-password")


def hash_password(password: str) -> str:
    """ソルト付きのパスワードハッシュを生成する（平文では保存しない）."""
    return generate_password_hash(password)


class AuthService:
    def __init__(self, repos: Repositories, audit: AuditService):
        self.repos = repos
        self.audit = audit

    def authenticate(self, login_id: str, password: str) -> Principal:
        login_id = (login_id or "").strip()
        user = self.repos.users.find_by_login_id(login_id) if login_id else None
        if user is None:
            check_password_hash(_DUMMY_HASH, password or "")
            raise AuthenticationError()
        if not check_password_hash(user["password_hash"], password or "") or not user["is_active"]:
            raise AuthenticationError()
        principal = self.load_principal(user["user_id"])
        self.audit.log(principal.user_id, Operation.LOGIN, f"role={principal.role}")
        return principal

    def logout(self, principal: Principal) -> None:
        self.audit.log(principal.user_id, Operation.LOGOUT)

    def load_principal(self, user_id: int) -> Principal | None:
        user = self.repos.users.get(user_id)
        if user is None or not user["is_active"]:
            return None
        student_id = teacher_id = None
        if user["role"] == "student":
            student = self.repos.students.find_by_user_id(user_id)
            student_id = student["student_id"] if student else None
        elif user["role"] == "teacher":
            teacher = self.repos.teachers.find_by_user_id(user_id)
            teacher_id = teacher["teacher_id"] if teacher else None
        return Principal(
            user_id=user["user_id"],
            login_id=user["login_id"],
            name=user["name"],
            role=user["role"],
            student_id=student_id,
            teacher_id=teacher_id,
        )
