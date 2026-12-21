"""業務エラーの定義（設計書 11.1 エラー一覧）.

各エラーは利用者への表示メッセージと、次に行う操作の案内を持つ（13.5 ユーザビリティ）。
"""

from __future__ import annotations


class AttendanceError(Exception):
    code = "error"
    message = "エラーが発生しました"
    guidance = "教師に申し出てください"

    def __init__(self, message: str | None = None, guidance: str | None = None):
        super().__init__(message or self.message)
        if message:
            self.message = message
        if guidance:
            self.guidance = guidance

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "guidance": self.guidance}


class UnregisteredCardError(AttendanceError):
    code = "unregistered_card"
    message = "カードが登録されていません"
    guidance = "教師に申し出てください"


class InvalidCardError(AttendanceError):
    code = "invalid_card"
    message = "このカードは使用できません"
    guidance = "新しい学生証を使用するか、教師に申し出てください"


class DuplicateCheckinError(AttendanceError):
    code = "duplicate"
    message = "すでに登録されています"
    guidance = "登録は完了しています。そのまま着席してください"


class CardReadError(AttendanceError):
    code = "read_failed"
    message = "カードを読み取れませんでした"
    guidance = "学生証をもう一度かざしてください"


class NoOpenSessionError(AttendanceError):
    code = "no_session"
    message = "現在受付中の授業がありません"
    guidance = "教師に受付開始を依頼してください"


class NotEnrolledError(AttendanceError):
    code = "not_enrolled"
    message = "この授業の履修者として登録されていません"
    guidance = "教師に申し出てください"


class AuthenticationError(AttendanceError):
    code = "auth_failed"
    message = "ログインできませんでした"
    guidance = "利用者IDとパスワードを確認してください"


class PermissionDeniedError(AttendanceError):
    code = "forbidden"
    message = "この操作を行う権限がありません"
    guidance = ""


class ValidationError(AttendanceError):
    code = "validation"
    message = "入力内容に誤りがあります"
    guidance = ""


class NotFoundError(AttendanceError):
    code = "not_found"
    message = "対象のデータが見つかりません"
    guidance = ""


class InvalidStateError(AttendanceError):
    code = "invalid_state"
    message = "現在の状態ではこの操作を行えません"
    guidance = ""
