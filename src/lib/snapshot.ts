import fs from "fs";
import path from "path";
import { execFile } from "child_process";
import { promisify } from "util";
import type { TerminalSnapshot } from "./types";

const execFileAsync = promisify(execFile);

export const SNAPSHOT_FILE = path.join(process.cwd(), "data", "snapshot.json");
export const COLLECTOR_SCRIPT = path.join(process.cwd(), "collector", "collect.py");

const COOLDOWN_SECONDS = Math.max(
  30,
  Number(process.env.REFRESH_COOLDOWN_SECONDS || "180")
);
const AUTO_REFRESH_MINUTES = Math.max(
  5,
  Number(process.env.AUTO_REFRESH_MINUTES || "10")
);

interface GlobalRefreshState {
  inFlight: Promise<TerminalSnapshot> | null;
  lastRunMs: number;
  schedulerStarted: boolean;
}

const globalRef = globalThis as unknown as {
  __polymacroRefreshState?: GlobalRefreshState;
};

function getState(): GlobalRefreshState {
  if (!globalRef.__polymacroRefreshState) {
    globalRef.__polymacroRefreshState = {
      inFlight: null,
      lastRunMs: 0,
      schedulerStarted: false,
    };
  }
  return globalRef.__polymacroRefreshState;
}

export function readSnapshot(): TerminalSnapshot | null {
  try {
    if (!fs.existsSync(SNAPSHOT_FILE)) return null;
    const raw = fs.readFileSync(SNAPSHOT_FILE, "utf-8");
    const parsed = JSON.parse(raw) as TerminalSnapshot;
    const st = getState();
    if (!st.lastRunMs && parsed.generated_at) {
      const ts = Date.parse(parsed.generated_at);
      if (!Number.isNaN(ts)) st.lastRunMs = ts;
    }
    return parsed;
  } catch {
    return null;
  }
}

function resolvePythonBin(): string {
  if (process.env.MACRO_ARB_PYTHON) {
    return process.env.MACRO_ARB_PYTHON;
  }
  if (process.platform === "win32") {
    const winCandidates = [
      "D:\\claude\\quant_lab\\.venv312\\Scripts\\python.exe",
      "C:\\Users\\14446\\AppData\\Local\\Programs\\Python\\Python314\\python.exe",
      "python",
    ];
    for (const bin of winCandidates) {
      if (bin === "python" || fs.existsSync(bin)) return bin;
    }
    return "python";
  }
  // Linux / Docker / macOS
  for (const bin of ["/usr/bin/python3", "/usr/local/bin/python3", "python3"]) {
    if (bin === "python3" || fs.existsSync(bin)) return bin;
  }
  return "python3";
}

async function runCollectorInternal(): Promise<TerminalSnapshot> {
  const st = getState();
  if (st.inFlight) {
    return st.inFlight;
  }

  const py = resolvePythonBin();
  const promise = (async () => {
    try {
      await execFileAsync(py, ["-B", COLLECTOR_SCRIPT], {
        cwd: process.cwd(),
        timeout: 90_000,
        env: {
          ...process.env,
          PYTHONIOENCODING: "utf-8",
        },
      });
      const snap = readSnapshot();
      if (!snap) {
        throw new Error("采集完成但未能读取 snapshot.json");
      }
      st.lastRunMs = Date.now();
      return snap;
    } finally {
      st.inFlight = null;
    }
  })();

  st.inFlight = promise;
  return promise;
}

export interface RefreshResult {
  snapshot: TerminalSnapshot;
  cached: boolean;
  cooldown_remaining_sec: number;
  message?: string;
}

/**
 * Public-safe refresh with global concurrency lock + 3-minute cooldown.
 */
export async function requestSafeRefresh(force = false): Promise<RefreshResult> {
  const st = getState();
  const existing = readSnapshot();
  const now = Date.now();
  const elapsedSec = st.lastRunMs ? Math.floor((now - st.lastRunMs) / 1000) : 999999;
  const remaining = Math.max(0, COOLDOWN_SECONDS - elapsedSec);

  if (!force && existing && remaining > 0 && !st.inFlight) {
    return {
      snapshot: existing,
      cached: true,
      cooldown_remaining_sec: remaining,
      message: `数据刚刚更新过，为防刷保护，距下次手动刷新还需 ${remaining} 秒（后台每 ${AUTO_REFRESH_MINUTES} 分钟自动更新）`,
    };
  }

  const fresh = await runCollectorInternal();
  return {
    snapshot: fresh,
    cached: false,
    cooldown_remaining_sec: COOLDOWN_SECONDS,
    message: "已拉取最新全球宏观与预测市场数据",
  };
}

/**
 * Backward-compatible helper used on initial empty load.
 */
export async function triggerCollectorRefresh(): Promise<TerminalSnapshot> {
  return runCollectorInternal();
}

/**
 * Starts a singleton background refresh timer (default every 10 minutes).
 * If the seed snapshot on startup is older than 12 minutes, triggers an async catch-up refresh.
 */
export function ensureBackgroundScheduler(): void {
  const st = getState();
  if (st.schedulerStarted) return;
  st.schedulerStarted = true;

  // Non-blocking startup catch-up if seed snapshot is stale
  const snap = readSnapshot();
  const staleMs = AUTO_REFRESH_MINUTES * 60 * 1000;
  const ageMs = snap?.generated_at ? Date.now() - Date.parse(snap.generated_at) : staleMs + 1;
  if (Number.isNaN(ageMs) || ageMs > staleMs) {
    setTimeout(() => {
      runCollectorInternal().catch((err) => {
        console.error("[polymacro] startup catch-up refresh failed:", err?.message || err);
      });
    }, 2500);
  }

  const interval = setInterval(() => {
    runCollectorInternal().catch((err) => {
      console.error("[polymacro] scheduled refresh failed:", err?.message || err);
    });
  }, staleMs);

  // Do not prevent graceful Node shutdown
  if (typeof interval.unref === "function") {
    interval.unref();
  }
}
