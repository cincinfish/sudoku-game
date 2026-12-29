// 數獨網頁版的畫面與操作。規則全部在 Python 核心（worker.js → sudoku_web.py → sudoku/engine），
// 這裡只負責畫面、輸入、計時顯示、存檔與紀錄（localStorage）。行為對照桌面版 sudoku/ui/app.py。
"use strict";

const FLASH_MS = 800; // 填錯紅閃多久
const END_DIALOG_DELAY_MS = 350; // 結束後多久跳結算（填錯結束時改用 FLASH_MS）
const AUTOSAVE_MS = 10_000; // 進行中每隔幾秒自動存一次（每次操作也會存）
const TICK_MS = 200;
const SAVE_KEY = "sudoku.save";
const RECORDS_KEY = "sudoku.records";
const RECORDS_VERSION = 1;
const DIFFICULTY_ORDER = ["easy", "normal", "hard"];

const $ = (id) => document.getElementById(id);

// ---- 和 Worker 溝通 ----

const worker = new Worker("worker.js");
const pending = new Map();
let nextCallId = 1;

worker.onmessage = ({ data }) => {
  const entry = pending.get(data.id);
  if (!entry) return;
  pending.delete(data.id);
  if (data.ok) entry.resolve(data.result);
  else entry.reject(new Error(data.error));
};
worker.onerror = (event) => {
  event.preventDefault();
  const error = new Error(event.message || "遊戲核心載入失敗");
  for (const entry of pending.values()) entry.reject(error);
  pending.clear();
  setStatus(`遊戲核心載入失敗：${error.message}。請檢查網路後重新整理。`, true);
};

function call(method, ...args) {
  // JS 的 null 在 Pyodide 裡不是 None：結尾沒有值的參數直接不傳，讓 Python 用預設值
  while (
    args.length &&
    (args[args.length - 1] === null || args[args.length - 1] === undefined)
  )
    args.pop();
  return new Promise((resolve, reject) => {
    const id = nextCallId++;
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, method, args });
  });
}

// ---- 狀態 ----

let info = null; // 難度設定、命數、罰時（從 Python 核心取得）
let game = null; // 最近一次從核心拿到的遊戲狀態
let snapshotAt = 0; // 拿到 game 的時間（performance.now），用來在兩次操作之間推算時間
let selected = 40;
let mode = "fill";
let flash = null; // { index, digit }
let flashTimer = null;
let penaltyTimer = null;
let endTimer = null;
let finishedHandled = false;
let lastSaveAt = 0;
let busy = false;
let screen = "menu";
let records = emptyRecords();
let storageWarned = false;

// ---- 小工具 ----

