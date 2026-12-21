"""S1 / T1 ログイン画面（F01 利用者認証）."""

from __future__ import annotations

from urllib.parse import urlparse

from flask import Blueprint, g, redirect, render_template, request, url_for

from ...domain.errors import AuthenticationError
from .. import security

bp = Blueprint("auth", __name__)


def _safe_next(target: str | None) -> str | None:
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/"):
        return None
    return target


@bp.get("/")
def index():
    principal = security.current_principal()
    if principal is None:
        return redirect(url_for("auth.login"))
    return redirect(url_for(security.home_endpoint(principal)))


@bp.route("/login", methods=["GET", "POST"])
def login():
    kind = request.values.get("kind", "staff")
    error = None
    login_id = ""
    if request.method == "POST":
        login_id = request.form.get("login_id", "")
        try:
            principal = g.services.auth.authenticate(login_id, request.form.get("password", ""))
        except AuthenticationError as err:
            error = err  # 認証失敗時はログイン画面に留まる
        else:
            security.login_user(principal)
            target = _safe_next(request.form.get("next"))
            return redirect(target or url_for(security.home_endpoint(principal)))
    template = "auth/login_student.html" if kind == "student" else "auth/login_staff.html"
    return render_template(template, error=error, login_id=login_id, next=request.values.get("next", ""), kind=kind)


@bp.post("/logout")
def logout():
    principal = security.current_principal()
    kind = "staff"
    if principal is not None:
        kind = "student" if principal.is_student else "staff"
        g.services.auth.logout(principal)
    security.logout_user()
    return redirect(url_for("auth.login", kind=kind))
