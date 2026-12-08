import { NextResponse } from "next/server";
import { ensureDailyBriefings, readDailyBriefings } from "@/lib/briefings";
import { ensureBackgroundScheduler, requestSafeRefresh } from "@/lib/snapshot";
import { ensureShadowPortfolio, readShadowPortfolio } from "@/lib/shadow";

export const dynamic = "force-dynamic";

export async function POST() {
  ensureBackgroundScheduler();
  try {
    const result = await requestSafeRefresh(false);
    const shadow = readShadowPortfolio("macro") ?? (await ensureShadowPortfolio("macro"));
    const shadowRf = readShadowPortfolio("ratesfx") ?? (await ensureShadowPortfolio("ratesfx"));
    const briefings = readDailyBriefings() ?? (await ensureDailyBriefings());
    return NextResponse.json({
      ...result,
      shadow,
      shadow_ratesfx: shadowRf,
      briefings,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "刷新采集失败";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
