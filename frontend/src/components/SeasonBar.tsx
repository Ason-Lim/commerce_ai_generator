import type { SeasonBlock } from "../types/blocks";
import { Markdown } from "../lib/Markdown";
import { cx } from "../lib/format";

/** 제철 질문의 결론 한 줄 + 열두 달 칸 (2026-12-22) — 초록 = 제철로 꼽는 달, 테두리 = 지금 */
export function SeasonBar({ block }: { block: SeasonBlock }) {
  const { md, months, now } = block.data;
  const legend = block.data.legend ?? "제철로 꼽는 달";
  const on = new Set(months);
  return (
    <section aria-label="제철 달력" className="my-3 rounded-2xl border border-accent/25 bg-accentSoft/40 px-4 py-4 sm:px-5">
      <Markdown text={md} className="text-[17px] leading-relaxed" />
      <ol className="mt-3 grid grid-cols-12 gap-1" aria-label={`${legend} ${months.join("·")}월, 지금 ${now}월`}>
        {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
          <li key={m} aria-current={m === now ? "date" : undefined}
            className={cx("rounded-md py-1.5 text-center text-xs tabular-nums", on.has(m) ? "bg-accent font-bold text-surface" : "bg-chip text-ink3",
              m === now && "font-bold ring-2 ring-ink ring-offset-1 ring-offset-surface", m === now && !on.has(m) && "text-ink")}>
            {m}
          </li>
        ))}
      </ol>
      <p className="mt-2 flex items-center gap-3 text-[11px] text-ink3" aria-hidden>
        <span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-sm bg-accent" />{legend}</span>
        <span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-sm border-2 border-ink" />지금</span>
      </p>
    </section>
  );
}
