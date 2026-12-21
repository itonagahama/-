"""欠課時数の計算（機能 F09 / 設計書 6.4）.

    累積欠課時数 = 欠席時数 + floor((遅刻回数 + 早退回数) / 設定回数)

* 欠席は 1 時限につき欠課 1 時数
* 遅刻・早退は科目ごとに合算し、設定回数ごとに欠課 1 時数へ換算する
* 換算に満たない端数は次回以降に引き継ぐ（＝累積値から毎回計算すれば自然に引き継がれる）
* 公欠・未判定は集計対象外
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .status import AttendanceStatus


@dataclass(frozen=True)
class AbsenceSummary:
    present: int
    late: int
    early_leave: int
    absent: int
    excused: int
    pending: int
    conversion_count: int

    @property
    def converted_hours(self) -> int:
        """遅刻・早退から換算した欠課時数."""
        return (self.late + self.early_leave) // self.conversion_count

    @property
    def carry_over(self) -> int:
        """換算に満たない端数（次回へ引き継がれる回数）."""
        return (self.late + self.early_leave) % self.conversion_count

    @property
    def total_absence_hours(self) -> int:
        """累積欠課時数."""
        return self.absent + self.converted_hours


def summarize(statuses: Iterable[AttendanceStatus | str | None], conversion_count: int) -> AbsenceSummary:
    """時限ごとの出欠区分の列から欠課時数を集計する.

    連続授業は前半・後半をそれぞれ 1 時限として渡す。None（通常授業の後半）は無視する。
    """
    if conversion_count < 1:
        raise ValueError("欠課への換算回数は1以上で設定してください")
    counts = {s: 0 for s in AttendanceStatus}
    for s in statuses:
        if s is None:
            continue
        counts[AttendanceStatus(s)] += 1
    return AbsenceSummary(
        present=counts[AttendanceStatus.PRESENT],
        late=counts[AttendanceStatus.LATE],
        early_leave=counts[AttendanceStatus.EARLY_LEAVE],
        absent=counts[AttendanceStatus.ABSENT],
        excused=counts[AttendanceStatus.EXCUSED],
        pending=counts[AttendanceStatus.PENDING],
        conversion_count=conversion_count,
    )
