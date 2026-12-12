import { useEffect, useState, useSyncExternalStore } from "react";
import type { AskRef, ChipItem, ChipMode, ChipsBlock } from "../types/blocks";
import { toChip } from "../api/adapt";
import { useChatActions } from "./ChatActions";
import { cx } from "../lib/format";

/** mode=chip → ChatIn.chip (서버가 규칙으로 즉시 재정렬) / mode=message → 자연어 메시지로 전송 */
export function ChipButton({ item, mode, small, ask, onPick }: {
  item: ChipItem; mode: ChipMode; small?: boolean; ask?: AskRef; onPick?: (label: string) => void;
}) {
  const { send, busy } = useChatActions();
  const value = item.value ?? item.label;
  const ref = ask && (ask.answers ?? []).includes(item.label) ? { qid: ask.qid, dish: ask.dish, round: ask.round } : undefined;
  return (
    <button type="button" disabled={busy}
      className={cx("chip-btn", small && "px-3 py-1 text-[13px]")}
      onClick={() => {
        onPick?.(item.label);
        send(mode === "chip" ? { chip: value } : { message: value, ...(ref ? { ask_ref: ref } : {}) }, item.label);
      }}>
      {item.label}
    </button>
  );
}

// 2026-12-12 화면 개편 ③: 가장 최근에 나온 조리 질문만 '지금 질문' — 그보다 앞의 질문 버튼은 '지난 질문'으로 접는다
let askSeq = 0;
let latestAsk = 0;
const subs = new Set<() => void>();
const bump = (n: number) => { if (n > latestAsk) { latestAsk = n; subs.forEach((f) => f()); } };
const useLatestAsk = () => useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => latestAsk);

function AskChips({ block, ask }: { block: ChipsBlock; ask: AskRef }) {
  const mode = block.data.mode ?? "message";
  const [seq] = useState(() => ++askSeq);
  useEffect(() => bump(seq), [seq]);
  const latest = useLatestAsk();
  const [chosen, setChosen] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const items = block.data.items.map(toChip);
  const past = seq < latest || chosen != null;
  if (!past) {
    return (
      <div className="mt-3 flex flex-wrap gap-2">
        {items.map((c) => <ChipButton key={c.label} item={c} mode={mode} ask={ask} onPick={(l) => (ask.answers ?? []).includes(l) && setChosen(l)} />)}
      </div>
    );
  }
  // 지난 질문: 당시 답을 그대로 두고, [답 수정]으로 처음의 모든 선택지(+ 잘 모르겠어)를 다시 — 서버가 지금 상담과 맞는지 확인한다
  const answers = [...(ask.answers ?? []), ...((ask.answers ?? []).some((a) => a.includes("모르")) ? [] : ["잘 모르겠어"])];
  return (
    <div className="mt-3 rounded-xl border border-line bg-chip/40 px-3 py-2 text-[13px]">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-ink2">
        <span className="tag bg-surface text-ink3">지난 질문</span>
        <span><b className="font-semibold text-ink">{ask.dish}</b> 질문
          {chosen ? <> · <b className="font-semibold text-ink">'{chosen}'</b>(으)로 답했어요</> : ask.question ? <> · {ask.question}</> : null}
        </span>
        <button type="button" aria-expanded={editing} onClick={() => setEditing((v) => !v)}
          className="ml-auto rounded-full border border-line bg-surface px-2.5 py-0.5 text-xs text-ink2 hover:border-ink3 hover:text-ink">
          {editing ? "닫기" : "답 수정"}
        </button>
      </p>
      {editing && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {answers.map((l) => (
            <ChipButton key={l} item={{ label: l }} mode="message" small
              ask={{ ...ask, answers }} onPick={(x) => { setChosen(x); setEditing(false); }} />
          ))}
          <p className="w-full text-[11px] text-ink3">지금 상담과 다른 요리·다른 회차의 질문이면 반영하지 않고 알려 드려요.</p>
        </div>
      )}
    </div>
  );
}

export function ChipsRow({ block }: { block: ChipsBlock }) {
  const mode = block.data.mode ?? "message";
  if (block.data.ask) return <AskChips block={block} ask={block.data.ask} />;
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {block.data.items.map((it) => {
        const c = toChip(it);
        return <ChipButton key={c.label} item={c} mode={mode} />;
      })}
    </div>
  );
}