function formatTime(seconds) {
  seconds = Math.max(0, Math.floor(seconds));
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function elapsedNow() {
  if (!game) return 0;
  const running =
    game.status === "playing" ? (performance.now() - snapshotAt) / 1000 : 0;
  return game.elapsed + running;
}

const playSeconds = () => Math.floor(elapsedNow());
const displaySeconds = () => playSeconds() + (game ? game.penalty : 0);
const inProgress = () =>
  game && (game.status === "playing" || game.status === "paused");
// 核心還沒載入完成前（開始畫面先顯示紀錄時）用這組名稱
const DEFAULT_LABELS = { easy: "簡單", normal: "普通", hard: "困難" };
const labelOf = (difficulty) =>
  info?.difficulties.find((d) => d.value === difficulty)?.label ??
  DEFAULT_LABELS[difficulty] ??
  difficulty;

function setGame(state) {
  game = state;
  snapshotAt = performance.now();
}

// ---- localStorage：存檔與紀錄（格式和桌面版的 save.json、records.json 相同） ----

function storageGet(key) {
  try {
    return localStorage.getItem(key);
  } catch (err) {
    warnStorage(err);
    return null;
  }
}

function storageSet(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch (err) {
    warnStorage(err);
  }
}

function warnStorage(err) {
  if (storageWarned) return;
  storageWarned = true;
  warn(
    "進度沒有存成功",
    `${err.message}\n瀏覽器可能關閉了網站資料儲存（例如無痕模式）。遊戲可以繼續玩，但關掉後無法繼續。`,
  );
}

// 壞掉的資料不悄悄清空：改存到「原本的鍵名.corrupt-時間」再提示
function quarantine(key, reason) {
  const raw = storageGet(key);
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const stamp =
    `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-` +
    `${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
  const backup = `${key}.corrupt-${stamp}`;
  if (raw !== null) storageSet(backup, raw);
  storageSet(key, null);
  return `${reason}\n舊資料保留在瀏覽器 localStorage 的「${backup}」。`;
}

function saveNow() {
  if (!game || !game.save) return;
  lastSaveAt = performance.now();
  // 存檔裡的時間用目前推算的值，關分頁時不用等核心回覆也能存到最新進度
  const data = {
    ...game.save,
    elapsed: Math.round(elapsedNow() * 1000) / 1000,
  };
  storageSet(SAVE_KEY, JSON.stringify(data));
}

const deleteSave = () => storageSet(SAVE_KEY, null);

function emptyStats() {
  return {
    finished: 0,
    won: 0,
    best_seconds: null,
    best_puzzle_id: null,
    total_play_seconds: 0,
  };
}

function emptyRecords() {
  return Object.fromEntries(DIFFICULTY_ORDER.map((d) => [d, emptyStats()]));
}

function parseStats(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw))
    throw new Error("統計資料不是物件");
  const stats = emptyStats();
  for (const name of ["finished", "won", "total_play_seconds"]) {
    const value = raw[name] ?? 0;
    if (!Number.isInteger(value) || value < 0)
      throw new Error(`${name} 必須是非負整數`);
    stats[name] = value;
  }
  if (stats.won > stats.finished) throw new Error("過關局數大於完成局數");
  const best = raw.best_seconds ?? null;
  if (best !== null && (!Number.isInteger(best) || best < 0))
    throw new Error("best_seconds 格式錯誤");
  const bestId = raw.best_puzzle_id ?? null;
  if (bestId !== null && typeof bestId !== "string")
    throw new Error("best_puzzle_id 格式錯誤");
  stats.best_seconds = best;
  stats.best_puzzle_id = bestId;
  return stats;
}

function loadRecords() {
  const raw = storageGet(RECORDS_KEY);
  if (raw === null) return emptyRecords();
  try {
    const data = JSON.parse(raw);
    if (!data || typeof data !== "object") throw new Error("最外層不是物件");
    if (data.version !== RECORDS_VERSION)
      throw new Error(`不支援的版本 ${data.version}`);
    const result = emptyRecords();
    const per = data.difficulties ?? {};
    for (const d of DIFFICULTY_ORDER)
      if (d in per) result[d] = parseStats(per[d]);
    return result;
  } catch (err) {
    warn(
      "紀錄損毀",
      quarantine(
        RECORDS_KEY,
        `紀錄內容損毀（${err.message}），已改用新的紀錄。`,
      ),
    );
    return emptyRecords();
  }
}

function saveRecords() {
  storageSet(
    RECORDS_KEY,
    JSON.stringify({ version: RECORDS_VERSION, difficulties: records }),
  );
}

// 其他分頁可能更新過紀錄：改之前先重讀，才不會用舊的蓋掉
function reloadRecords() {
  if (storageGet(RECORDS_KEY) !== null) records = loadRecords();
}

function recordFinished(difficulty, won, display, play, puzzleId) {
  reloadRecords();
  const stats = records[difficulty];
  stats.finished += 1;
  stats.total_play_seconds += play;
  let newBest = false;
  if (won) {
    stats.won += 1;
    if (stats.best_seconds === null || display < stats.best_seconds) {
      stats.best_seconds = display;
      stats.best_puzzle_id = puzzleId;
      newBest = true;
    }
  }
  saveRecords();
  return newBest;
}

function recordAbandoned(difficulty, play) {
  reloadRecords();
  records[difficulty].total_play_seconds += play;
  saveRecords();
}

// ---- 對話框 ----

let dialogChain = Promise.resolve();

// buttons: [{ value, label, primary }]；按 Esc 回傳 cancel
function askChoice({
  title,
  message = "",
  detail = "",
  rows = [],
  buttons,
  cancel = null,
}) {
  const run = () =>
    new Promise((resolve) => {
      const dialog = $("dialog");
      $("dialog-title").textContent = title;
      $("dialog-message").textContent = message;
      $("dialog-detail").textContent = detail;
      const table = $("dialog-rows");
      table.replaceChildren(
        ...rows.map(([key, value]) => {
          const tr = document.createElement("tr");
          const th = document.createElement("th");
          const td = document.createElement("td");
          th.textContent = key;
          td.textContent = value;
          tr.append(th, td);
          return tr;
        }),
      );
      const box = $("dialog-buttons");
      box.replaceChildren(
        ...buttons.map(({ value, label, primary }) => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = primary ? "btn primary" : "btn";
          button.textContent = label;
          button.addEventListener("click", () => dialog.close(value));
          return button;
        }),
      );
      dialog.returnValue = "";
      dialog.addEventListener(
        "close",
        () => resolve(dialog.returnValue || cancel),
        { once: true },
      );
      dialog.showModal();
      const primary = box.querySelector(".primary");
      if (primary) primary.focus();
    });
  const result = dialogChain.then(run);
  dialogChain = result.catch(() => {});
  return result;
}

const dialogOpen = () => $("dialog").open;

function warn(title, message) {
  if (screen === "play") pauseIfPlaying();
  askChoice({
    title,
    detail: message,
    buttons: [{ value: "ok", label: "知道了", primary: true }],
    cancel: "ok",
  });
}

// ---- 開始畫面 ----

let flowBusy = false;

// 開局、繼續、放棄這些流程中間會等核心或對話框：一次只跑一個，連點兩下時第二下不算
function exclusive(flow) {
  return async (...args) => {
    if (flowBusy) return;
    flowBusy = true;
    try {
      await flow(...args);
    } finally {
      flowBusy = false;
    }
  };
}

function setStatus(text, error = false) {
  const el = $("status");
  el.textContent = text;
  el.className = error ? "error status" : "muted status";
}

function renderDifficulties() {
  const box = $("difficulties");
  box.replaceChildren(
    ...info.difficulties.map((d) => {
      const wrap = document.createElement("div");
      wrap.className = "difficulty";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn";
      button.textContent = d.label;
      button.addEventListener(
        "click",
        exclusive(() => startNew(d.value)),
      );
      const note = document.createElement("span");
      note.className = "muted small";
      note.textContent = `提示 ${d.min_clues}–${d.max_clues} 個`;
      wrap.append(button, note);
      return wrap;
    }),
  );
}

function renderRecords() {
  const tbody = $("records").querySelector("tbody");
  tbody.replaceChildren(
    ...DIFFICULTY_ORDER.map((d) => {
      const s = records[d];
      const cells = [
        labelOf(d),
        s.best_seconds !== null ? formatTime(s.best_seconds) : "—",
        `${s.won}／${s.finished}`,
        s.finished ? `${Math.round((s.won / s.finished) * 100)}%` : "—",
        formatTime(s.total_play_seconds),
      ];
      const tr = document.createElement("tr");
      for (const text of cells) {
        const td = document.createElement("td");
        td.textContent = text;
        tr.append(td);
      }
      return tr;
    }),
  );
}

function setMenuEnabled(enabled) {
  for (const button of document.querySelectorAll("#menu button"))
    button.disabled = !enabled;
  $("id-input").disabled = !enabled;
}

// 讀存檔並驗證；不正確的存檔會備份後提示。回傳摘要或 null
async function readSavedSummary() {
  const raw = storageGet(SAVE_KEY);
  if (raw === null) return null;
  try {
    return { raw, ...(await call("peek_save", raw)) };
  } catch (err) {
    warn(
      "存檔內容不正確",
      quarantine(SAVE_KEY, `存檔內容不正確（${err.message}）。`),
    );
    return null;
  }
}

async function showMenu() {
  clearTimers();
  screen = "menu";
  $("play").hidden = true;
  $("menu").hidden = false;
  document.title = "數獨";
  reloadRecords();
  renderRecords();
  const button = $("continue");
  button.hidden = true;
  if (!info) return;
  const saved = await readSavedSummary();
  if (saved && screen === "menu") {
    button.textContent = `繼續上次的遊戲　${saved.label} · ${formatTime(saved.display_seconds)} · 剩 ${saved.lives} 條命`;
    button.hidden = false;
  }
}

// 有沒玩完的存檔時先問要不要放棄。回傳 true 代表可以開局（沒有存檔，或玩家同意放棄）
async function confirmAbandonSaved() {
  const saved = await readSavedSummary();
  if (saved) {
    const choice = await askChoice({
      title: "開新遊戲",
      message: "要放棄上次沒玩完的那一局嗎？",
      detail: `${saved.label} · ${formatTime(saved.display_seconds)} · 剩 ${saved.lives} 條命`,
      buttons: [
        { value: "abandon", label: "放棄那一局" },
        { value: "cancel", label: "取消", primary: true },
      ],
      cancel: "cancel",
    });
    if (choice !== "abandon") return false;
    recordAbandoned(saved.difficulty, saved.play_seconds);
    deleteSave();
    $("continue").hidden = true;
  }
  return true;
}

async function startNew(difficulty, seed = null) {
  if (busy || !info) return;
  if (!(await confirmAbandonSaved())) return;
  busy = true;
  $("id-error").textContent = "";
  setStatus(`產生${labelOf(difficulty)}題目中…`);
  setMenuEnabled(false);
  try {
    begin(await call("new_game", difficulty, seed));
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    busy = false;
    setMenuEnabled(true);
    if (screen === "menu" && !$("status").classList.contains("error"))
      setStatus("");
  }
}

async function startFromId(text) {
  if (busy || !info) return;
  let parsed;
  try {
    parsed = await call("parse_id", text);
  } catch (err) {
    $("id-error").textContent = err.message;
    return;
  }
  await startNew(parsed.difficulty, parsed.seed);
}

async function continueSaved() {
  if (busy) return;
  const raw = storageGet(SAVE_KEY);
  if (raw === null) return showMenu();
  try {
    begin(await call("load", raw));
  } catch (err) {
    warn(
      "存檔內容不正確",
      quarantine(SAVE_KEY, `存檔內容不正確（${err.message}）。`),
    );
    showMenu();
  }
}

function begin(state) {
  clearTimers();
  setGame(state);
  selected = 40;
  mode = "fill";
  flash = null;
  finishedHandled = false;
  screen = "play";
  $("menu").hidden = true;
  $("play").hidden = false;
  document.title = `數獨 · ${state.label} #${state.puzzle_id}`;
  setStatus("");
  refresh();
  saveNow(); // 要在切到遊戲畫面之後：存檔失敗跳警告時才會一起暫停
  if (document.hidden) pauseIfPlaying(); // 出題時已經切走分頁
}

// ---- 盤面 ----

const cells = [];

function buildBoard() {
  const board = $("board");
  for (let i = 0; i < 81; i++) {
    const cell = document.createElement("div");
    const row = Math.floor(i / 9);
    const col = i % 9;
    cell.className = `cell r${row} c${col}`;
    cell.setAttribute("role", "gridcell");
    cell.addEventListener("click", () => onCellClick(i));
    board.append(cell);
    cells.push(cell);
  }
  const overlay = document.createElement("div");
  overlay.className = "pause-overlay";
  overlay.id = "pause-overlay";
  overlay.hidden = true;
  overlay.innerHTML = "<strong>已暫停</strong><span class='muted'></span>";
  overlay.querySelector("span").textContent = matchMedia("(hover: none)")
    .matches
    ? "點這裡繼續"
    : "按 P、Esc 或點這裡繼續";
  overlay.addEventListener("click", () => onCellClick(null));
  board.append(overlay);

  const pad = $("pad");
  for (let d = 1; d <= 9; d++) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn";
    button.innerHTML = `${d}<span class="count"></span>`;
    button.addEventListener("click", () => inputDigit(d));
    pad.append(button);
  }
}

