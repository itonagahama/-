"""システム設定（system_settings）の取得・変更."""

from __future__ import annotations

from dataclasses import dataclass

from ..clock import Clock, to_db
from ..domain.errors import ValidationError
from ..repositories import Repositories
from .audit_service import AuditService, Operation


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    default: int
    description: str
    minimum: int
    maximum: int


# 設計書 8.3 system_settings に記載の設定値
DEFINITIONS = {
    d.key: d
    for d in (
        SettingDefinition("late_limit_minutes", 15, "遅刻判定の上限（分）", 1, 90),
        SettingDefinition("duplicate_read_seconds", 3, "同一カードの再読取抑止（秒）", 0, 60),
        SettingDefinition("absence_conversion_count", 3, "遅刻・早退を欠課1時数へ換算する回数", 1, 20),
        SettingDefinition("photo_retention_days", 90, "顔写真の保存期間（日）", 1, 3650),
    )
}


class SettingsService:
    def __init__(self, repos: Repositories, clock: Clock, audit: AuditService):
        self.repos = repos
        self.clock = clock
        self.audit = audit

    def ensure_defaults(self) -> None:
        now = to_db(self.clock.now())
        for d in DEFINITIONS.values():
            if self.repos.settings.get(d.key) is None:
                self.repos.settings.upsert(d.key, str(d.default), d.description, now)

    def get_int(self, key: str) -> int:
        row = self.repos.settings.get(key)
        if row is None:
            return DEFINITIONS[key].default
        return int(row["setting_value"])

    @property
    def late_limit_minutes(self) -> int:
        return self.get_int("late_limit_minutes")

    @property
    def duplicate_read_seconds(self) -> int:
        return self.get_int("duplicate_read_seconds")

    @property
    def absence_conversion_count(self) -> int:
        return self.get_int("absence_conversion_count")

    @property
    def photo_retention_days(self) -> int:
        return self.get_int("photo_retention_days")

    def list(self):
        return self.repos.settings.list()

    def update(self, user_id: int, key: str, raw_value: str) -> None:
        definition = DEFINITIONS.get(key)
        if definition is None:
            raise ValidationError(f"不明な設定キーです: {key}")
        try:
            value = int(raw_value)
        except (TypeError, ValueError):
            raise ValidationError(f"{definition.description}には整数を入力してください") from None
        if not definition.minimum <= value <= definition.maximum:
            raise ValidationError(
                f"{definition.description}は{definition.minimum}〜{definition.maximum}の範囲で入力してください"
            )
        before = self.get_int(key)
        if before == value:
            return
        with self.repos.db.transaction():
            self.repos.settings.upsert(key, str(value), definition.description, to_db(self.clock.now()))
            self.audit.log(user_id, Operation.RULE_CHANGE, f"{key}: {before} -> {value}")
