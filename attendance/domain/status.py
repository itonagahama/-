"""出欠ステータス値（設計書 6.1 出欠区分 / 8.3 出欠ステータス値）."""

from __future__ import annotations

from enum import Enum


class AttendanceStatus(str, Enum):
    PENDING = "pending"          # 未判定
    PRESENT = "present"          # 出席
    LATE = "late"                # 遅刻
    EARLY_LEAVE = "early_leave"  # 早退（手動入力）
    ABSENT = "absent"            # 欠席
    EXCUSED = "excused"          # 公欠（手動入力）

    @property
    def label(self) -> str:
        return STATUS_LABELS[self]

    @property
    def css_class(self) -> str:
        return f"status-{self.value}"


STATUS_LABELS = {
    AttendanceStatus.PENDING: "未判定",
    AttendanceStatus.PRESENT: "出席",
    AttendanceStatus.LATE: "遅刻",
    AttendanceStatus.EARLY_LEAVE: "早退",
    AttendanceStatus.ABSENT: "欠席",
    AttendanceStatus.EXCUSED: "公欠",
}

# 教師が修正画面（T5）で選択できる区分（設計書 7.1）
CORRECTABLE_STATUSES = (
    AttendanceStatus.PRESENT,
    AttendanceStatus.LATE,
    AttendanceStatus.EARLY_LEAVE,
    AttendanceStatus.ABSENT,
    AttendanceStatus.EXCUSED,
)


def label_of(value: str | None) -> str:
    if value is None:
        return "-"
    return AttendanceStatus(value).label
