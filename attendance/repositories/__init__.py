"""データアクセス層.

テーブル（基本設計書 8.3）ごとにリポジトリクラスを1つ用意し、SQL はこの層に閉じ込める。
上位層（services）は SQL を直接書かず、リポジトリのメソッドを通してデータを扱う。
"""

from .database import Database, connect, init_schema
from .repositories import Repositories

__all__ = ["Database", "Repositories", "connect", "init_schema"]
