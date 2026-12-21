"""サービスの組み立て（依存性の注入）."""

from __future__ import annotations

from pathlib import Path

from ..clock import Clock
from ..repositories import Database, Repositories
from .admin_service import AdminService
from .audit_service import AuditService
from .auth_service import AuthService
from .authorization import AuthorizationService
from .checkin_service import CheckinService
from .correction_service import CorrectionService
from .photo_service import PhotoService
from .reception_service import ReceptionService
from .report_service import ReportService
from .settings_service import SettingsService


class Services:
    """1つのDB接続に対する全サービスを保持する。Web層はこのクラスだけを知っていればよい."""

    def __init__(self, db: Database, clock: Clock, photo_dir: str | Path):
        self.db = db
        self.clock = clock
        self.repos = Repositories(db)
        self.audit = AuditService(self.repos, clock)
        self.authz = AuthorizationService(self.repos)
        self.settings = SettingsService(self.repos, clock, self.audit)
        self.auth = AuthService(self.repos, self.audit)
        self.photos = PhotoService(self.repos, clock, self.settings, self.audit, self.authz, photo_dir)
        self.checkin = CheckinService(self.repos, clock, self.settings, self.photos)
        self.reception = ReceptionService(self.repos, self.authz)
        self.corrections = CorrectionService(self.repos, clock, self.audit, self.authz)
        self.reports = ReportService(self.repos, self.settings, self.audit, self.authz)
        self.admin = AdminService(self.repos, clock, self.audit, self.authz)
