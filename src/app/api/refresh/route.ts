import { NextResponse } from "next/server";
import { ensureBackgroundScheduler, requestSafeRefresh } from "@/lib/snapshot";

export const dynamic = "force-dynamic";

export async function POST() {
  ensureBackgroundScheduler();
  try {
    const result = await requestSafeRefresh(false);
    return NextResponse.json(result);
  } catch (err) {
    const message = err instanceof Error ? err.message : "刷新采集失败";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
