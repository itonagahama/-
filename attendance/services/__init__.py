"""アプリケーション層（ユースケース）.

各サービスは基本設計書 5.1 の機能一覧に対応する:

    AuthService         F01 利用者認証
    CheckinService      F02 学生証読み取り / F03 出席登録 / F04 顔写真撮影 / F16〜F18 教室PC表示
    ReceptionService    出席受付の開始・出欠確定（F07 未判定→欠席）
    CorrectionService   F13 出欠情報修正（修正履歴の記録）
    ReportService       F10〜F12, F14 出欠状況の参照 / F09 欠課時数集計
    PhotoService        顔写真の保存・閲覧・保存期限後の自動削除
    AdminService        学生・カード・講義・時間割などのマスタ管理（10章・14章）
    SettingsService     判定ルール等の設定値（13.3 保守性）
    AuditService        操作ログ（12.5）
"""

from .container import Services

__all__ = ["Services"]
