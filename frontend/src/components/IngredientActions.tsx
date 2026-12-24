import { useState } from "react";
import { Loader2 } from "lucide-react";
import type { IngredientAct, IngredientActionsBlock, IngredientRow } from "../types/blocks";
import { useChatActions } from "./ChatActions";
import { cx } from "../lib/format";

/**
 * 2026-12-10 사용자 '가독성이 낮아요' · GPT 검토 — 요리에 곁들일 재료를 문장 목록 대신
 * 짧은 제목 + 재료별 행동([상품 보기]·[있어요]·[빼기]) + 접힌 현황 + 접힌 이색 대안으로.
 * 버튼은 그 말을 서버로 보낼 뿐 — 서버가 손님이 말한 것만 '있음·없음·뺌'으로 기록한다.
 */
const STATE_STYLE: Record<string, string> = {
  open: "bg-chip text-ink2", have: "bg-emerald-50 text-emerald-800", exclude: "bg-chip text-ink3 line-through",
  none: "bg-amber-50 text-amber-800", enough: "bg-emerald-50 text-emerald-800", short: "bg-amber-50 text-amber-800",
};

const BTN = "whitespace-nowrap rounded-full border px-3 py-1 text-[13px] transition disabled:opacity-40";

/** 재료 한 줄 — 있어요/없어요 → (있으면) 충분해요/양 입력 → (모자라거나 없으면) 상품 보기. 기본 버튼은 2개까지, 나머지는 '⋯'.
 *  2026-12-16 사용자 승인: 기록 버튼은 말풍선 없이 그 줄을 바로 고치고, 양은 어림('종이컵 반'·'한 줌')으로도 받는다. */
function Row({ r }: { r: IngredientRow }) {
  const { send, record, busy } = useChatActions();
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [qty, setQty] = useState("");
  const off = busy || saving;
  const run = async (a: IngredientAct, value?: string) => {
    setOpen(false);
    if (!a.record) { send({ message: a.send }, a.send); return; }
    setSaving(true);
    if (a.before) await record({ message: a.before });
    const ok = await record({ message: value ? a.send.replace("{양}", value) : a.send });
    setSaving(false);
    if (ok) { setAsking(false); setQty(""); }
  };
  const main = r.actions.filter((a) => !a.more);
  const more = r.actions.filter((a) => a.more);
  const ask = r.actions.find((a) => a.input);
  const btn = (a: IngredientAct) => (
    <button key={a.label} type="button" disabled={off} aria-label={`${r.name} ${a.label}`} aria-expanded={a.input ? asking : undefined}
      onClick={() => { if (a.input) { setAsking((v) => !v); setOpen(false); } else { setAsking(false); void run(a); } }}
      className={cx(BTN, a.primary ? "border-ink3 font-semibold text-ink hover:bg-chip" : "border-line text-ink2 hover:border-ink3 hover:text-ink")}>
      {a.label}
    </button>
  );
  const typed = qty.trim();
  // 숫자만 적으면 필요량과 같은 단위로 읽는다 (300 → 300g)
  const value = /^\d+(\.\d+)?$/.test(typed) && ask?.input?.unit ? `${typed}${ask.input.unit}` : typed;
  return (
    <li className="py-2">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
        <span className={cx("min-w-[4.5rem] text-[15px] font-semibold", (r.state === "enough" || r.state === "exclude") && "text-ink3")}>{r.name}</span>
        {r.need && r.state !== "exclude" && <span className="text-[12.5px] text-ink2">필요 {r.need}</span>}
        <span className={cx("tag", STATE_STYLE[r.state === "have" && r.label?.includes("부족") ? "short" : r.state] ?? STATE_STYLE.open)}>{r.label}</span>
        {saving && <Loader2 size={13} className="animate-spin text-ink3 motion-reduce:animate-none" role="status" aria-label="기록 중" />}
        <span className="ml-auto flex flex-wrap items-center gap-1.5">
          {main.map(btn)}
          {open && more.map(btn)}
          {more.length > 0 && (
            <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-label={`${r.name} 다른 행동 ${open ? "닫기" : "보기"}`}
              className={cx("rounded-full border px-2.5 py-1 text-[13px] hover:text-ink", open ? "border-ink3 bg-chip text-ink" : "border-line text-ink3")}>⋯</button>
          )}
        </span>
      </div>
      {asking && ask?.input && (
        <form className="mt-2 rounded-xl bg-chip/60 px-3 py-2.5" onSubmit={(e) => { e.preventDefault(); if (value) void run(ask, value); }}>
          <p className="text-[13px] text-ink2">집에 얼마나 있나요? 어림잡아 골라도 돼요.</p>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            {ask.input.options.map((o) => (
              <button key={o} type="button" disabled={off} onClick={() => void run(ask, o)} className={cx(BTN, "border-line bg-surface text-ink2 hover:border-ink3 hover:text-ink")}>{o}</button>
            ))}
            <span className="inline-flex items-center gap-1.5">
              <input value={qty} onChange={(e) => setQty(e.target.value)} maxLength={20} placeholder={`직접 입력 (예: ${ask.input.example})`}
                aria-label={`${r.name} 집에 있는 양`} className="w-44 rounded-full border border-line bg-surface px-3 py-1 text-[13px] outline-none focus:border-ink3" />
              <button type="submit" disabled={off || !value} className="rounded-full bg-accent px-3 py-1 text-[13px] font-semibold text-onAccent disabled:opacity-30">적용</button>
            </span>
          </div>
        </form>
      )}
    </li>
  );
}

