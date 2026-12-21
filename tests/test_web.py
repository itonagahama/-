"""Web画面: 認証（12.1）・認可（12.2）・教室PC API."""

import base64
import re

import pytest

from attendance.cli import seed

from .conftest import JPEG, PASSWORD, at


@pytest.fixture
def seeded(app, clock):
    clock.set(at("08:00:00"))
    seed(app.test_services)
    return app


def csrf_of(client, url="/login"):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def login(client, login_id, password=PASSWORD):
    token = csrf_of(client)
    return client.post("/login", data={"login_id": login_id, "password": password, "csrf_token": token})


def test_unauthenticated_access_is_redirected(app):
    client = app.test_client()
    for url in ("/student/", "/teacher/", "/admin/"):
        res = client.get(url)
        assert res.status_code == 302 and "/login" in res.headers["Location"]


def test_login_failure_stays_on_login(seeded):
    client = seeded.test_client()
    res = login(client, "tanaka", "wrong-password")
    assert res.status_code == 200
    assert "ログインできませんでした" in res.get_data(as_text=True)


def test_post_without_csrf_is_rejected(seeded):
    res = seeded.test_client().post("/login", data={"login_id": "tanaka", "password": PASSWORD})
    assert res.status_code == 400


@pytest.mark.parametrize("login_id, home", [("23001", "/student/"), ("tanaka", "/teacher/"), ("admin", "/admin/")])
def test_each_role_reaches_its_home(seeded, login_id, home):
    client = seeded.test_client()
    res = login(client, login_id)
    assert res.status_code == 302 and res.headers["Location"] == home
    assert client.get(home).status_code == 200


def test_role_is_checked_on_direct_url(seeded):
    client = seeded.test_client()
    login(client, "23001")
    assert client.get("/teacher/").status_code == 403
    assert client.get("/admin/").status_code == 403


def test_teacher_cannot_open_other_teachers_course(seeded):
    repos = seeded.test_services.repos
    suzuki_course = next(c for c in repos.courses.list() if c["teacher_name"] == "鈴木 花子")
    client = seeded.test_client()
    login(client, "tanaka")
    assert client.get(f"/teacher/courses/{suzuki_course['course_id']}/summary").status_code == 403


def test_deactivated_user_is_logged_out(seeded):
    client = seeded.test_client()
    login(client, "23005")
    assert client.get("/student/").status_code == 200
    repos = seeded.test_services.repos
    repos.users.set_active(repos.users.find_by_login_id("23005")["user_id"], False)
    assert client.get("/student/").status_code == 302


def test_full_classroom_flow(seeded, clock):
    services = seeded.test_services
    today_session = next(
        s for s in services.repos.sessions.list_on_date(clock.now().date()) if s["course_name"] == "情報工学"
    )
    sid = today_session["session_id"]

    teacher = seeded.test_client()
    login(teacher, "tanaka")
    token = csrf_of(teacher, "/teacher/")
    assert teacher.post(f"/teacher/sessions/{sid}/open", data={"csrf_token": token}).status_code == 302

    # 教室PC: 端末キーでログインし、カードをかざす
    pc = seeded.test_client()
    pc_token = csrf_of(pc, "/classroom/login")
    assert pc.post("/classroom/login", data={"terminal_key": "terminal-1", "csrf_token": pc_token}).status_code == 302
    pc_token = csrf_of(pc, "/classroom/")
    info = pc.get("/classroom/api/session").get_json()
    assert info["session"]["course_name"] == "情報工学"

    clock.set(at("08:45:00", today_session["held_date"]))
    photo = "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()
    res = pc.post("/classroom/api/checkin", json={"card_uid": "0123456789ABCDEF", "photo": photo},
                  headers={"X-CSRF-Token": pc_token})
    body = res.get_json()
    assert body["ok"] and body["headline"]["label"] == "出席" and body["photo_saved"]

    res = pc.post("/classroom/api/checkin", json={"card_uid": "FFFFFFFFFFFFFFFF"}, headers={"X-CSRF-Token": pc_token})
    assert res.get_json()["error"]["message"] == "カードが登録されていません"

    # 教師: 一覧・詳細・写真閲覧（ログ記録）
    roster = teacher.get(f"/teacher/sessions/{sid}").get_data(as_text=True)
    assert "青木 健太" in roster and "出席" in roster
    detail = teacher.get(f"/teacher/sessions/{sid}/students/23001").get_data(as_text=True)
    photo_url = re.search(r'src="(/teacher/photos/\d+)"', detail).group(1)
    assert teacher.get(photo_url).data == JPEG
    assert services.repos.logs.list_recent()[0]["operation_type"] == "photo_view"

    # 修正理由なしは保存せず入力内容を保持
    res = teacher.post(f"/teacher/sessions/{sid}/students/23002",
                       data={"csrf_token": token, "target_half": "1", "after_status": "excused", "reason": ""})
    assert res.status_code == 400 and "修正理由を入力してください" in res.get_data(as_text=True)
    res = teacher.post(f"/teacher/sessions/{sid}/students/23002",
                       data={"csrf_token": token, "target_half": "1", "after_status": "excused", "reason": "公欠届"})
    assert res.status_code == 302
    assert "公欠届" in teacher.get(f"/teacher/sessions/{sid}/students/23002").get_data(as_text=True)

    # 出欠確定
    assert teacher.post(f"/teacher/sessions/{sid}/close", data={"csrf_token": token}).status_code == 302
    assert services.repos.attendances.get("23003", sid)["first_half_status"] == "absent"

    # 学生: 自身の履歴を閲覧できる
    student = seeded.test_client()
    login(student, "23001")
    html = student.get(f"/student/courses/{today_session['course_id']}").get_data(as_text=True)
    assert "累積欠課時数" in html


def test_classroom_api_requires_terminal(seeded):
    client = seeded.test_client()
    assert client.get("/classroom/api/session").status_code == 401


def test_admin_pages_render(seeded):
    client = seeded.test_client()
    login(client, "admin")
    for url in ("/admin/", "/admin/students", "/admin/students/23001", "/admin/users", "/admin/courses",
                "/admin/courses/1", "/admin/masters", "/admin/settings", "/admin/logs",
                "/teacher/", "/teacher/courses", "/teacher/courses/1/summary"):
        assert client.get(url).status_code == 200, url


def test_templates_avoid_platform_specific_strftime():
    """Windows の strftime は %-m などの書式に対応しないため、テンプレートで使わない."""
    from pathlib import Path

    templates = Path(__file__).parent.parent / "attendance" / "web" / "templates"
    for path in templates.rglob("*.html"):
        assert "strftime(" not in path.read_text(encoding="utf-8"), path
