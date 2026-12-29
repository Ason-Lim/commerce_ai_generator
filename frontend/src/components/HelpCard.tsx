import { useContext, useState } from "react";
import { ExternalLink } from "lucide-react";
import type { HelpCardBlock } from "../types/blocks";
import { cx } from "../lib/format";
import { Markdown } from "../lib/Markdown";
import { ChipButton, LatestAnswer } from "./ChipsRow";

/** 문의 도우미 카드 (2026-12-29) — '어디에서 사셨어요?' 고르기, 산 곳 안내와 이동 단추. 지난 답에서는 고르기 단추를 접는다. */
export function HelpCard({ block }: { block: HelpCardBlock }) {
  const { ask, choices, md, actions } = block.data;
  const latest = useContext(LatestAnswer);
  const [picked, setPicked] = useState<string | null>(null);
  const buttons = (actions ?? []).map((a) => {
    const out = /^https?:/.test(a.href);
    return (
      <a key={a.label} href={a.href} {...(out ? { target: "_blank", rel: "noopener noreferrer" } : {})}
        className={cx(a.primary ? "primary-btn !py-2.5" : "chip-btn", "text-[15px]")}>
        {a.label}{out && <ExternalLink size={15} aria-label="새 창" />}
      </a>
    );
  });
  if (!ask && !md) return <div className="mt-3 flex flex-wrap items-center gap-2">{buttons}</div>;
  return (
    <div className="my-3 rounded-2xl border border-line bg-surface px-4 py-3.5">
      {ask && <p className="font-bold">{ask}</p>}
      {choices && latest && !picked && (
        <div role="group" aria-label={ask} className="mt-2.5 flex flex-wrap gap-2">
          {choices.map((c) => <ChipButton key={c.label} item={c} mode="message" onPick={setPicked} />)}
        </div>
      )}
      {md && <Markdown text={md} className="space-y-2 text-[15.5px] leading-relaxed" />}
      {buttons.length > 0 && <div className="mt-3 flex flex-wrap items-center gap-2">{buttons}</div>}
    </div>
  );
}
