"""管理者画面: 学生・カード・教員・講義・時間割・履修・マスタ・システム設定・操作ログ."""

from __future__ import annotations

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ...domain.errors import NotFoundError, ValidationError
from ...services.settings_service import DEFINITIONS
from ..security import current_principal, login_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _form_int(name: str) -> int:
    value = request.form.get(name, type=int)
    if value is None:
        raise ValidationError("入力内容に誤りがあります")
    return value


def _run(action, success: str, endpoint: str, **values):
    """管理操作を実行し、結果をフラッシュメッセージで表示して一覧へ戻る."""
    try:
        action()
    except (ValidationError, NotFoundError) as err:
        flash(err.message, "error")
    else:
        flash(success, "success")
    return redirect(url_for(endpoint, **values))


@bp.get("/")
@login_required("admin")
def home():
    repos = g.services.repos
    return render_template(
        "admin/home.html",
        student_count=len(repos.students.list()),
        course_count=len(repos.courses.list()),
        logs=g.services.audit.recent(10),
    )


# ---------------------------------------------------------------- 学生・カード
@bp.get("/students")
@login_required("admin")
def students():
    repos = g.services.repos
    rows = []
    for s in repos.students.list():
        rows.append({"student": s, "card": repos.cards.find_active_by_student(s["student_id"])})
    return render_template("admin/students.html", rows=rows, classes=repos.classes.list())


@bp.post("/students")
@login_required("admin")
def add_student():
    p = current_principal()
    f = request.form
    return _run(
        lambda: g.services.admin.register_student(p, f.get("student_id"), f.get("name"), _form_int("class_id"), f.get("password")),
        "学生を登録しました",
        "admin.students",
    )


@bp.get("/students/<student_id>")
@login_required("admin")
def student_detail(student_id: str):
    repos = g.services.repos
    student = repos.students.get(student_id)
    if student is None:
        raise NotFoundError("学生が見つかりません")
    return render_template(
        "admin/student_detail.html",
        student=student,
        cards=repos.cards.list_by_student(student_id),
        courses=repos.courses.list_by_student(student_id),
        all_courses=repos.courses.list(),
        classes=repos.classes.list(),
    )


@bp.post("/students/<student_id>/cards")
@login_required("admin")
def add_card(student_id: str):
    p = current_principal()
    return _run(
        lambda: g.services.admin.register_card(p, student_id, request.form.get("card_uid")),
        "学生証を登録しました（旧カードがある場合は無効化しました）",
        "admin.student_detail",
        student_id=student_id,
    )


@bp.post("/cards/<int:card_id>/invalidate")
@login_required("admin")
def invalidate_card(card_id: int):
    p = current_principal()
    student_id = request.form.get("student_id", "")
    return _run(
        lambda: g.services.admin.invalidate_card(p, card_id),
        "学生証を無効化しました",
        "admin.student_detail",
        student_id=student_id,
    )


@bp.post("/students/<student_id>/class")
@login_required("admin")
def change_class(student_id: str):
    p = current_principal()
    return _run(
        lambda: g.services.admin.change_student_class(p, student_id, _form_int("class_id")),
        "所属クラスを変更しました",
        "admin.student_detail",
        student_id=student_id,
    )


@bp.post("/students/<student_id>/enrollments")
@login_required("admin")
def enroll(student_id: str):
    p = current_principal()
    return _run(
        lambda: g.services.admin.enroll(p, student_id, _form_int("course_id")),
        "履修登録しました",
        "admin.student_detail",
        student_id=student_id,
    )


@bp.post("/students/<student_id>/enrollments/<int:course_id>/delete")
@login_required("admin")
def unenroll(student_id: str, course_id: int):
    p = current_principal()
    return _run(
        lambda: g.services.admin.unenroll(p, student_id, course_id),
        "履修登録を解除しました",
        "admin.student_detail",
        student_id=student_id,
    )


# ---------------------------------------------------------------- 利用者（教員・管理者）
@bp.get("/users")
@login_required("admin")
def users():
    repos = g.services.repos
    return render_template(
        "admin/users.html",
        teachers=repos.users.list_by_role("teacher"),
        admins=repos.users.list_by_role("admin"),
        students=repos.users.list_by_role("student"),
    )


