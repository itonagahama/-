"""出席管理システム（ICカード・顔写真撮影による出欠管理）.

パッケージ構成（レイヤードアーキテクチャ）::

    attendance/
      domain/        業務ルール（出欠判定・欠課時数計算）。DB・Webに依存しない純粋な関数
      repositories/  データアクセス層。テーブルごとに1クラス（基本設計書 8章）
      services/      アプリケーション層。業務機能 F01〜F18 をユースケース単位で提供
      web/           プレゼンテーション層。画面 S1〜S3 / T1〜T6 / C1〜C3 と管理者画面

依存の向きは web → services → (domain, repositories) の一方向とする。
"""

from .web import create_app

__all__ = ["create_app"]
