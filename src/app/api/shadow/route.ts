import { NextResponse } from "next/server";
import {
  ensureShadowPortfolio,
  parseBook,
  readShadowPortfolio,
  runShadowEngine,
} from "@/lib/shadow";
import { readSnapshot, requestSafeRefresh } from "@/lib/snapshot";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  try {
    const book = parseBook(new URL(req.url).searchParams.get("book"));
    const state = await ensureShadowPortfolio(book);
    if (!state) {
      return NextResponse.json({ error: "尚未初始化影子盘，请先刷新行情快照" }, { status: 404 });
    }
    return NextResponse.json({ shadow: state });
  } catch (err) {
    const message = err instanceof Error ? err.message : "读取影子盘失败";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const body = (await req.json().catch(() => ({}))) as {
      book?: string;
      action?: "rebalance" | "mtm" | "reset" | "close" | "config" | "sync_live";
      risk_scale?: number;
      initial_capital?: number;
      position_id?: string;
    };
    const book = parseBook(body.book);
    const action = body.action || "rebalance";

    if (action === "sync_live") {
      try {
        const refreshRes = await requestSafeRefresh(false);
        const current = readShadowPortfolio(book);
        const shadow =
          !refreshRes.cached && current?.last_snapshot_ts === refreshRes.snapshot.generated_at
            ? current
            : await runShadowEngine({ book, rebalance: true });
        return NextResponse.json({
          shadow,
          snapshot: refreshRes.snapshot,
          message: refreshRes.cached
            ? "行情处于防刷冷却期（已用最新快照），已完成影子盘盯市与调仓扫描"
            : "已拉取最新全市场实时行情并完成影子盘盯市调仓",
        });
      } catch {
        const shadow = await runShadowEngine({ book, rebalance: true });
        return NextResponse.json({
          shadow,
          snapshot: readSnapshot() ?? undefined,
          message: "上游行情接口响应超时，已基于最新本地快照完成影子盘盯市与调仓扫描",
        });
      }
    }

    if (action === "reset") {
      const shadow = await runShadowEngine({
        book,
        rebalance: true,
        reset: true,
        riskScale: body.risk_scale,
        initialCapital: body.initial_capital,
      });
      return NextResponse.json({ shadow, message: "影子盘已重置并按当前最新套利信号重新建仓" });
    }

    if (action === "close" && body.position_id) {
      const shadow = await runShadowEngine({ book, rebalance: false, closeId: body.position_id });
      return NextResponse.json({ shadow, message: "已执行手动平仓并计入已实现盈亏" });
    }

    if (action === "config") {
      const shadow = await runShadowEngine({ book, rebalance: true, riskScale: body.risk_scale });
      return NextResponse.json({
        shadow,
        message: `风控仓位系数已更新为 ${shadow.config.risk_scale.toFixed(1)}x 并完成扫描`,
      });
    }

    if (action === "mtm") {
      const shadow = await runShadowEngine({ book, rebalance: false });
      return NextResponse.json({ shadow, message: "已完成影子盘持仓盯市估值" });
    }

    const shadow = await runShadowEngine({ book, rebalance: true });
    return NextResponse.json({ shadow, message: "已完成量化信号扫描与影子盘调仓" });
  } catch (err) {
    const message = err instanceof Error ? err.message : "影子盘操作失败";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
