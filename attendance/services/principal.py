"""ログイン中の利用者を表す値オブジェクト."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    user_id: int
    login_id: str
    name: str
    role: str  # student / teacher / admin
    student_id: str | None = None
    teacher_id: int | None = None

    @property
    def is_student(self) -> bool:
        return self.role == "student"

    @property
    def is_teacher(self) -> bool:
        return self.role == "teacher"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