const PEERS = Array.from({ length: 81 }, (_, i) => {
  const r = Math.floor(i / 9);
  const c = i % 9;
  const b = Math.floor(r / 3) * 3 + Math.floor(c / 3);
  const set = new Set();
  for (let j = 0; j < 81; j++) {
    const rj = Math.floor(j / 9);
    const cj = j % 9;
    const bj = Math.floor(rj / 3) * 3 + Math.floor(cj / 3);
    if (j !== i && (rj === r || cj === c || bj === b)) set.add(j);
  }
  return set;
});

function renderBoard() {
  const paused = game.status === "paused";
  $("pause-overlay").hidden = !paused;
  const values = game.values;
  const selValue = !paused && selected !== null ? values[selected] : 0;
  const peers = !paused && selected !== null ? PEERS[selected] : new Set();
  const hinted = new Set(game.hinted);
  for (let i = 0; i < 81; i++) {
    const cell = cells[i];
    const classes = [cell.classList[0], cell.classList[1], cell.classList[2]];
    let html = "";
    if (!paused) {
      if (i === selected) classes.push("selected");
      else if (selValue && values[i] === selValue) classes.push("same");
      else if (peers.has(i)) classes.push("peer");
      if (flash && flash.index === i) {
        classes.push("wrong");
        html = String(flash.digit);
      } else if (values[i]) {
        classes.push(
          game.given[i] ? "given" : hinted.has(i) ? "hinted" : "player",
        );
        html = String(values[i]);
      } else if (game.notes[i]) {
        const spans = [];
        for (let d = 1; d <= 9; d++) {
          const on = game.notes[i] & (1 << (d - 1));
          spans.push(
            on
              ? `<span${d === selValue ? " class='match'" : ""}>${d}</span>`
              : "<span></span>",
          );
        }
        html = `<div class="notes">${spans.join("")}</div>`;
      }
    }
    cell.className = classes.join(" ");
    if (cell.innerHTML !== html) cell.innerHTML = html;
  }
}

