"""教師用画面（PC）: T2 ホーム / T3 授業管理 / T4 出欠一覧 / T5 出欠詳細・修正 / T6 出欠集計."""

from __future__ import annotations

from flask import Blueprint, Response, flash, g, redirect, render_template, request, send_file, url_for

from ...domain.errors import ValidationError
from ...domain.status import CORRECTABLE_STATUSES
from ..security import current_principal, login_required

bp = Blueprint("teacher", __name__, url_prefix="/teacher")

STAFF = ("teacher", "admin")


@bp.get("/")
@login_required(*STAFF)
def home():
    """T2 ホーム: 本日の担当授業カード."""
    today = g.services.clock.now().date()
    sessions = g.services.reports.teacher_home(current_principal(), today)
    return render_template("teacher/home.html", today=today, sessions=sessions)


@bp.get("/courses")
@login_required(*STAFF)
def courses():
    """T3 授業管理: 担当授業・開催日・時限の選択."""
    principal = current_principal()
    course_list = g.services.reports.manageable_courses(principal)
    selected = request.args.get("course_id", type=int)
    if selected is None and course_list:
        selected = course_list[0]["course_id"]
    course = sessions = None
    if selected is not None:
        course, sessions = g.services.reports.course_sessions(principal, selected)
    return render_template("teacher/courses.html", courses=course_list, course=course, sessions=sessions)


@bp.post("/sessions/<int:session_id>/open")
@login_required(*STAFF)
def open_session(session_id: int):
    count = g.services.reception.open(current_principal(), session_id)
    flash(f"出席受付を開始しました（履修者 {count} 名）", "success")
    return redirect(request.form.get("next") or url_for("teacher.roster", session_id=session_id))


@bp.post("/sessions/<int:session_id>/close")
@login_required(*STAFF)
def close_session(session_id: int):
    changed = g.services.reception.close(current_principal(), session_id)
    flash(f"出欠を確定しました（未判定 {changed} 時限を欠席に変更）", "success")
    return redirect(url_for("teacher.roster", session_id=session_id))


@bp.get("/sessions/<int:session_id>")
@login_required(*STAFF)
def roster(session_id: int):
    """T4 出欠一覧."""
    data = g.services.reports.session_roster(current_principal(), session_id)
    return render_template("teacher/roster.html", **data)


@bp.route("/sessions/<int:session_id>/students/<student_id>", methods=["GET", "POST"])
@login_required(*STAFF)
def detail(session_id: int, student_id: str):
    """T5 出欠詳細・修正. 保存失敗時は入力内容を保持してT5に留まる."""
    principal = current_principal()
    form = {"target_half": "1", "after_status": "", "reason": ""}
    error = None
    if request.method == "POST":
        form = {k: request.form.get(k, "") for k in form}
        try:
            g.services.corrections.correct(
                principal,
                student_id,
                session_id,
                int(form["target_half"] or 1),
                form["after_status"],
                form["reason"],
            )
        except ValidationError as err:
            error = err.message
        else:
            flash("出欠情報を修正しました", "success")
            return redirect(url_for("teacher.detail", session_id=session_id, student_id=student_id))
    data = g.services.reports.attendance_detail(principal, student_id, session_id)
    return render_template(
        "teacher/detail.html", statuses=CORRECTABLE_STATUSES, form=form, error=error, **data
    ), (400 if error else 200)


@bp.get("/photos/<int:photo_id>")
@login_required(*STAFF)
def photo(photo_id: int):
    """顔写真の表示（閲覧権限の確認と操作ログ記録を伴う）。ダウンロードはさせない."""
    path = g.services.photos.open_for_view(current_principal(), photo_id)
    response = send_file(path, max_age=0)
    response.headers["Content-Disposition"] = "inline"
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/courses/<int:course_id>/summary")
@login_required(*STAFF)
def summary(course_id: int):
    """T6 出欠集計."""
    data = g.services.reports.course_summary(current_principal(), course_id)
    return render_template("teacher/summary.html", **data)


@bp.post("/courses/<int:course_id>/summary.csv")
@login_required(*STAFF)
def summary_csv(course_id: int):
    filename, body = g.services.reports.export_course_summary_csv(current_principal(), course_id)
    return Response(
        body,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
