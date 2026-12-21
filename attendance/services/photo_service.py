"""顔写真の保存・閲覧・自動削除（F04 / 設計書 12.4・14.5）.

写真は代理出席の抑止と事後確認のためだけに用い、閲覧できる利用者を限定する。
保存期限（photo_retention_days）を過ぎた写真はファイルを削除し、削除日時を記録する。
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from ..clock import Clock, to_db
from ..domain.errors import NotFoundError
from ..repositories import Repositories
from .audit_service import AuditService, Operation
from .authorization import AuthorizationService
from .principal import Principal
from .settings_service import SettingsService

MAX_PHOTO_BYTES = 2 * 1024 * 1024
_SIGNATURES = {b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


class PhotoStorageError(Exception):
    """撮影データが無い・壊れている・保存できない場合のエラー."""


def detect_extension(data: bytes) -> str:
    for signature, ext in _SIGNATURES.items():
        if data.startswith(signature):
            return ext
    raise PhotoStorageError("画像形式が不正です")


class PhotoService:
    def __init__(
        self,
        repos: Repositories,
        clock: Clock,
        settings: SettingsService,
        audit: AuditService,
        authz: AuthorizationService,
        photo_dir: str | Path,
    ):
        self.repos = repos
        self.clock = clock
        self.settings = settings
        self.audit = audit
        self.authz = authz
        self.photo_dir = Path(photo_dir)

    # ---------------------------------------------------------------- 保存
    def store_file(self, session_id: int, student_id: str, data: bytes | None) -> str:
        """写真ファイルを保存し、photo_dir からの相対パスを返す."""
        if not data:
            raise PhotoStorageError("写真データがありません")
        if len(data) > MAX_PHOTO_BYTES:
            raise PhotoStorageError("写真のサイズが大きすぎます")
        ext = detect_extension(data)
        relative = Path(str(session_id)) / f"{student_id}{ext}"
        target = self.photo_dir / relative
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError as exc:
            raise PhotoStorageError(str(exc)) from exc
        return relative.as_posix()

    def register(self, session_id: int, student_id: str, relative_path: str) -> int:
        now = self.clock.now()
        expires = now + timedelta(days=self.settings.photo_retention_days)
        return self.repos.photos.add(student_id, session_id, relative_path, to_db(now), to_db(expires))

    def discard_file(self, relative_path: str) -> None:
        (self.photo_dir / relative_path).unlink(missing_ok=True)

    # ---------------------------------------------------------------- 閲覧
    def open_for_view(self, principal: Principal, photo_id: int) -> Path:
        """閲覧権限を確認し、写真ファイルのパスを返す。閲覧は操作ログに残す."""
        photo = self.repos.photos.get(photo_id)
        if photo is None or photo["deleted_at"] is not None:
            raise NotFoundError("写真が見つかりません（保存期限切れの可能性があります）")
        self.authz.require_session_manager(principal, photo["session_id"])
        path = (self.photo_dir / photo["file_path"]).resolve()
        if self.photo_dir.resolve() not in path.parents or not path.exists():
            raise NotFoundError("写真ファイルが見つかりません")
        self.audit.log(
            principal.user_id,
            Operation.PHOTO_VIEW,
            f"student={photo['student_id']} session={photo['session_id']}",
        )
        return path

    # ---------------------------------------------------------------- 自動削除
    def purge_expired(self) -> int:
        """保存期限を過ぎた写真を削除する。出欠記録と削除日時は保持する."""
        now = to_db(self.clock.now())
        count = 0
        for photo in self.repos.photos.list_expired(now):
            self.discard_file(photo["file_path"])
            with self.repos.db.transaction():
                self.repos.photos.mark_deleted(photo["photo_id"], now)
                self.audit.log(
                    None,
                    Operation.PHOTO_DELETE,
                    f"photo={photo['photo_id']} student={photo['student_id']} session={photo['session_id']}",
                )
            count += 1
        return count