function refresh() {
  if (screen !== "play" || !game) return;
  const playing = game.status === "playing";
  renderBoard();
  // 難度和編號分開，手機上換行時編號不會從中間斷開
  const label = document.createElement("span");
  const id = document.createElement("span");
  label.textContent = `${game.label} ·`;
  id.textContent = `#${game.puzzle_id}`;
  label.className = id.className = "nowrap";
  $("info").replaceChildren(label, " ", id);
  $("timer").textContent = formatTime(displaySeconds());
  const hearts = $("hearts");
  hearts.replaceChildren(
    ...Array.from({ length: info.max_lives }, (_, k) => {
      const span = document.createElement("span");
      span.textContent = "♥︎"; // 加 U+FE0E：手機上不要變成彩色 emoji，才看得出哪幾條命用掉了
      span.className = k < game.lives ? "on" : "off";
      return span;
    }),
  );
  $("lives-text").textContent = `${game.lives}/${info.max_lives}`;
  $("mode-fill").classList.toggle("selected", mode === "fill");
  $("mode-note").classList.toggle("selected", mode === "note");
  for (const id of ["mode-fill", "mode-note", "clear", "hint"])
    $(id).disabled = !playing;
  $("pause").disabled = !inProgress();
  $("pause").textContent = game.status === "paused" ? "繼續" : "暫停";
  [...$("pad").children].forEach((button, k) => {
    const left = game.remaining[k];
    button.disabled = !playing || left === 0;
    button.querySelector(".count").textContent = left > 0 ? String(left) : "";
  });
}

