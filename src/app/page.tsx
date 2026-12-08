import TerminalApp from "@/components/TerminalApp";
import { ensureDailyBriefings } from "@/lib/briefings";
import { ensureShadowPortfolio } from "@/lib/shadow";
import {
  ensureBackgroundScheduler,
  readSnapshot,
  triggerCollectorRefresh,
} from "@/lib/snapshot";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  ensureBackgroundScheduler();
  let snapshot = readSnapshot();
  if (!snapshot) {
    snapshot = await triggerCollectorRefresh();
  }
  const initialShadow = await ensureShadowPortfolio("macro");
  const initialShadowRf = await ensureShadowPortfolio("ratesfx");
  const initialBriefings = await ensureDailyBriefings();
  return (
    <TerminalApp
      initialSnapshot={snapshot}
      initialShadow={initialShadow}
      initialShadowRf={initialShadowRf}
      initialBriefings={initialBriefings}
    />
  );
}
