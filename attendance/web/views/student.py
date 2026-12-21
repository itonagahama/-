"""学生用画面（スマートフォン）: S2 授業選択 / S3 出席履歴（F10・F11）."""

from __future__ import annotations

from flask import Blueprint, g, render_template

from ..security import current_principal, login_required

bp = Blueprint("student", __name__, url_prefix="/student")


@bp.get("/")
@login_required("student")
def home():
    principal = current_principal()
    today = g.services.clock.now().date()
    timetable = g.services.reports.student_timetable(principal, today)
    courses = g.services.reports.student_courses(principal)
    return render_template("student/home.html", today=today, timetable=timetable, courses=courses)


@bp.get("/courses/<int:course_id>")
@login_required("student")
def history(course_id: int):
    data = g.services.reports.student_history(current_principal(), course_id)
    return render_template("student/history.html", **data)