// ---- 輸入 ----

let actionChain = Promise.resolve();

// 依序把操作送給核心；遊戲已經結束還在路上的操作直接略過
function act(method, ...args) {
  const run = async () => {
    if (!game) return null;
    try {
      const state = await call(method, ...args);
      if (!game) return null; // 等待時這一局已經讓給另一個分頁
      setGame(state);
      return state;
    } catch (err) {
      if (inProgress()) console.warn(`${method} 失敗：`, err.message);
      return null;
    }
  };
  const result = actionChain.then(run);
  actionChain = result.catch(() => {});
  return result;
}

function afterChange() {
  if (inProgress()) saveNow();
  refresh();
}

function onCellClick(index) {
  if (!game) return;
  if (game.status === "paused") {
    togglePause();
    return;
  }
  if (index !== null) {
    selected = index;
    refresh();
  }
}

function moveSelection(dRow, dCol) {
  const cur = selected ?? 40;
  const row = (Math.floor(cur / 9) + dRow + 9) % 9;
  const col = ((cur % 9) + dCol + 9) % 9;
  selected = row * 9 + col;
  refresh();
}

function setMode(next) {
  if (game && game.status === "playing") {
    mode = next;
    refresh();
  }
}

async function inputDigit(digit) {
  if (!game || game.status !== "playing" || selected === null) return;
  const index = selected;
  if (mode === "note") {
    const state = await act("toggle_note", index, digit);
    if (state && state.result === "changed") afterChange();
    return;
  }
  if (game.values[index]) return; // 已經有數字的格子不用問核心
  const state = await act("place", index, digit);
  if (!state || state.result === "ignored") return;
  if (state.result === "wrong") {
    showFlash(index, digit);
    flashPenalty(`+${info.mistake_penalty}s`);
  }
  afterChange();
  if (!inProgress())
    onFinished(state.result === "wrong" ? FLASH_MS : END_DIALOG_DELAY_MS);
}

async function clearNotes() {
  if (!game || game.status !== "playing" || selected === null) return;
  const state = await act("clear_notes", selected);
  if (state && state.result === "changed") afterChange();
}

