"""出欠判定（設計書 6.2・6.3・15章 境界値テスト）."""

from datetime import date, time

import pytest

from attendance.domain.judgement import PeriodSchedule, finalize_status, judge
from attendance.domain.status import AttendanceStatus as S

from .conftest import at

NORMAL = PeriodSchedule(date(2026, 4, 13), time(9, 0))
CONSECUTIVE = PeriodSchedule(date(2026, 4, 13), time(9, 0), time(10, 40))


@pytest.mark.parametrize(
    "hms, expected",
    [
        ("08:30:00", S.PRESENT),
        ("08:59:59", S.PRESENT),
        ("09:00:00", S.PRESENT),   # 開始時刻ちょうどは出席
        ("09:00:01", S.LATE),
        ("09:14:59", S.LATE),
        ("09:15:00", S.LATE),      # 遅刻期限ちょうどは遅刻
        ("09:15:01", S.ABSENT),    # 期限を過ぎた打刻は欠席
        ("10:00:00", S.ABSENT),
    ],
)
def test_normal_class_boundaries(hms, expected):
    result = judge(at(hms), NORMAL, late_limit_minutes=15)
    assert result.first_half == expected
    assert result.second_half is None


def test_microseconds_are_ignored():
    assert judge(at("09:00:00.900"), NORMAL, 15).first_half == S.PRESENT


def test_late_limit_is_configurable():
    assert judge(at("09:09:00"), NORMAL, late_limit_minutes=10).first_half == S.LATE
    assert judge(at("09:10:01"), NORMAL, late_limit_minutes=10).first_half == S.ABSENT


@pytest.mark.parametrize(
    "hms, first, second",
    [
        ("08:50:00", S.PRESENT, S.PRESENT),  # 受付開始から1限目開始まで
        ("09:00:00", S.PRESENT, S.PRESENT),
        ("09:00:01", S.LATE, S.PRESENT),     # 1限目開始から15分以内
        ("09:15:00", S.LATE, S.PRESENT),
        ("09:15:01", S.ABSENT, S.PRESENT),   # 1限目は欠席、2限目開始まで
        ("10:40:00", S.ABSENT, S.PRESENT),
        ("10:40:01", S.ABSENT, S.LATE),      # 2限目開始から15分以内
        ("10:55:00", S.ABSENT, S.LATE),
        ("10:55:01", S.ABSENT, S.ABSENT),    # 2限目開始から15分を過ぎた
    ],
)
def test_consecutive_class(hms, first, second):
    result = judge(at(hms), CONSECUTIVE, late_limit_minutes=15)
    assert (result.first_half, result.second_half) == (first, second)


def test_absent_periods():
    assert judge(at("09:20:00"), CONSECUTIVE, 15).absent_periods == [1]
    assert judge(at("11:00:00"), CONSECUTIVE, 15).absent_periods == [1, 2]
    assert judge(at("08:00:00"), CONSECUTIVE, 15).absent_periods == []


def test_finalize_only_changes_pending():
    assert finalize_status(S.PENDING) == S.ABSENT
    for kept in (S.PRESENT, S.LATE, S.EXCUSED, S.EARLY_LEAVE, S.ABSENT):
        assert finalize_status(kept) == kept
    assert finalize_status(None) is None
