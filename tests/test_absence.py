"""欠課時数の計算（設計書 6.4）."""

import pytest

from attendance.domain.absence import summarize


def test_absent_counts_one_hour_each():
    assert summarize(["absent", "absent", "present"], 3).total_absence_hours == 2


def test_late_and_early_leave_are_converted():
    s = summarize(["late", "late", "early_leave", "late"], 3)
    assert s.converted_hours == 1
    assert s.carry_over == 1
    assert s.total_absence_hours == 1


def test_carry_over_reaches_next_conversion():
    two = summarize(["late", "late"], 3)
    three = summarize(["late", "late", "early_leave"], 3)
    assert two.total_absence_hours == 0 and two.carry_over == 2
    assert three.total_absence_hours == 1 and three.carry_over == 0


def test_formula():
    statuses = ["absent"] * 2 + ["late"] * 5 + ["early_leave"] * 2 + ["present"] * 4
    # 2 + floor(7 / 3) = 4
    assert summarize(statuses, 3).total_absence_hours == 4


def test_excused_and_pending_are_excluded():
    s = summarize(["excused", "excused", "pending", None, "present"], 3)
    assert s.total_absence_hours == 0
    assert s.excused == 2 and s.pending == 1


def test_conversion_count_must_be_positive():
    with pytest.raises(ValueError):
        summarize([], 0)