async function useHint() {
  if (!game || game.status !== "playing") return;
  const state = await act("hint", selected);
  if (!state) return;
  selected = state.index;
  flashPenalty(`+${info.hint_penalty}s`);
  afterChange();
  if (!inProgress()) onFinished(END_DIALOG_DELAY_MS);
}

let pauseInFlight = false;

// 連點兩下（例如雙擊暫停遮罩）時，第二下在第一下還沒回來前不算數，避免剛繼續又被暫停
async function togglePause() {
  if (!inProgress() || pauseInFlight) return;
  pauseInFlight = true;
  try {
    const wasPlaying = game.status === "playing";
    if (wasPlaying) saveNow();
    await act("toggle_pause");
    if (wasPlaying) saveNow();
    refresh();
  } finally {
    pauseInFlight = false;
  }
}

// 已經暫停時也照送：「繼續」可能還在路上，pause 送兩次也還是暫停
async function pauseIfPlaying() {
  if (!inProgress()) return;
  if (game.status === "playing") saveNow();
  await act("pause");
  refresh();
}

async function requestNewGame() {
  if (game && inProgress()) {
    const wasPlaying = game.status === "playing";
    await pauseIfPlaying();
    const choice = await askChoice({
      title: "開新遊戲",
      message: "要放棄這一局嗎？",
      detail: "這一局的進度不會保留。",
      buttons: [
        { value: "abandon", label: "放棄這一局" },
        { value: "keep", label: "繼續玩", primary: true },
      ],
      cancel: "keep",
    });
    if (!game) return; // 對話框開著時這一局已經讓給另一個分頁
    if (choice !== "abandon") {
      if (wasPlaying && game.status === "paused") await togglePause();
      refresh();
      return;
    }
    recordAbandoned(game.difficulty, playSeconds());
    deleteSave();
  }
  game = null;
  await call("quit_game").catch(() => {});
  showMenu();
}

// ---- 結束 ----

function onFinished(delay) {
  if (finishedHandled || !game) return;
  finishedHandled = true;
  const won = game.status === "won";
  const newBest = recordFinished(
    game.difficulty,
    won,
    displaySeconds(),
    playSeconds(),
    game.puzzle_id,
  );
  deleteSave();
  refresh();
  endTimer = setTimeout(() => showEndDialog(won, newBest), delay);
}

async function showEndDialog(won, newBest) {
  endTimer = null;
  if (!game) return;
  const penalties = [];
  if (game.mistakes)
    penalties.push(
      `填錯 ${game.mistakes} 次 +${game.mistakes * info.mistake_penalty} 秒`,
    );
  if (game.hints)
    penalties.push(
      `提示 ${game.hints} 次 +${game.hints * info.hint_penalty} 秒`,
    );
  const rows = [
    ["實際時間", formatTime(playSeconds())],
    ["罰時", penalties.length ? penalties.join("、") : "無"],
    ["總時間", formatTime(displaySeconds())],
  ];
  if (won) rows.push(["剩餘命", `${game.lives}/${info.max_lives}`]);
  const choice = await askChoice({
    title: won ? "過關" : "遊戲失敗",
    message: won
      ? `完成了！${newBest ? "　新紀錄！" : ""}`
      : `${info.max_lives} 條命都用完了`,
    rows,
    buttons: [
      { value: "restart", label: "重玩這題" },
      { value: "new", label: "新遊戲", primary: true },
    ],
    cancel: null,
  });
  if (choice === "restart") {
    // 這一局結束後，另一個分頁可能已經開了新的一局
    if (!(await confirmAbandonSaved())) return showEndDialog(won, newBest);
    const state = await act("restart");
    if (state) begin(state);
  } else if (choice === "new") {
    game = null;
    await call("quit_game").catch(() => {});
    showMenu();
  } else {
    refresh(); // 按 Esc 關掉：留在盤面看結果
  }
}

// ---- 閃爍、計時 ----

function showFlash(index, digit) {
  flash = { index, digit };
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => {
    flash = null;
    flashTimer = null;
    refresh();
  }, FLASH_MS);
}

function flashPenalty(text) {
  $("penalty").textContent = text;
  clearTimeout(penaltyTimer);
  penaltyTimer = setTimeout(() => ($("penalty").textContent = ""), 1500);
}

function clearTimers() {
  clearTimeout(flashTimer);
  clearTimeout(endTimer);
  clearTimeout(penaltyTimer);
  flashTimer = endTimer = penaltyTimer = null;
  flash = null;
  $("penalty").textContent = "";
}

