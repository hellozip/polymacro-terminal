import { NextResponse } from "next/server";
import { ensureDailyBriefings, runBriefingEngine } from "@/lib/briefings";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const briefings = await ensureDailyBriefings();
    if (!briefings) {
      return NextResponse.json({ error: "尚未生成每日深度简报" }, { status: 404 });
    }
    return NextResponse.json({ briefings });
  } catch (err) {
    const message = err instanceof Error ? err.message : "读取简报失败";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}

export async function POST() {
  try {
    const briefings = await runBriefingEngine();
    return NextResponse.json({
      briefings,
      message: "已基于最新多源快照重新聚类生成今日交叉热点深度简报",
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "生成简报失败";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
