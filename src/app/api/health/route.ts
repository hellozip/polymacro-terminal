import { NextResponse } from "next/server";
import { ensureBackgroundScheduler, readSnapshot } from "@/lib/snapshot";

export const dynamic = "force-dynamic";

export async function GET() {
  ensureBackgroundScheduler();
  const snap = readSnapshot();
  return NextResponse.json({
    ok: true,
    has_snapshot: Boolean(snap),
    generated_at: snap?.generated_at ?? null,
    uptime_sec: Math.floor(process.uptime()),
  });
}
