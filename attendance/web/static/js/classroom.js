/*
 * 教室PC 受付画面（C1 受付待機 / C2 判定結果 / C3 エラー）
 *
 * モジュール構成:
 *   Screen      … 画面状態の切り替え（C1 ⇄ C2 / C3）
 *   Camera      … Webカメラ制御と静止画キャプチャ（F04）
 *   CardSource  … PaSoRi 連携エージェント / キーボード入力からカードIDを受け取る（F02）
 *   Api         … サーバーとの通信（F03 出席登録・F15 授業情報）
 */
(() => {
  "use strict";
  const app = document.getElementById("app");
  const cfg = {
    sessionUrl: app.dataset.sessionUrl,
    checkinUrl: app.dataset.checkinUrl,
    csrf: app.dataset.csrf,
    duplicateMs: Number(app.dataset.duplicateSeconds) * 1000,
    resultMs: Number(app.dataset.resultSeconds) * 1000,
    agentUrl: app.dataset.agentUrl,
  };
  const $ = (id) => document.getElementById(id);

  // ------------------------------------------------------------ Screen
  const Screen = {
    timer: null,
    busy: false,
    show(name) {
      for (const el of document.querySelectorAll(".screen")) el.classList.remove("active");
      $("screen-" + name).classList.add("active");
    },
    wait() {
      clearTimeout(this.timer);
      this.busy = false;
      document.body.dataset.state = "wait";
      this.show("wait");
    },
    result(data) {
      document.body.dataset.state = "result-" + data.headline.value;
      $("result-status").textContent = data.headline.label;
      const halves = data.second_half
        ? `1限目: ${data.first_half.label} ／ 2限目: ${data.second_half.label}`
        : "";
      $("result-detail").textContent =
        `学籍番号 ${data.student_id}　登録時刻 ${data.checked_at}` + (data.repeated ? "（登録済み）" : "");
      $("result-periods").textContent =
        halves + (data.absent_periods.length ? `　欠席した時限: ${data.absent_periods.join("・")}限目` : "");
      $("result-warning").textContent = data.warnings.join(" ／ ");
      this.show("result");
      this.later();
    },
    error(err) {
      document.body.dataset.state = "error";
      $("error-title").textContent = err.message;
      $("error-guidance").textContent = err.guidance || "";
      this.show("error");
      this.later();
    },
    later() {
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.wait(), cfg.resultMs); // 数秒後に C1 へ自動復帰
    },
  };

  // ------------------------------------------------------------ Camera
  const Camera = {
    stream: null,
    async start() {
      try {
        this.stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false });
        $("camera").srcObject = this.stream;
        setDevice("camera-status", "カメラ: 接続", true);
      } catch (e) {
        setDevice("camera-status", "カメラ: 未接続", false);
      }
    },
    capture() {
      const video = $("camera");
      if (!this.stream || !video.videoWidth) return null; // 撮影失敗 → 出欠のみ登録
      const canvas = $("snapshot");
      canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL("image/jpeg", 0.85);
    },
  };

  function setDevice(id, text, ok) {
    const el = $(id);
    el.textContent = text;
    el.classList.toggle("ok", ok);
    el.classList.toggle("ng", !ok);
  }

  // ------------------------------------------------------------ Api
  const Api = {
    async session() {
      const res = await fetch(cfg.sessionUrl, { headers: { Accept: "application/json" } });
      if (!res.ok) throw new Error(res.status);
      return res.json();
    },
    async checkin(uid, photo) {
      const res = await fetch(cfg.checkinUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": cfg.csrf, Accept: "application/json" },
        body: JSON.stringify({ card_uid: uid, photo }),
      });
      return res.json();
    },
  };

  const NETWORK_ERROR = { message: "サーバーに接続できません", guidance: "教師に申し出てください" };
  const READER_ERROR = { message: "カードリーダーを確認してください", guidance: "接続を確認するか、教師に申し出てください" };

  // ------------------------------------------------------------ 打刻処理
  const lastRead = { uid: null, at: 0 };

  async function onCard(uid) {
    uid = (uid || "").trim();
    if (!uid) {
      Screen.error({ message: "カードを読み取れませんでした", guidance: "学生証をもう一度かざしてください" });
      return;
    }
    const now = Date.now();
    if (uid === lastRead.uid && now - lastRead.at < cfg.duplicateMs) return; // 同一カード再読取の抑止
    if (Screen.busy) return;
    lastRead.uid = uid;
    lastRead.at = now;
    Screen.busy = true;
    const photo = Camera.capture();
    try {
      const data = await Api.checkin(uid, photo);
      if (data.ok) Screen.result(data);
      else Screen.error(data.error);
    } catch (e) {
      Screen.error(NETWORK_ERROR);
    }
  }

  // ------------------------------------------------------------ CardSource
  const CardSource = {
    // PaSoRi 連携エージェント（agent/pasori_agent.py）をロングポーリングする
    async pollAgent() {
      for (;;) {
        try {
          const res = await fetch(cfg.agentUrl + "/card?timeout=20", { cache: "no-store" });
          if (res.status === 200) {
            setDevice("reader-status", "カードリーダー: 接続", true);
            const body = await res.json();
            await onCard(body.uid);
          } else if (res.status === 204) {
            setDevice("reader-status", "カードリーダー: 接続", true);
          } else {
            setDevice("reader-status", "カードリーダー: 未接続", false);
            if (!Screen.busy) Screen.error(READER_ERROR);
            await sleep(5000);
          }
        } catch (e) {
          setDevice("reader-status", "カードリーダー: エージェント未起動（キーボード入力可）", false);
          await sleep(5000);
        }
      }
    },
    // キーボードウェッジ型リーダーや動作確認用の手入力
    bindKeyboard() {
      $("manual-form").addEventListener("submit", (ev) => {
        ev.preventDefault();
        const input = $("manual-uid");
        onCard(input.value);
        input.value = "";
      });
    },
  };

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ------------------------------------------------------------ 授業情報（F15）
  const WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"];
  async function refreshSession() {
    try {
      const data = await Api.session();
      const d = new Date();
      $("today").textContent = `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日（${WEEKDAYS[d.getDay()]}）`;
      if (data.session) {
        const s = data.session;
        $("course-name").textContent = s.course_name;
        $("course-time").textContent = s.second_half_start_time
          ? `1限目 ${s.start_time} 開始 ／ 2限目 ${s.second_half_start_time} 開始`
          : `${s.start_time} 開始`;
        app.classList.remove("no-session");
      } else {
        $("course-name").textContent = data.error.message;
        $("course-time").textContent = data.error.guidance;
        app.classList.add("no-session");
      }
    } catch (e) {
      $("course-name").textContent = NETWORK_ERROR.message;
      $("course-time").textContent = NETWORK_ERROR.guidance;
    }
  }

  function tick() {
    $("clock").textContent = new Date().toLocaleTimeString("ja-JP", { hour12: false });
  }

  // ------------------------------------------------------------ 起動
  Screen.wait();
  tick();
  setInterval(tick, 1000);
  refreshSession();
  setInterval(refreshSession, 15000);
  Camera.start();
  CardSource.bindKeyboard();
  CardSource.pollAgent();
})();
