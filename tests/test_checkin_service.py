"""教室PCでの出席登録（F02〜F04, F16〜F18 / 11.1 エラー一覧）."""

from datetime import timedelta

import pytest

from attendance.domain.errors import (
    CardReadError,
    DuplicateCheckinError,
    InvalidCardError,
    NoOpenSessionError,
    NotEnrolledError,
    UnregisteredCardError,
)
from attendance.domain.status import AttendanceStatus as S

from .conftest import JPEG, at


@pytest.fixture
def opened(services, world):
    services.reception.open(world.tanaka, world.session)
    return world


def test_no_open_session(services, world, clock):
    with pytest.raises(NoOpenSessionError):
        services.checkin.checkin(world.room, "AAAAAAAAAAAAAAA1", JPEG)


def test_empty_card_uid_is_read_error(services, opened):
    with pytest.raises(CardReadError):
        services.checkin.checkin(opened.room, "  ", JPEG)


def test_registered_card_is_present(services, opened, clock):
    clock.set(at("08:59:59"))
    result = services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    assert result.first_half == S.PRESENT
    assert result.photo_saved and result.warnings == []
    row = services.repos.attendances.get("23001", opened.session)
    assert row["first_half_status"] == "present"
    assert row["checked_at"] == "2026-04-13 08:59:59"
    assert row["input_method"] == "card"
    # 写真が出欠記録に紐付く
    photo = services.repos.photos.find("23001", opened.session)
    assert photo is not None
    assert (services.photos.photo_dir / photo["file_path"]).read_bytes() == JPEG


def test_late_and_absent(services, opened, clock):
    clock.set(at("09:15:00"))
    assert services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG).first_half == S.LATE
    clock.set(at("09:15:01"))
    result = services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA2", JPEG)
    assert result.first_half == S.ABSENT
    assert result.absent_periods == [1]


def test_unregistered_card(services, opened):
    with pytest.raises(UnregisteredCardError) as e:
        services.checkin.checkin(opened.room, "FFFFFFFFFFFFFFFF", JPEG)
    assert e.value.message == "カードが登録されていません"


def test_invalidated_card_after_reissue(services, opened, clock):
    services.admin.register_card(opened.admin, "23001", "BBBBBBBBBBBBBBB1")  # 再発行
    with pytest.raises(InvalidCardError) as e:
        services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    assert e.value.message == "このカードは使用できません"
    assert services.checkin.checkin(opened.room, "BBBBBBBBBBBBBBB1", JPEG).first_half == S.PRESENT


def test_not_enrolled(services, opened):
    with pytest.raises(NotEnrolledError):
        services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA3", JPEG)


def test_duplicate_is_not_registered_twice(services, opened, clock):
    clock.set(at("08:50:00"))
    services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    # 再読取抑止時間（3秒）以内は前回の結果を再表示する
    clock.set(at("08:50:02"))
    again = services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    assert again.repeated and again.first_half == S.PRESENT
    # それ以降は重複登録エラー。判定（打刻時刻）は変わらない
    clock.set(at("09:20:00"))
    with pytest.raises(DuplicateCheckinError):
        services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    row = services.repos.attendances.get("23001", opened.session)
    assert row["checked_at"] == "2026-04-13 08:50:00"
    assert row["first_half_status"] == "present"


def test_photo_failure_still_registers_attendance(services, opened):
    result = services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", None)
    assert result.first_half == S.PRESENT
    assert not result.photo_saved
    assert result.warnings == ["写真を撮影できませんでした"]
    assert services.repos.photos.find("23001", opened.session) is None
    assert services.repos.attendances.get("23001", opened.session)["checked_at"] is not None


def test_broken_photo_data_is_treated_as_failure(services, opened):
    result = services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", b"not an image")
    assert not result.photo_saved


def test_consecutive_class(services, world, clock):
    services.reception.open(world.tanaka, world.consecutive)
    clock.set(at("10:50:00"))  # 1限目 10:40 開始 → 遅刻 / 2限目 12:40 開始 → 出席
    result = services.checkin.checkin(world.other_room, "AAAAAAAAAAAAAAA1", JPEG)
    assert (result.first_half, result.second_half) == (S.LATE, S.PRESENT)
    clock.set(at("12:50:00"))
    result = services.checkin.checkin(world.other_room, "AAAAAAAAAAAAAAA2", JPEG)
    assert (result.first_half, result.second_half) == (S.ABSENT, S.LATE)
    assert result.headline == S.LATE
    assert result.absent_periods == [1]


def test_close_marks_only_pending_as_absent(services, opened, clock):
    services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    changed = services.reception.close(opened.tanaka, opened.session)
    assert changed == 1
    assert services.repos.attendances.get("23001", opened.session)["first_half_status"] == "present"
    absent = services.repos.attendances.get("23002", opened.session)
    assert absent["first_half_status"] == "absent"
    assert absent["checked_at"] is None and absent["input_method"] == "system"
    assert services.repos.sessions.get(opened.session)["status"] == "closed"
    with pytest.raises(NoOpenSessionError):  # 確定後は受付終了
        services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA2", JPEG)


def test_photo_retention_and_purge(services, opened, clock):
    services.checkin.checkin(opened.room, "AAAAAAAAAAAAAAA1", JPEG)
    photo = services.repos.photos.find("23001", opened.session)
    path = services.photos.photo_dir / photo["file_path"]
    assert services.photos.purge_expired() == 0
    clock.set(clock.now() + timedelta(days=services.settings.photo_retention_days))
    assert services.photos.purge_expired() == 1
    assert not path.exists()
    photo = services.repos.photos.find("23001", opened.session)
    assert photo["deleted_at"] is not None
    # 出欠記録は保持される
    assert services.repos.attendances.get("23001", opened.session)["first_half_status"] == "present"
    assert services.repos.logs.list_recent()[0]["operation_type"] == "photo_delete"
