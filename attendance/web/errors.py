"""業務エラー・HTTPエラーの画面表示."""

from __future__ import annotations

from flask import Flask, render_template, request

from ..domain.errors import AttendanceError, NotFoundError, PermissionDeniedError


def _wants_json() -> bool:
    return request.path.startswith("/classroom/api/") or request.is_json


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AttendanceError)
    def _attendance_error(err: AttendanceError):
        status = 400
        if isinstance(err, PermissionDeniedError):
            status = 403
        elif isinstance(err, NotFoundError):
            status = 404
        if _wants_json():
            return {"ok": False, "error": err.to_dict()}, status
        return render_template("error.html", title="エラー", message=err.message, guidance=err.guidance), status

    def _http_error(code: int, title: str, default: str):
        def handler(err):
            message = getattr(err, "description", None)
            if not message or message == type(err).description:
                message = default
            if _wants_json():
                return {"ok": False, "error": {"code": str(code), "message": message, "guidance": ""}}, code
            return render_template("error.html", title=title, message=message, guidance=""), code

        return handler

    app.register_error_handler(400, _http_error(400, "不正なリクエスト", "リクエストが不正です"))
    app.register_error_handler(401, _http_error(401, "認証が必要です", "再度ログインしてください"))
    app.register_error_handler(403, _http_error(403, "アクセスできません", "この画面を表示する権限がありません"))
    app.register_error_handler(404, _http_error(404, "ページが見つかりません", "ページが見つかりません"))
    app.register_error_handler(413, _http_error(413, "データが大きすぎます", "送信データが大きすぎます"))
