"""管理用コマンド.

    flask --app attendance init-db        データベースを作成する
    flask --app attendance create-admin   管理者アカウントを作成する
    flask --app attendance seed-demo      動作確認用のデモデータを投入する
    flask --app attendance purge-photos   保存期限を過ぎた顔写真を削除する（定期実行用 / 14.5）
"""

from __future__ import annotations

from datetime import timedelta

import click
from flask import Flask

from .services.principal import Principal


def register(app: Flask) -> None:
    from .web import build_services, initialize_database

    @app.cli.command("init-db")
    def init_db():
        initialize_database(app)
        click.echo(f"データベースを初期化しました: {app.config['DATABASE']}")

    @app.cli.command("create-admin")
    @click.option("--login-id", prompt="管理者の利用者ID")
    @click.option("--name", prompt="氏名")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin(login_id, name, password):
        initialize_database(app)
        services = build_services(app)
        try:
            from .services.auth_service import hash_password

            services.repos.users.add(login_id, hash_password(password), name, "admin")
        finally:
            services.db.close()
        click.echo("管理者を作成しました")

    @app.cli.command("seed-demo")
    def seed_demo():
        initialize_database(app)
        services = build_services(app)
        try:
            seed(services)
        finally:
            services.db.close()
        click.echo("デモデータを投入しました（README の「デモアカウント」を参照）")

    @app.cli.command("purge-photos")
    def purge_photos():
        services = build_services(app)
        try:
            count = services.photos.purge_expired()
        finally:
            services.db.close()
        click.echo(f"{count} 件の顔写真を削除しました")


DEMO_PASSWORD = "password123"


def seed(services) -> None:
    """動作確認用データ。本日の日付で通常授業と2限連続授業を作成する."""
    from .services.auth_service import hash_password

    repos = services.repos
    if repos.users.find_by_login_id("admin") is not None:
        return
    today = services.clock.now().date()
    with services.db.transaction():
        admin_id = repos.users.add("admin", hash_password(DEMO_PASSWORD), "管理 太郎", "admin")
    admin = services.auth.load_principal(admin_id)
    a = services.admin

    dept = a.add_department(admin, "情報工学科")
    cls = a.add_class(admin, dept, today.year, 2, "1組")
    room1 = a.add_room(admin, "情報演習室A")
    room2 = a.add_room(admin, "301講義室")

    a.register_staff(admin, "tanaka", "田中 一郎", DEMO_PASSWORD, "teacher")
    a.register_staff(admin, "suzuki", "鈴木 花子", DEMO_PASSWORD, "teacher")
    t1 = repos.teachers.find_by_user_id(repos.users.find_by_login_id("tanaka")["user_id"])["teacher_id"]
    t2 = repos.teachers.find_by_user_id(repos.users.find_by_login_id("suzuki")["user_id"])["teacher_id"]

    students = [
        ("23001", "青木 健太", "0123456789ABCDEF"),
        ("23002", "佐藤 花子", "0123456789ABCDE0"),
        ("23003", "高橋 翔", "0123456789ABCDE1"),
        ("23004", "伊藤 美咲", "0123456789ABCDE2"),
        ("23005", "渡辺 大輝", "0123456789ABCDE3"),
    ]
    for sid, name, uid in students:
        a.register_student(admin, sid, name, cls, DEMO_PASSWORD)
        a.register_card(admin, sid, uid)

    term = "後期"
    c1 = a.add_course(admin, "情報工学", t1, today.year, term)
    c2 = a.add_course(admin, "ネットワーク", t1, today.year, term)
    c3 = a.add_course(admin, "プログラミング", t2, today.year, term)
    for sid, _, _ in students:
        for c in (c1, c2, c3):
            a.enroll(admin, sid, c)

    # 過去の授業回（集計確認用）
    for weeks in (3, 2, 1):
        day = (today - timedelta(weeks=weeks)).isoformat()
        a.add_session(admin, c1, day, "08:50", "10:20", room1)
        a.add_session(admin, c2, day, "10:30", "14:20", room2, second_half_start_time="13:00")
    # 本日の授業回（通常授業と2限連続授業）
    a.add_session(admin, c1, today.isoformat(), "08:50", "10:20", room1)
    a.add_session(admin, c2, today.isoformat(), "10:30", "14:20", room2, second_half_start_time="13:00")
    a.add_session(admin, c3, today.isoformat(), "14:30", "16:00", room1)

    _simulate_past_sessions(services, admin, [c1, c2], today)


def _simulate_past_sessions(services, admin: Principal, course_ids, today) -> None:
    """過去回に打刻・確定を行い、出欠集計に実データが出るようにする."""
    from datetime import datetime, time

    from .clock import FixedClock
    from .services import Services

    repos = services.repos
    offsets = {"23001": -300, "23002": 120, "23003": 1200, "23004": -60, "23005": None}
    uids = {"23001": "0123456789ABCDEF", "23002": "0123456789ABCDE0", "23003": "0123456789ABCDE1",
            "23004": "0123456789ABCDE2", "23005": "0123456789ABCDE3"}
    for course_id in course_ids:
        for s in repos.sessions.list_by_course(course_id):
            held = datetime.fromisoformat(s["held_date"]).date()
            if held >= today:
                continue
            services.reception.open(admin, s["session_id"])
            start = datetime.combine(held, time.fromisoformat(s["start_time"]))
            for sid, offset in offsets.items():
                if offset is None:
                    continue
                clock = FixedClock(start + timedelta(seconds=offset + 7 * s["session_no"]))
                scoped = Services(services.db, clock, services.photos.photo_dir)
                scoped.checkin.checkin(s["room_id"], uids[sid], None)
            services.reception.close(admin, s["session_id"])