setInterval(() => {
  if (screen !== "play" || !game) return;
  $("timer").textContent = formatTime(displaySeconds());
  if (
    game.status === "playing" &&
    performance.now() - lastSaveAt >= AUTOSAVE_MS
  )
    saveNow();
}, TICK_MS);

// ---- 鍵盤 ----

const ARROWS = {
  ArrowUp: [-1, 0],
  ArrowDown: [1, 0],
  ArrowLeft: [0, -1],
  ArrowRight: [0, 1],
};

function digitFromEvent(event) {
  if (/^[1-9]$/.test(event.key)) return Number(event.key);
  // 開著注音等輸入法時 key 會是 "Process" 或注音符號，改看實體按鍵位置。
  // Home、End 這類有名字的按鍵除外：NumLock 關著時，它們的位置也是 Numpad7、Numpad1
  if (event.key.length > 1 && !["Process", "Unidentified"].includes(event.key))
    return null;
  const match = /^(?:Digit|Numpad)([1-9])$/.exec(event.code);
  return match ? Number(match[1]) : null;
}

document.addEventListener("keydown", (event) => {
  if (screen !== "play" || !game || dialogOpen()) return;
  if (event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.target instanceof HTMLInputElement) return;
  const key = event.key;
  // 按住不放會連續觸發：只有方向鍵可以連續移動，其他按鍵只算第一下（否則按住錯的數字會連扣好幾條命）
  if (event.repeat && !(key in ARROWS)) {
    if (key === " ") event.preventDefault(); // 按住空白鍵時頁面不要捲動
    return;
  }
  let handled = true;
  if (key === "p" || key === "P" || key === "Escape") togglePause();
  else if (game.status !== "playing") handled = false;
  else if (key in ARROWS) moveSelection(...ARROWS[key]);
  else if (digitFromEvent(event) !== null) inputDigit(digitFromEvent(event));
  else if (key === "n" || key === "N" || key === " ")
    setMode(mode === "fill" ? "note" : "fill");
  else if (key === "Backspace" || key === "Delete") clearNotes();
  else handled = false;
  if (handled) event.preventDefault();
});

// ---- 自動暫停與關閉前存檔 ----

function autoPause() {
  // 切換分頁時 visibilitychange 和 blur 會一起觸發：用不會來回切換的 pause，暫停兩次也還是暫停
  if (screen === "play") pauseIfPlaying();
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") autoPause();
});
window.addEventListener("blur", autoPause);
window.addEventListener("pagehide", () => {
  if (inProgress()) saveNow();
});

// 所有分頁共用一份存檔：另一個分頁動到存檔時，這個分頁讓出目前這一局，避免互相覆蓋
window.addEventListener("storage", (event) => {
  if (event.key !== SAVE_KEY || screen !== "play" || !inProgress()) return;
  game = null;
  call("quit_game").catch(() => {});
  showMenu();
  setStatus("另一個分頁正在玩，這個分頁的遊戲已停止。");
});

// ---- 啟動 ----

function bindButtons() {
  $("mode-fill").addEventListener("click", () => setMode("fill"));
  $("mode-note").addEventListener("click", () => setMode("note"));
  $("clear").addEventListener("click", clearNotes);
  $("hint").addEventListener("click", useHint);
  $("pause").addEventListener("click", togglePause);
  $("new").addEventListener("click", exclusive(requestNewGame));
  $("continue").addEventListener("click", exclusive(continueSaved));
  const submitId = exclusive(() => startFromId($("id-input").value));
  $("id-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitId();
  });
  // 遊戲畫面的按鈕不搶鍵盤焦點，避免空白鍵同時觸發按鈕和切換模式
  for (const button of document.querySelectorAll("#play .btn, #pad .btn")) {
    button.addEventListener("mousedown", (event) => event.preventDefault());
  }
}

async function init() {
  buildBoard();
  bindButtons();
  records = loadRecords();
  setMenuEnabled(false);
  await showMenu();
  try {
    info = await call("info");
  } catch (err) {
    setStatus(`遊戲核心載入失敗：${err.message}。請檢查網路後重新整理。`, true);
    return;
  }
  $("hint").textContent = `提示 +${info.hint_penalty}秒`;
  renderDifficulties();
  setMenuEnabled(true);
  setStatus("");
  await showMenu();
}

init();
