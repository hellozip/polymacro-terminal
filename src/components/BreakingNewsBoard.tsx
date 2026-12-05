import { ExternalLink } from "lucide-react";
import type { TickerNews } from "@/lib/newsRank";
import { formatBeijingTime } from "./formatters";

export default function BreakingNewsBoard({ events }: { events: TickerNews[] }) {
  return (
    <section aria-labelledby="all-events">
      <div className="mb-4 flex items-baseline gap-3">
        <h2 id="all-events" className="text-xl font-semibold text-slate-100">全部事件</h2>
        <span className="text-sm tabular-nums text-slate-400">{events.length} 条</span>
      </div>
      {events.length === 0 && (
        <p className="terminal-card rounded-xl p-6 text-sm text-slate-300">
          暂无事件。可以点击刷新重新获取快讯。
        </p>
      )}
      <div className="grid grid-cols-1 items-stretch gap-3 lg:grid-cols-2">
        {events.map((item) => {
          const eventKey = item.kind + ":" + item.id;
          const sourceLink = /^https?:\/\//i.test(item.url) ? item.url : null;
          return (
            <article key={eventKey} data-event-id={eventKey} className="terminal-card rounded-xl p-4 sm:p-5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-400">
                <span className="font-medium text-sky-300">{item.source}</span>
                {item.category !== "其他" && <span>{item.category}</span>}
                <time dateTime={item.published_at}>{formatBeijingTime(item.published_at)}</time>
              </div>
              <h3 className="mt-2 text-base font-semibold leading-snug text-slate-50">
                {sourceLink ? (
                  <a href={sourceLink} target="_blank" rel="noreferrer"
                    className="rounded-sm hover:text-sky-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-sky-400">
                    {item.title}<ExternalLink aria-hidden="true" className="ml-1.5 inline h-3.5 w-3.5 text-slate-400" />
                  </a>
                ) : item.title}
              </h3>
              {item.summary && item.summary !== item.title && (
                <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-slate-300">{item.summary}</p>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
