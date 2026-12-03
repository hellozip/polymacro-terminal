import TerminalApp from "@/components/TerminalApp";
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
  return <TerminalApp initialSnapshot={snapshot} />;
}
