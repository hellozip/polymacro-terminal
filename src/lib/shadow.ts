import fs from "fs";
import path from "path";
import { execFile } from "child_process";
import { promisify } from "util";
import type { ShadowPortfolioState } from "./types";

const execFileAsync = promisify(execFile);

export type ShadowBook = "macro" | "ratesfx";

export function parseBook(v: unknown): ShadowBook {
  return v === "ratesfx" ? "ratesfx" : "macro";
}

const BOOKS: Record<ShadowBook, { file: string; script: string }> = {
  macro: { file: "shadow_portfolio.json", script: "shadow_engine.py" },
  ratesfx: { file: "shadow_ratesfx.json", script: "ratesfx_engine.py" },
};

export const SHADOW_STATE_FILE = path.join(process.cwd(), "data", BOOKS.macro.file);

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

export function readShadowPortfolio(book: ShadowBook = "macro"): ShadowPortfolioState | null {
  try {
    const file = path.join(process.cwd(), "data", BOOKS[book].file);
    if (!fs.existsSync(file)) return null;
    return JSON.parse(fs.readFileSync(file, "utf-8")) as ShadowPortfolioState;
  } catch {
    return null;
  }
}

export interface ShadowRunOptions {
  book?: ShadowBook;
  rebalance?: boolean;
  reset?: boolean;
  riskScale?: number;
  initialCapital?: number;
  closeId?: string;
}

export async function runShadowEngine(opts: ShadowRunOptions = {}): Promise<ShadowPortfolioState> {
  const book = opts.book ?? "macro";
  const py = resolvePythonBin();
  const args = ["-B", path.join(process.cwd(), "collector", BOOKS[book].script)];

  args.push(opts.rebalance === false ? "--mtm-only" : "--rebalance");
  if (opts.reset) args.push("--reset");
  if (typeof opts.riskScale === "number" && Number.isFinite(opts.riskScale)) {
    args.push("--risk-scale", String(Math.min(Math.max(opts.riskScale, 0.25), 2.0)));
  }
  if (typeof opts.initialCapital === "number" && Number.isFinite(opts.initialCapital)) {
    args.push("--initial-capital", String(Math.min(Math.max(opts.initialCapital, 10_000), 100_000_000)));
  }
  if (opts.closeId && typeof opts.closeId === "string") {
    args.push("--close", opts.closeId);
  }

  await execFileAsync(py, args, {
    cwd: process.cwd(),
    timeout: 25_000,
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });

  const state = readShadowPortfolio(book);
  if (!state) {
    throw new Error("影子盘引擎运行完成，但未能读取状态文件");
  }
  return state;
}

export async function ensureShadowPortfolio(book: ShadowBook = "macro"): Promise<ShadowPortfolioState | null> {
  const existing = readShadowPortfolio(book);
  if (existing) return existing;
  try {
    return await runShadowEngine({ book, rebalance: true });
  } catch {
    return null;
  }
}
