"""時刻の取得を抽象化するモジュール.

出欠判定には「サーバーが打刻を受信した時刻」を用いる（設計書 6.2）。
テストで任意の時刻を与えられるよう、現在時刻の取得をこのモジュールに集約する。
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    """実時刻を返す。秒未満は切り捨てる（判定は秒単位で行うため）。"""

    def now(self) -> datetime:
        return datetime.now().replace(microsecond=0)


class FixedClock:
    """テスト用の固定時刻。"""

    def __init__(self, current: datetime):
        self.current = current

    def now(self) -> datetime:
        return self.current

    def set(self, current: datetime) -> None:
        self.current = current


TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def to_db(dt: datetime) -> str:
    return dt.strftime(TIMESTAMP_FORMAT)


def from_db(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.strptime(value, TIMESTAMP_FORMAT)
