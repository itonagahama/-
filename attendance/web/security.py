"""Web層のセキュリティ部品: ログイン状態・ロール確認・CSRF対策."""

from __future__ import annotations

import hmac
import secrets
from functools import wraps

from flask import Flask, abort, g, redirect, request, session, url_for

from ..services.principal import Principal

_SESSION_USER = "user_id"
_SESSION_CSRF = "csrf_token"
_SESSION_TERMINAL = "terminal_room_id"


def init_app(app: Flask) -> None:
    @app.before_request
    def _load_principal():
        g.principal = None
        user_id = session.get(_SESSION_USER)
        if user_id is not None:
            # 無効化された利用者は次のリクエストからアクセスできない
            g.principal = g.services.auth.load_principal(user_id)
            if g.principal is None:
                session.pop(_SESSION_USER, None)

    @app.before_request
    def _check_csrf():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            expected = session.get(_SESSION_CSRF)
            supplied = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not expected or not supplied or not hmac.compare_digest(expected, supplied):
                abort(400, description="フォームの有効期限が切れました。画面を再読み込みしてください")

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if g.get("principal") is not None or session.get(_SESSION_TERMINAL):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def csrf_token() -> str:
    token = session.get(_SESSION_CSRF)
    if not token:
        token = secrets.token_urlsafe(32)
        session[_SESSION_CSRF] = token
    return token


def current_principal() -> Principal | None:
    return g.get("principal")


def login_user(principal: Principal) -> None:
    session.clear()
    session.permanent = True
    session[_SESSION_USER] = principal.user_id
    csrf_token()


def logout_user() -> None:
    session.clear()


def home_endpoint(principal: Principal) -> str:
    return {
        "student": "student.home",
        "teacher": "teacher.home",
        "admin": "admin.home",
    }[principal.role]


def login_required(*roles: str):
    """未認証者はログイン画面へ、権限のないロールは 403 にする（URL直接入力も拒否）."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            principal = current_principal()
            if principal is None:
                kind = "student" if roles == ("student",) else "staff"
                return redirect(url_for("auth.login", kind=kind, next=request.full_path))
            if roles and principal.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


# ---------------------------------------------------------------- 教室PC（端末権限）
def login_terminal(room_id: int) -> None:
    session.clear()
    session.permanent = False  # ブラウザを閉じるまで有効
    session[_SESSION_TERMINAL] = room_id
    csrf_token()


def terminal_room_id() -> int | None:
    return session.get(_SESSION_TERMINAL)


def terminal_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if terminal_room_id() is None:
            if request.path.startswith("/classroom/api/"):
                abort(401)
            return redirect(url_for("classroom.login"))
        return view(*args, **kwargs)

    return wrapped