export function IngredientActions({ block }: { block: IngredientActionsBlock }) {
  const d = block.data;
  const { send, record, busy } = useChatActions();
  return (
    <section className="my-3 rounded-2xl border border-line bg-surface px-4 py-3" aria-label={d.title}>
      {d.changed && <p className="mb-2 text-[14px] font-semibold text-ink">{d.changed}</p>}
      <h3 className="text-[15px] font-bold">{d.title}</h3>
      {d.lead && <p className="mt-0.5 text-[13px] text-ink2">{d.lead}</p>}
      {d.basis && <p className="mt-0.5 text-[12px] text-ink3">{d.basis}</p>}
      {d.rows.length > 0 ? (
        <>
          <ul className="mt-2 divide-y divide-line">
            {d.rows.filter((r) => !r.optional).map((r) => <Row key={r.name} r={r} />)}
          </ul>
          {d.rows.some((r) => r.optional) && (
            <details className="mt-1 text-[13px]">
              <summary className="cursor-pointer py-1 text-ink2">선택 재료: {d.rows.filter((r) => r.optional).map((r) => r.name).join(" · ")} ▾</summary>
              <ul className="divide-y divide-line">
                {d.rows.filter((r) => r.optional).map((r) => <Row key={r.name} r={r} />)}
              </ul>
            </details>
          )}
        </>
      ) : (
        <p className="mt-2 text-[13px] text-ink2">확인할 재료가 남아 있지 않아요.</p>
      )}
      {!!d.excluded?.length && (
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line pt-2.5 text-[13px]">
          <span className="text-ink2">뺀 재료</span>
          {d.excluded.map((x) => (
            <span key={x.name} className="inline-flex items-center gap-1.5">
              <span className="text-ink3 line-through">{x.name}</span>
              <button type="button" disabled={busy} onClick={() => void record({ message: x.send })} aria-label={`${x.name} 다시 넣기`}
                className="whitespace-nowrap rounded-full border border-ink3 px-3 py-1 font-semibold text-ink transition hover:bg-chip disabled:opacity-40">다시 넣기</button>
            </span>
          ))}
        </div>
      )}
      {d.status.length > 0 && (
        <details className="mt-2 rounded-xl bg-chip/60 px-3 py-2 text-[13px]">
          <summary className="cursor-pointer text-ink2">{d.summary ? `${d.summary} · ` : ""}전체 현황 보기</summary>
          <ul className="mt-1.5 space-y-0.5 text-ink2">
            {d.status.map((g) => <li key={g.label}><b className="text-ink">{g.label}</b> {g.items.join(" · ")}</li>)}
          </ul>
        </details>
      )}
      {(d.tip || d.alts) && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {d.tip && (
            <button type="button" disabled={busy} onClick={() => send({ message: d.tip! }, d.tip!)} className="chip-btn px-3 py-1 text-[13px]">
              {d.tip}
            </button>
          )}
        </div>
      )}
      {d.alts && (
        <details className="mt-2 text-[13px]">
          <summary className="cursor-pointer text-ink2">{d.alts.title} ▸</summary>
          <p className="mt-1 text-ink2"><b className="text-ink">{d.alts.items.join(" · ")}</b> — {d.alts.note}</p>
        </details>
      )}
      {d.parked && <p className="mt-2 text-[12px] text-ink3">{d.parked}</p>}
    </section>
  );
}
