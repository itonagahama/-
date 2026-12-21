# 出席管理システム

ICカード（学生証）と顔写真撮影を利用した出席管理システムです。
ソフトウェア工学の授業で作成した「出席管理システム 基本設計書（2026年12月17日 提出版）」に基づいて実装しています。

- 言語・フレームワーク: Python 3.11+ / Flask / SQLite
- 画面: 学生用（スマートフォン）S1〜S3、教師用（PC）T1〜T6、教室PC用 C1〜C3、管理者画面
- 機器連携: PaSoRi RC-S300（ローカルエージェント経由）、Webカメラ（ブラウザ標準API）

## セットアップと起動

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

flask --app attendance seed-demo   # DB作成＋デモデータ投入（本日の日付で授業回を作成）
flask --app attendance run         # http://127.0.0.1:5000
```

| 画面 | URL | デモアカウント（パスワードはすべて `password123`） |
|---|---|---|
| 学生（S1〜S3） | `/login?kind=student` | 学籍番号 `23001`〜`23005` |
| 教師（T1〜T6） | `/login` | `tanaka`（情報工学・ネットワーク担当）、`suzuki`（プログラミング担当） |
| 管理者 | `/login` | `admin` |
| 教室PC（C1〜C3） | `/classroom/login` | 端末キー `room1-terminal-key`（情報演習室A） |

デモの学生証 ID: `0123456789ABCDEF`（23001）、`0123456789ABCDE0`〜`0123456789ABCDE3`（23002〜23005）

### 動作確認の流れ

1. 教師 `tanaka` でログインし、ホーム（T2）の「情報工学」で **出席受付を開始** する
2. 別ブラウザで教室PC画面を開き、画面下部の入力欄に学生証 ID を入力して Enter（カードをかざす代わり）
3. 判定結果（C2）またはエラー（C3）が数秒表示され、受付待機（C1）に戻る
4. 教師画面の出欠一覧（T4）→ 詳細・修正（T5）で写真・打刻時刻の確認や修正を行い、最後に **出欠を確定** する
5. 学生 `23001` でログインし、出席履歴（S3）と累積欠課時数を確認する

### PaSoRi RC-S300 を使う場合

教室PCでローカルエージェントを起動すると、受付画面が自動でカード読み取りを待ち受けます。

```bash
pip install -r agent/requirements.txt
python agent/pasori_agent.py            # 実機
python agent/pasori_agent.py --simulate # 実機なし（標準入力のIDをカードとして扱う）
```

### 定期処理

```bash
flask --app attendance purge-photos     # 保存期限を過ぎた顔写真を削除（cron / タスクスケジューラで毎日実行）
```

### 環境変数

| 変数 | 内容 | 既定値 |
|---|---|---|
| `ATTENDANCE_SECRET_KEY` | セッション署名鍵（本番では必ず変更） | `dev-secret-change-me` |
| `ATTENDANCE_DATABASE` | SQLite ファイル | `instance/attendance.sqlite3` |
| `ATTENDANCE_PHOTO_DIR` | 顔写真の保存先 | `instance/photos` |
| `ATTENDANCE_SESSION_MINUTES` | 無操作で再認証を求めるまでの分数 | `30` |
| `ATTENDANCE_SECURE_COOKIE` | HTTPS 運用時は `1` | `0` |
| `ATTENDANCE_CLASSROOM_TERMINALS` | 教室PCの端末キーと教室IDの対応（JSON） | `{"room1-terminal-key": 1}` |

## モジュール設計

依存の向きを **web → services → domain / repositories** の一方向に限定したレイヤード構成です。
業務ルール（出欠判定・欠課時数）は DB や画面から独立した純粋関数にしているため、単体でテストできます。

```
attendance/
├── domain/                    ドメイン層（外部に依存しない業務ルール）
│   ├── status.py              出欠ステータス値（6.1・8.3）
│   ├── judgement.py           出席・遅刻・欠席判定、連続授業判定（F05〜F08 / 6.2・6.3）
│   ├── absence.py             欠課時数の計算（F09 / 6.4）
│   └── errors.py              エラー一覧と利用者への表示文言（11.1）
├── repositories/              データアクセス層（SQL はここだけに書く）
│   ├── schema.sql             15テーブルの定義（8.3）
│   ├── database.py            接続・トランザクション管理
│   └── repositories.py        テーブルごとのリポジトリクラス
├── services/                  アプリケーション層（ユースケース）
│   ├── auth_service.py        利用者認証（F01 / 12.1）
│   ├── authorization.py       ロール・担当授業による認可（10章 / 12.2）
│   ├── checkin_service.py     学生証読み取り→判定→出欠・写真登録（F02〜F04, F16〜F18 / 4.1）
│   ├── reception_service.py   受付開始・出欠確定（3.4 / 14.2）
│   ├── correction_service.py  出欠修正と修正履歴（F13 / 4.2）
│   ├── report_service.py      出欠一覧・集計・CSV出力（F10〜F12, F14）
│   ├── photo_service.py       顔写真の保存・閲覧・期限削除（12.4 / 14.5）
│   ├── admin_service.py       学生・カード・講義・時間割などのマスタ管理（14章）
│   ├── settings_service.py    判定ルール等の設定値（13.3）
│   ├── audit_service.py       操作ログ（12.5）
│   └── container.py           サービスの組み立て（依存性の注入）
├── web/                       プレゼンテーション層（Flask）
│   ├── security.py            ログイン・ロール確認・CSRF対策・セキュリティヘッダ
│   ├── views/                 auth（S1/T1）, student（S2/S3）, teacher（T2〜T6）, classroom（C1〜C3）, admin
│   ├── templates/             画面テンプレート
│   └── static/js/classroom.js 教室PC画面（Screen / Camera / CardSource / Api の各モジュール）
├── clock.py                   時刻取得の抽象化（テストで任意時刻を注入）
└── cli.py                     init-db / seed-demo / create-admin / purge-photos
agent/pasori_agent.py          PaSoRi RC-S300 連携ローカルエージェント（9章）
tests/                         テスト（15章 テスト方針に対応）
```

### 機能と実装の対応

| 機能ID | 機能名 | 実装 |
|---|---|---|
| F01 | 利用者認証 | `services/auth_service.py`, `web/views/auth.py` |
| F02 | 学生証読み取り | `agent/pasori_agent.py`, `static/js/classroom.js`（CardSource） |
| F03 | 出席登録 | `services/checkin_service.py` |
| F04 | 顔写真撮影 | `static/js/classroom.js`（Camera）, `services/photo_service.py` |
| F05〜F07 | 出席・遅刻・欠席判定 | `domain/judgement.py`, `services/reception_service.py`（確定時の欠席） |
| F08 | 連続授業判定 | `domain/judgement.py` |
| F09 | 欠課時数集計 | `domain/absence.py`, `services/report_service.py` |
| F10・F11 | 出欠状況・累積欠課時数確認（学生） | `web/views/student.py` |
| F12・F14 | クラス名簿・出欠状況確認（教師） | `web/views/teacher.py`（T2・T4） |
| F13 | 出欠情報修正 | `services/correction_service.py`, T5 |
| F15〜F18 | 教室PCの授業情報・判定・欠席時限・エラー表示 | `web/views/classroom.py`, `templates/classroom/reception.html` |

### 設計書から補った点

- **教室PCの認証**: 設計書では「教室PCには出席受付に必要な端末権限を割り当てる」とあるため、利用者テーブルは増やさず、環境変数で設定する端末キーで教室PCを認証し、設置教室を特定しています。
- **履修していない学生のカード**: エラー一覧にないため「この授業の履修者として登録されていません」を追加しました。
- **同一カードの再読取（3秒）**: 抑止時間内は前回の判定結果をそのまま再表示し、それ以降は「すでに登録されています」と表示します。
- **連続授業の判定結果表示**: C2 では、1限目が欠席なら2限目の判定を大きく表示し、各時限の判定と欠席した時限を併記します。
- **設定値の初期値**: `absence_conversion_count` は 3 回、`photo_retention_days` は 90 日を初期値としています（運用開始前に管理者画面で変更できます）。

## テスト

```bash
pytest
```

15章のテスト方針に沿って、境界値（8:59:59 / 9:00:00 / 9:00:01 / 9:14:59 / 9:15:00 / 9:15:01）、連続授業、
未登録・無効カード、重複登録、写真撮影失敗、出欠修正の履歴、権限（他人の出欠・担当外授業）、欠課集計（換算・端数・公欠）を確認しています。