@bp.post("/users")
@login_required("admin")
def add_user():
    p = current_principal()
    f = request.form
    return _run(
        lambda: g.services.admin.register_staff(p, f.get("login_id"), f.get("name"), f.get("password"), f.get("role")),
        "利用者IDを発行しました",
        "admin.users",
    )


@bp.post("/users/<int:user_id>/active")
@login_required("admin")
def set_active(user_id: int):
    p = current_principal()
    active = request.form.get("active") == "1"
    return _run(
        lambda: g.services.admin.set_user_active(p, user_id, active),
        "有効にしました" if active else "無効にしました",
        "admin.users",
    )


@bp.post("/users/<int:user_id>/password")
@login_required("admin")
def reset_password(user_id: int):
    p = current_principal()
    return _run(
        lambda: g.services.admin.reset_password(p, user_id, request.form.get("password")),
        "パスワードを再設定しました",
        "admin.users",
    )


# ---------------------------------------------------------------- 講義・時間割
@bp.get("/courses")
@login_required("admin")
def courses():
    repos = g.services.repos
    return render_template(
        "admin/courses.html", courses=repos.courses.list(), teachers=repos.teachers.list()
    )


@bp.post("/courses")
@login_required("admin")
def add_course():
    p = current_principal()
    f = request.form
    return _run(
        lambda: g.services.admin.add_course(p, f.get("name"), _form_int("teacher_id"), _form_int("year"), f.get("term")),
        "講義を登録しました",
        "admin.courses",
    )


@bp.get("/courses/<int:course_id>")
@login_required("admin")
def course_detail(course_id: int):
    repos = g.services.repos
    course = repos.courses.get(course_id)
    if course is None:
        raise NotFoundError("講義が見つかりません")
    return render_template(
        "admin/course_detail.html",
        course=course,
        sessions=repos.sessions.list_by_course(course_id),
        students=repos.enrollments.list_students(course_id),
        rooms=repos.rooms.list(),
    )


@bp.post("/courses/<int:course_id>/sessions")
@login_required("admin")
def add_session(course_id: int):
    p = current_principal()
    f = request.form
    return _run(
        lambda: g.services.admin.add_session(
            p, course_id, f.get("held_date"), f.get("start_time"), f.get("end_time"),
            _form_int("room_id"), f.get("second_half_start_time"),
        ),
        "授業回を登録しました",
        "admin.course_detail",
        course_id=course_id,
    )


# ---------------------------------------------------------------- マスタ
@bp.get("/masters")
@login_required("admin")
def masters():
    repos = g.services.repos
    return render_template(
        "admin/masters.html",
        departments=repos.departments.list(),
        classes=repos.classes.list(),
        rooms=repos.rooms.list(),
    )


@bp.post("/masters/departments")
@login_required("admin")
def add_department():
    p = current_principal()
    return _run(lambda: g.services.admin.add_department(p, request.form.get("name")), "学科を登録しました", "admin.masters")


@bp.post("/masters/classes")
@login_required("admin")
def add_class():
    p = current_principal()
    f = request.form
    return _run(
        lambda: g.services.admin.add_class(
            p, _form_int("department_id"), _form_int("school_year"), _form_int("grade"), f.get("class_name")
        ),
        "クラスを登録しました",
        "admin.masters",
    )


@bp.post("/masters/rooms")
@login_required("admin")
def add_room():
    p = current_principal()
    return _run(lambda: g.services.admin.add_room(p, request.form.get("name")), "教室を登録しました", "admin.masters")


# ---------------------------------------------------------------- 設定・ログ・写真
@bp.get("/settings")
@login_required("admin")
def settings():
    return render_template("admin/settings.html", settings=g.services.settings.list(), definitions=DEFINITIONS)


@bp.post("/settings")
@login_required("admin")
def update_settings():
    p = current_principal()

    def action():
        for key in DEFINITIONS:
            if key in request.form:
                g.services.settings.update(p.user_id, key, request.form[key])

    return _run(action, "設定を保存しました", "admin.settings")


@bp.get("/logs")
@login_required("admin")
def logs():
    return render_template("admin/logs.html", logs=g.services.audit.recent(300))


@bp.post("/photos/purge")
@login_required("admin")
def purge_photos():
    count = g.services.photos.purge_expired()
    flash(f"保存期限を過ぎた顔写真を {count} 件削除しました", "success")
    return redirect(url_for("admin.settings"))
