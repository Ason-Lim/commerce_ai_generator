import { createContext, useContext, useState } from "react";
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

/** 2026-12-16: 이 블록이 가장 최근 답의 것인가 — 지난 답의 질문 버튼이 살아 있으면 지금 질문의 답으로 잘못 눌린다 */
export const LatestAnswer = createContext(true);

// 2026-12-12 화면 개편 ③: 가장 최근 조리 질문만 버튼으로, 지난 질문은 접는다 (2026-12-16: 상자 대신 한 줄)
function AskChips({ block, ask }: { block: ChipsBlock; ask: AskRef }) {
  const mode = block.data.mode ?? "message";
  const latest = useContext(LatestAnswer);
  const [chosen, setChosen] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const items = block.data.items.map(toChip);
  if (latest && chosen == null) {
    return (
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={ask.question ?? "질문의 답"}>
        {items.map((c) => <ChipButton key={c.label} item={c} mode={mode} ask={ask} onPick={(l) => (ask.answers ?? []).includes(l) && setChosen(l)} />)}
      </div>
    );
  }
  // 지난 질문: [답 고치기]로 처음의 모든 선택지(+ 잘 모르겠어)를 다시 — 서버가 지금 상담과 맞는지 확인한다
  const answers = [...(ask.answers ?? []), ...((ask.answers ?? []).some((a) => a.includes("모르")) ? [] : ["잘 모르겠어"])];
  return (
    <div className="mt-1.5 text-[13px] text-ink3">
      <button type="button" aria-expanded={editing} onClick={() => setEditing((v) => !v)}
        className="min-h-8 underline decoration-line underline-offset-4 hover:text-ink">
        {editing ? "닫기" : "답 고치기"}
      </button>
      {editing && (
        <div className="mt-2 flex flex-wrap gap-2">
          {answers.map((l) => (
            <ChipButton key={l} item={{ label: l }} mode="message" small
              ask={{ ...ask, answers }} onPick={(x) => { setChosen(x); setEditing(false); }} />
          ))}
        </div>
      )}
    </div>
  );
}

export function ChipsRow({ block }: { block: ChipsBlock }) {
  const mode = block.data.mode ?? "message";
  const latest = useContext(LatestAnswer);
  if (block.data.ask) return <AskChips block={block} ask={block.data.ask} />;
  if (block.data.once && !latest) return null;
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {block.data.items.map((it) => {
        const c = toChip(it);
        return <ChipButton key={c.label} item={c} mode={mode} />;
      })}
    </div>
  );
}
