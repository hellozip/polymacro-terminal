import fs from "fs";
import path from "path";
import { execFile } from "child_process";
import { promisify } from "util";
import type { DailyBriefingsBundle } from "./types";

const execFileAsync = promisify(execFile);

export const BRIEFINGS_FILE = path.join(process.cwd(), "data", "daily_briefings.json");
export const BRIEFING_SCRIPT = path.join(process.cwd(), "collector", "briefing_engine.py");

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
  for (const bin of ["/usr/bin/python3", "/usr/local/bin/python3", "python3"]) {
    if (bin === "python3" || fs.existsSync(bin)) return bin;
  }
  return "python3";
}

export function readDailyBriefings(): DailyBriefingsBundle | null {
  try {
    if (!fs.existsSync(BRIEFINGS_FILE)) return null;
    return JSON.parse(fs.readFileSync(BRIEFINGS_FILE, "utf-8")) as DailyBriefingsBundle;
  } catch {
    return null;
  }
}

export async function runBriefingEngine(): Promise<DailyBriefingsBundle> {
  const py = resolvePythonBin();
  await execFileAsync(py, ["-B", BRIEFING_SCRIPT], {
    cwd: process.cwd(),
    timeout: 20_000,
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  const data = readDailyBriefings();
  if (!data) {
    throw new Error("简报引擎运行完成但未能读取 daily_briefings.json");
  }
  return data;
}

export async function ensureDailyBriefings(): Promise<DailyBriefingsBundle | null> {
  const existing = readDailyBriefings();
  if (existing) return existing;
  try {
    return await runBriefingEngine();
  } catch {
    return null;
  }
}
