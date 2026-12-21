"""PaSoRi RC-S300 連携ローカルエージェント（設計書 9章 外部インターフェース）.

教室PCで起動し、カードリーダーで読み取った学生証のカード固有ID（IDm）を
受付画面（ブラウザ）へ HTTP で渡す。受付画面は http://127.0.0.1:8765/card をロングポーリングする。

    GET /card?timeout=20
        200 {"uid": "0123456789ABCDEF"}  カードを読み取った
        204                               タイムアウト（カードなし）
        503 {"error": "no_reader"}        カードリーダー未接続

起動方法::

    pip install nfcpy
    python agent/pasori_agent.py                # 実機（PaSoRi）
    python agent/pasori_agent.py --simulate     # 実機なし。標準入力に入力したIDをカードとして扱う

RC-S300 を nfcpy で使うには、OS 側で libusb から利用できるドライバ設定が必要（Windows は Zadig で WinUSB を割り当てる）。
"""

from __future__ import annotations

import argparse
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ALLOWED_ORIGINS = {"*"}  # 運用時は受付画面のオリジンに限定する（例: https://attendance.example.ac.jp）


class CardBridge:
    """カード読み取りスレッドと HTTP ハンドラの橋渡し."""

    def __init__(self):
        self.cards: queue.Queue[str] = queue.Queue(maxsize=10)
        self.reader_ok = False

    def push(self, uid: str) -> None:
        try:
            self.cards.put_nowait(uid.upper())
        except queue.Full:
            pass

    def wait(self, timeout: float) -> str | None:
        try:
            return self.cards.get(timeout=timeout)
        except queue.Empty:
            return None


def run_nfc_reader(bridge: CardBridge, device: str) -> None:
    """nfcpy で FeliCa / Type A のカードを読み取り、IDm（UID）を通知する."""
    import nfc  # 遅延 import（シミュレーション時は不要）

    while True:
        try:
            with nfc.ContactlessFrontend(device) as clf:
                bridge.reader_ok = True

                def on_connect(tag):
                    uid = getattr(tag, "idm", None) or getattr(tag, "identifier", b"")
                    bridge.push(uid.hex())
                    return True  # カードが離れるまで待つ（同一カードの連続読取を防ぐ）

                while True:
                    clf.connect(rdwr={"on-connect": on_connect, "iterations": 1, "interval": 0.2})
        except Exception as exc:  # リーダー未接続・切断
            bridge.reader_ok = False
            print(f"[agent] カードリーダーを確認してください: {exc}")
            time.sleep(3)


def run_simulator(bridge: CardBridge) -> None:
    bridge.reader_ok = True
    print("[agent] シミュレーションモード: カードIDを入力して Enter")
    while True:
        line = input().strip()
        if line:
            bridge.push(line)


def make_handler(bridge: CardBridge):
    class Handler(BaseHTTPRequestHandler):
        def _cors(self):
            origin = self.headers.get("Origin", "*")
            allow = "*" if "*" in ALLOWED_ORIGINS else (origin if origin in ALLOWED_ORIGINS else "")
            if allow:
                self.send_header("Access-Control-Allow-Origin", allow)
            self.send_header("Access-Control-Allow-Private-Network", "true")

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET")
            self.end_headers()

        def do_GET(self):
            url = urlparse(self.path)
            if url.path != "/card":
                self.send_response(404)
                self.end_headers()
                return
            if not bridge.reader_ok:
                self._json(503, {"error": "no_reader"})
                return
            timeout = min(float(parse_qs(url.query).get("timeout", ["20"])[0]), 30.0)
            uid = bridge.wait(timeout)
            if uid is None:
                self.send_response(204)
                self._cors()
                self.end_headers()
            else:
                self._json(200, {"uid": uid})

        def _json(self, status: int, body: dict):
            data = json.dumps(body).encode()
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--device", default="usb", help="nfcpy のデバイス指定（既定: usb）")
    parser.add_argument("--simulate", action="store_true", help="実機を使わず標準入力からカードIDを受け取る")
    args = parser.parse_args()

    bridge = CardBridge()
    target = run_simulator if args.simulate else run_nfc_reader
    reader_args = (bridge,) if args.simulate else (bridge, args.device)
    threading.Thread(target=target, args=reader_args, daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(bridge))
    print(f"[agent] http://127.0.0.1:{args.port}/card で待機中")
    server.serve_forever()


if __name__ == "__main__":
    main()
