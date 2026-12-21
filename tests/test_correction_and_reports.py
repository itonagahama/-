"""出欠修正（F13）・権限（10章）・集計（F09）."""

import pytest

from attendance.domain.errors import PermissionDeniedError, ValidationError

from .conftest import JPEG, at


@pytest.fixture
def opened(services, world):
    services.reception.open(world.tanaka, world.session)
    return world


def test_correction_records_history(services, opened, clock):
    clock.set(at("09:30:00"))
    services.corrections.correct(opened.tanaka, "23002", opened.session, 1, "present", "学生証を忘れたため教師が確認")
    row = services.repos.attendances.get("23002", opened.session)
    assert row["first_half_status"] == "present"
    assert row["input_method"] == "manual"
    history = services.corrections.history(opened.tanaka, "23002", opened.session)
    assert len(history) == 1
    h = history[0]
    assert (h["before_status"], h["after_status"]) == ("pending", "present")
    assert h["reason"] == "学生証を忘れたため教師が確認"
    assert h["corrected_by_name"] == "田中"
    assert h["corrected_at"] == "2026-04-13 09:30:00"
    assert services.repos.logs.list_recent()[0]["operation_type"] == "attendance_correction"


def test_correction_requires_reason(services, opened):
    with pytest.raises(ValidationError):
        services.corrections.correct(opened.tanaka, "23002", opened.session, 1, "present", "   ")
    assert services.repos.attendances.get("23002", opened.session)["first_half_status"] == "pending"
    assert services.repos.corrections.list_for("23002", opened.session) == []


def test_correction_rejects_invalid_values(services, opened):
    with pytest.raises(ValidationError):
        services.corrections.correct(opened.tanaka, "23002", opened.session, 1, "pending", "x")
    with pytest.raises(ValidationError):
        services.corrections.correct(opened.tanaka, "23002", opened.session, 2, "present", "通常授業に後半はない")


def test_teacher_cannot_correct_other_teachers_class(services, world):
    services.reception.open(world.suzuki, world.others_session)
    with pytest.raises(PermissionDeniedError):
        services.corrections.correct(world.tanaka, "23001", world.others_session, 1, "present", "x")
    with pytest.raises(PermissionDeniedError):
        services.reports.session_roster(world.tanaka, world.others_session)
    # 管理者は修正できる
    services.corrections.correct(world.admin, "23001", world.others_session, 1, "excused", "大会出場")


def test_student_sees_only_own_records(services, world):
    with pytest.raises(PermissionDeniedError):
        services.reports.session_roster(world.student1, world.session)
    data = services.reports.student_history(world.student1, world.course)
    assert all(r["student_id"] == "23001" for r in data["rows"])


def test_student_cannot_view_unenrolled_course(services, world):
    services.admin.unenroll(world.admin, "23001", world.others_course)
    with pytest.raises(PermissionDeniedError):
        services.reports.student_history(world.student1, world.others_course)


def test_course_summary_counts_consecutive_periods(services, world, clock):
    services.reception.open(world.tanaka, world.consecutive)
    clock.set(at("10:50:00"))  # 遅刻・出席
    services.checkin.checkin(world.other_room, "AAAAAAAAAAAAAAA1", JPEG)
    services.reception.close(world.tanaka, world.consecutive)  # 23002 は2時限とも欠席
    summary = services.reports.course_summary(world.tanaka, world.consecutive_course)
    by_id = {s["student"]["student_id"]: s["summary"] for s in summary["students"]}
    assert (by_id["23001"].late, by_id["23001"].present, by_id["23001"].total_absence_hours) == (1, 1, 0)
    assert by_id["23002"].absent == 2 and by_id["23002"].total_absence_hours == 2


def test_csv_export_is_logged(services, opened):
    filename, body = services.reports.export_course_summary_csv(opened.tanaka, opened.course)
    assert filename.endswith(".csv")
    assert "累積欠課時数" in body
    assert services.repos.logs.list_recent()[0]["operation_type"] == "data_export"


def test_setting_change_is_validated_and_logged(services, world):
    services.settings.update(world.admin.user_id, "late_limit_minutes", "10")
    assert services.settings.late_limit_minutes == 10
    assert services.repos.logs.list_recent()[0]["operation_type"] == "rule_change"
    with pytest.raises(ValidationError):
        services.settings.update(world.admin.user_id, "absence_conversion_count", "0")
