"""プレゼンテーション層（Flask）.

    views/auth.py       S1 / T1 ログイン・ログアウト
    views/student.py    S2 授業選択 / S3 出席履歴
    views/teacher.py    T2 ホーム / T3 授業管理 / T4 出欠一覧 / T5 出欠詳細・修正 / T6 出欠集計
    views/classroom.py  C1 受付待機 / C2 判定結果 / C3 エラー（教室PC）
    views/admin.py      管理者画面（学生・カード・講義・時間割・設定・操作ログ）
"""

from __future__ import annotations

import json
import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, g

from ..clock import SystemClock
from ..domain.status import label_of
from ..repositories import Database, connect, init_schema
from ..services import Services
from . import security
from .errors import register_error_handlers


def _default_config(app: Flask) -> dict:
    instance = Path(app.instance_path)
    return {
        "SECRET_KEY": os.environ.get("ATTENDANCE_SECRET_KEY", "dev-secret-change-me"),
        "DATABASE": os.environ.get("ATTENDANCE_DATABASE", str(instance / "attendance.sqlite3")),
        "PHOTO_DIR": os.environ.get("ATTENDANCE_PHOTO_DIR", str(instance / "photos")),
        # 一定時間操作がない場合は再認証を要求する（12.1）
        "PERMANENT_SESSION_LIFETIME": timedelta(
            minutes=int(os.environ.get("ATTENDANCE_SESSION_MINUTES", "30"))
        ),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": os.environ.get("ATTENDANCE_SECURE_COOKIE", "0") == "1",
        # 教室PCの端末キー → 設置教室ID（教室PCには利用者ロールではなく端末権限を割り当てる）
        "CLASSROOM_TERMINALS": json.loads(
            os.environ.get("ATTENDANCE_CLASSROOM_TERMINALS", '{"room1-terminal-key": 1}')
        ),
        # 教室PCの判定結果・エラー表示から受付待機へ戻るまでの秒数（7.1 C2・C3）
        "CLASSROOM_RESULT_SECONDS": 4,
        "MAX_CONTENT_LENGTH": 4 * 1024 * 1024,
        "CLOCK": SystemClock(),
    }


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(_default_config(app))
    if config:
        app.config.update(config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["PHOTO_DIR"]).mkdir(parents=True, exist_ok=True)

    @app.before_request
    def _open_services():
        g.services = build_services(app)

    @app.teardown_appcontext
    def _close_services(_exc):
        services = g.pop("services", None)
        if services is not None:
            services.db.close()

    app.jinja_env.filters["status_label"] = label_of
    app.jinja_env.globals["csrf_token"] = security.csrf_token
    app.jinja_env.globals["current_user"] = security.current_principal

    security.init_app(app)
    register_error_handlers(app)

    from .views import admin, auth, classroom, student, teacher

    for module in (auth, student, teacher, classroom, admin):
        app.register_blueprint(module.bp)

    from .. import cli

    cli.register(app)
    return app


def build_services(app: Flask) -> Services:
    db = Database(connect(app.config["DATABASE"]))
    return Services(db, app.config["CLOCK"], app.config["PHOTO_DIR"])


def initialize_database(app: Flask) -> None:
    with app.app_context():
        services = build_services(app)
        try:
            init_schema(services.db.conn)
            services.settings.ensure_defaults()
        finally:
            services.db.close()
