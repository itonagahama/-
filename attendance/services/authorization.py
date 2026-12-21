"""認可（設計書 10.1 ロール一覧 / 12.2）.

画面（URL）ごとではなく「データ」に対して権限を確認するため、URLを直接入力した場合も拒否できる。

* 学生   : 自身の出欠のみ閲覧可
* 教師   : 担当授業のみ閲覧・修正可（顔写真の閲覧を含む）
* 管理者 : 全授業を閲覧・修正可、マスタ管理・システム設定可
"""

from __future__ import annotations

from ..domain.errors import NotFoundError, PermissionDeniedError
from ..repositories import Repositories
from .principal import Principal


class AuthorizationService:
    def __init__(self, repos: Repositories):
        self.repos = repos

    def require_role(self, principal: Principal | None, *roles: str) -> None:
        if principal is None or principal.role not in roles:
            raise PermissionDeniedError()

    def require_admin(self, principal: Principal | None) -> None:
        self.require_role(principal, "admin")

    def require_course_manager(self, principal: Principal | None, course_id: int):
        """担当教師または管理者であることを確認し、講義を返す."""
        self.require_role(principal, "teacher", "admin")
        course = self.repos.courses.get(course_id)
        if course is None:
            raise NotFoundError("講義が見つかりません")
        if principal.is_teacher and course["teacher_id"] != principal.teacher_id:
            raise PermissionDeniedError("担当外の授業は閲覧・修正できません")
        return course

    def require_session_manager(self, principal: Principal | None, session_id: int):
        session = self.repos.sessions.get(session_id)
        if session is None:
            raise NotFoundError("授業回が見つかりません")
        self.require_course_manager(principal, session["course_id"])
        return session

    def require_own_course(self, principal: Principal | None, course_id: int):
        """学生が自身の履修講義を参照することを確認する."""
        self.require_role(principal, "student")
        course = self.repos.courses.get(course_id)
        if course is None or not self.repos.enrollments.exists(principal.student_id, course_id):
            raise PermissionDeniedError("履修していない授業は閲覧できません")
        return course
