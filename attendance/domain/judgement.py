"""出欠判定ロジック（機能 F05〜F08 / 設計書 6.2・6.3）.

判定は打刻時刻（サーバー受信時刻）と各時限の開始時刻の比較だけで決まる。

* 開始時刻ちょうどまで           → 出席
* 開始時刻を過ぎ、遅刻期限まで   → 遅刻（例: 9:00:01〜9:15:00）
* 遅刻期限を過ぎた打刻           → 欠席

連続授業（2限連続）は、1回の打刻時刻を前半・後半それぞれの開始時刻と比較する。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .status import AttendanceStatus


@dataclass(frozen=True)
class PeriodSchedule:
    """判定に必要な授業回の時刻情報."""

    held_date: date
    start_time: time
    second_half_start_time: time | None = None

    @property
    def is_consecutive(self) -> bool:
        return self.second_half_start_time is not None


@dataclass(frozen=True)
class Judgement:
    first_half: AttendanceStatus
    second_half: AttendanceStatus | None  # 通常授業は None

    def statuses(self) -> list[AttendanceStatus]:
        return [s for s in (self.first_half, self.second_half) if s is not None]

    @property
    def absent_periods(self) -> list[int]:
        """欠席と判定された時限（1 or 2）。教室PCの欠席状況表示（F17）に用いる。"""
        result = []
        if self.first_half == AttendanceStatus.ABSENT:
            result.append(1)
        if self.second_half == AttendanceStatus.ABSENT:
            result.append(2)
        return result


def judge_period(checked_at: datetime, period_start: datetime, late_limit_minutes: int) -> AttendanceStatus:
    """1時限分の判定（F05 出席 / F06 遅刻 / F07 欠席）."""
    checked_at = checked_at.replace(microsecond=0)
    if checked_at <= period_start:
        return AttendanceStatus.PRESENT
    if checked_at <= period_start + timedelta(minutes=late_limit_minutes):
        return AttendanceStatus.LATE
    return AttendanceStatus.ABSENT


def judge(checked_at: datetime, schedule: PeriodSchedule, late_limit_minutes: int) -> Judgement:
    """打刻時刻から各時限の出欠を判定する（F08 連続授業判定を含む）."""
    first_start = datetime.combine(schedule.held_date, schedule.start_time)
    first = judge_period(checked_at, first_start, late_limit_minutes)
    second = None
    if schedule.is_consecutive:
        second_start = datetime.combine(schedule.held_date, schedule.second_half_start_time)
        second = judge_period(checked_at, second_start, late_limit_minutes)
    return Judgement(first_half=first, second_half=second)


def finalize_status(current: AttendanceStatus | None) -> AttendanceStatus | None:
    """出欠確定時の処理: 未判定のみ欠席にし、確定済みの区分は保持する（設計書 8.3）."""
    if current == AttendanceStatus.PENDING:
        return AttendanceStatus.ABSENT
    return current
