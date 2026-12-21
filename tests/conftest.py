from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from attendance import create_app
from attendance.clock import FixedClock
from attendance.repositories import Database, connect, init_schema
from attendance.services import Services
from attendance.services.auth_service import hash_password

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PASSWORD = "password123"
DAY = "2026-04-13"


def at(hms: str, day: str = DAY) -> datetime:
    return datetime.fromisoformat(f"{day}T{hms}")


@pytest.fixture
def clock():
    return FixedClock(at("08:30:00"))


@pytest.fixture
def services(tmp_path, clock):
    db = Database(connect(str(tmp_path / "test.sqlite3")))
    init_schema(db.conn)
    svc = Services(db, clock, tmp_path / "photos")
    svc.settings.ensure_defaults()
    yield svc
    db.close()


@pytest.fixture
def world(services):
    """学生2名・教師2名・管理者1名、通常授業1回と連続授業1回のデータ."""
    repos = services.repos
    admin_id = repos.users.add("admin", hash_password(PASSWORD), "管理者", "admin")
    admin = services.auth.load_principal(admin_id)
    a = services.admin
    dept = a.add_department(admin, "情報工学科")
    cls = a.add_class(admin, dept, 2026, 2, "1組")
    room = a.add_room(admin, "演習室A")
    other_room = a.add_room(admin, "301講義室")
    a.register_staff(admin, "tanaka", "田中", PASSWORD, "teacher")
    a.register_staff(admin, "suzuki", "鈴木", PASSWORD, "teacher")
    tanaka = services.auth.load_principal(repos.users.find_by_login_id("tanaka")["user_id"])
    suzuki = services.auth.load_principal(repos.users.find_by_login_id("suzuki")["user_id"])
    a.register_student(admin, "23001", "青木", cls, PASSWORD)
    a.register_student(admin, "23002", "佐藤", cls, PASSWORD)
    a.register_student(admin, "23003", "高橋", cls, PASSWORD)
    a.register_card(admin, "23001", "AAAAAAAAAAAAAAA1")
    a.register_card(admin, "23002", "AAAAAAAAAAAAAAA2")
    a.register_card(admin, "23003", "AAAAAAAAAAAAAAA3")

    course = a.add_course(admin, "情報工学", tanaka.teacher_id, 2026, "前期")
    consecutive_course = a.add_course(admin, "ネットワーク", tanaka.teacher_id, 2026, "前期")
    others_course = a.add_course(admin, "プログラミング", suzuki.teacher_id, 2026, "前期")
    for sid in ("23001", "23002"):
        for c in (course, consecutive_course, others_course):
            a.enroll(admin, sid, c)

    session = a.add_session(admin, course, DAY, "09:00", "10:30", room)
    consecutive = a.add_session(admin, consecutive_course, DAY, "10:40", "14:10", other_room, "12:40")
    others_session = a.add_session(admin, others_course, DAY, "14:30", "16:00", room)
    return SimpleNamespace(
        admin=admin, tanaka=tanaka, suzuki=suzuki, room=room, other_room=other_room,
        course=course, consecutive_course=consecutive_course, others_course=others_course,
        session=session, consecutive=consecutive, others_session=others_session,
        student1=services.auth.load_principal(repos.users.find_by_login_id("23001")["user_id"]),
        student2=services.auth.load_principal(repos.users.find_by_login_id("23002")["user_id"]),
    )


@pytest.fixture
def app(tmp_path, clock):
    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "web.sqlite3"),
        "PHOTO_DIR": str(tmp_path / "web_photos"),
        "CLOCK": clock,
        "SECRET_KEY": "test",
        "CLASSROOM_TERMINALS": {"terminal-1": 1},
    })
    from attendance.web import build_services, initialize_database

    initialize_database(app)
    with app.app_context():
        app.test_services = build_services(app)
    yield app
    app.test_services.db.close()
