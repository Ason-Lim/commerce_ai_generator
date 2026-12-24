import { useState } from "react";
import type { ChipsBlock, PickList } from "../types/blocks";
import { toChip } from "../api/adapt";
import { cx } from "../lib/format";
import { Markdown } from "../lib/Markdown";
import { useChatActions } from "./ChatActions";

/** 후보가 이보다 많고 묶음이 둘 이상일 때만 분류 탭 — 몇 개 안 되면 한눈에 보인다 */
const TABS_OVER = 6;
const moreSay = (group: string) => `${group}만 보여줘`;
const labels = (chips?: ChipsBlock) => (chips?.data.items ?? []).map((i) => toChip(i).label);

/** 카드·묶음 제목이 이미 보여 주는 버튼을 뺀 나머지 (좁히기 버튼) */
export function chipsAfterPicks(chips: ChipsBlock, picks: PickList): ChipsBlock {
  const shown = new Set(picks.items.flatMap((p) => (p.group ? [p.say, moreSay(p.group)] : [p.say])));
  return { ...chips, data: { ...chips.data, items: chips.data.items.filter((i) => !shown.has(toChip(i).label)) } };
}

/** 2026-12-23 사용자 의견: 긴 목록과 아래 버튼 4개가 따로였다 — 줄마다 누르면 그 이름으로 찾는 카드로. */
export function PickCards({ picks, chips, body }: { picks: PickList; chips?: ChipsBlock; body: string }) {
  const { send, busy } = useChatActions();
  const [tab, setTab] = useState<string | null>(null);
  const groups = [...new Set(picks.items.map((p) => p.group ?? ""))];
  const tabs = groups.length > 1 && picks.items.length > TABS_OVER;
  const says = labels(chips);
  return (
    <div className="my-2.5">
      <Markdown text={picks.head} className={body} />
      {tabs && (
        <div role="group" aria-label="종류 골라 보기" className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {[null, ...groups].map((g) => (
            <button key={g ?? "all"} type="button" aria-pressed={tab === g} onClick={() => setTab(g)}
              className={cx("min-h-9 shrink-0 rounded-full border px-3.5 text-sm font-semibold transition",
                tab === g ? "border-accent bg-accentSoft text-accent" : "border-line bg-surface text-ink2 hover:border-ink3")}>
              {g ?? "전체"} <span className="font-normal">{g == null ? picks.items.length : picks.items.filter((p) => (p.group ?? "") === g).length}</span>
            </button>
          ))}
        </div>
      )}
      {groups.filter((g) => tab == null || g === tab).map((g) => (
        <section key={g} className="mt-3" aria-label={g || "고를 수 있는 종류"}>
          {g && (
            <div className="mb-1.5 flex min-h-6 items-center justify-between gap-3">
              <h3 className="text-sm font-bold text-ink2">{g}</h3>
              {says.includes(moreSay(g)) && (
                <button type="button" disabled={busy} onClick={() => send({ message: moreSay(g) }, moreSay(g))}
                  className="text-[13px] text-ink2 underline decoration-line underline-offset-4 hover:text-ink disabled:opacity-40">{g} 더 보기</button>
              )}
            </div>
          )}
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {picks.items.filter((p) => (p.group ?? "") === g).map((p) => (
              <li key={p.name} className="flex">
                <button type="button" disabled={busy} aria-label={`${p.name} 상품 찾기 — ${p.what}`} onClick={() => send({ message: p.say }, p.say)}
                  className="flex w-full flex-col items-start rounded-xl border border-line bg-surface px-3.5 py-2.5 text-left transition hover:border-accent disabled:opacity-40">
                  <span className="block text-[15px] font-bold leading-snug text-ink">{p.name}</span>
                  <span className="mt-0.5 block text-[13px] leading-snug text-ink2">{p.what}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {picks.note && <Markdown text={picks.note} className="mt-3 space-y-1 text-[13px] leading-relaxed text-ink2" />}
      {picks.tail && <Markdown text={picks.tail} className={`mt-3 ${body}`} />}
    </div>
  );
}
