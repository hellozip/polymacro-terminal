import { NextResponse } from "next/server";
import { readSnapshot } from "@/lib/snapshot";

export const dynamic = "force-dynamic";

export async function GET() {
  const snap = readSnapshot();
  if (!snap) {
    return NextResponse.json(
      { error: "尚未生成数据快照，请点击刷新或运行 collector/collect.py" },
      { status: 404 }
    );
  }
  return NextResponse.json(snap);
}
