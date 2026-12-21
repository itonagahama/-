"""教室PC用画面: C1 受付待機 / C2 判定結果 / C3 エラー（F15〜F18）.

画面は1枚のページで、JavaScript が状態（C1→C2/C3→C1）を切り替える。
カード読み取りは PaSoRi 連携エージェント（agent/pasori_agent.py）またはキーボード入力で受け取り、
撮影した顔写真とともに /classroom/api/checkin へ送信する。
"""

from __future__ import annotations

import base64
import binascii
import hmac

from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from ...domain.errors import NoOpenSessionError
from .. import security

bp = Blueprint("classroom", __name__, url_prefix="/classroom")


@bp.route("/login", methods=["GET", "POST"])
def login():
    """教室PCの端末登録（端末キーで設置教室を特定する）."""
    error = None
    if request.method == "POST":
        supplied = request.form.get("terminal_key", "")
        for key, room_id in current_app.config["CLASSROOM_TERMINALS"].items():
            if hmac.compare_digest(key, supplied):
                security.login_terminal(int(room_id))
                return redirect(url_for("classroom.reception"))
        error = "端末キーが正しくありません"
    return render_template("classroom/login.html", error=error)


@bp.get("/")
@security.terminal_required
def reception():
    room = g.services.repos.rooms.get(security.terminal_room_id())
    settings = g.services.settings
    return render_template(
        "classroom/reception.html",
        room=room,
        duplicate_read_seconds=settings.duplicate_read_seconds,
        result_seconds=current_app.config["CLASSROOM_RESULT_SECONDS"],
    )


@bp.get("/api/session")
@security.terminal_required
def current_session():
    """C1 に表示する受付中の授業（授業名・日付・開始時刻）."""
    now = g.services.clock.now()
    session = g.services.checkin.current_session(security.terminal_room_id())
    if session is None:
        return {"ok": True, "session": None, "now": now.isoformat(), "error": NoOpenSessionError().to_dict()}
    return {
        "ok": True,
        "now": now.isoformat(),
        "session": {
            "course_name": session["course_name"],
            "held_date": session["held_date"],
            "start_time": session["start_time"][:5],
            "second_half_start_time": (session["second_half_start_time"] or "")[:5] or None,
            "end_time": session["end_time"][:5],
            "room_name": session["room_name"],
        },
    }


def _decode_photo(value: str | None) -> bytes | None:
    if not value:
        return None
    if "," in value and value.startswith("data:"):
        value = value.split(",", 1)[1]
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None


@bp.post("/api/checkin")
@security.terminal_required
def checkin():
    payload = request.get_json(silent=True) or {}
    result = g.services.checkin.checkin(
        security.terminal_room_id(),
        payload.get("card_uid"),
        _decode_photo(payload.get("photo")),
    )
    return result.to_dict()


@bp.post("/logout")
def logout():
    security.logout_user()
    return redirect(url_for("classroom.login"))
