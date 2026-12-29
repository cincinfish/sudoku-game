// Web Worker：載入 Pyodide 和遊戲核心，出題（困難題最慢約 0.3 秒）時不會卡住畫面。
const PYODIDE_VERSION = "0.27.7";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

importScripts(`${PYODIDE_URL}pyodide.js`);

const METHODS = new Set([
  "info",
  "new_game",
  "parse_id",
  "peek_save",
  "load",
  "place",
  "toggle_note",
  "clear_notes",
  "hint",
  "toggle_pause",
  "pause",
  "restart",
  "state",
  "quit_game",
]);

const ready = (async () => {
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  const response = await fetch("py/sudoku.zip", { cache: "no-cache" });
  if (!response.ok)
    throw new Error(`下載遊戲核心失敗（HTTP ${response.status}）`);
  pyodide.unpackArchive(await response.arrayBuffer(), "zip");
  return pyodide.pyimport("sudoku_web");
})();

self.onmessage = async ({ data }) => {
  const { id, method, args = [] } = data;
  try {
    const bridge = await ready;
    if (!METHODS.has(method)) throw new Error(`未知的操作 ${method}`);
    const text = bridge[method](...args);
    self.postMessage({ id, ok: true, result: JSON.parse(text) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: pythonMessage(err) });
  }
};

// Python 例外傳到 JS 時是整段 traceback，只取最後一行的訊息給玩家看
function pythonMessage(err) {
  const text = String(err && err.message ? err.message : err).trim();
  const last = text.split("\n").filter(Boolean).pop() || text;
  const match = last.match(/^\w+(?:\.\w+)*(?:Error|Exception): (.*)$/s);
  return match ? match[1] : last;
}
