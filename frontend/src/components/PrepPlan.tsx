import { useEffect, useState } from "react";
import type { PrepCardBlock, PrepPickBlock } from "../types/blocks";
import { useChatActions } from "./ChatActions";
import { cx } from "../lib/format";
import { appendChosen, basketKeys, useBasket } from "../state/shelf";
import { syncPlanPicks } from "../state/planSelection";

/** 2026-12-09 요리 준비 목록 5단계 — 준비 카드 (요리 · 기준량 · 재료 줄). 읽기 전용: 바꾸려면 말로. */
export function PrepCard({ block }: { block: PrepCardBlock }) {
  const { dish, basis, items, hint } = block.data;
  const { sessionId } = useChatActions();
  const [basket, setBasket] = useBasket();
  const [msg, setMsg] = useState("");
  // 서버가 알려 준 현재 선택으로 상품 카드의 [선택됨 ✓]을 맞춘다 (이 카드가 처음 보일 때 한 번)
  useEffect(() => { syncPlanPicks(items); }, [items]);
  const inBasket = basketKeys(basket);
  const chosen = items.filter((it) => it.chosen_card && it.chosen_key);
  const toAdd = chosen.filter((it) => !inBasket.has(it.chosen_key!));
  function addAll() {
    let res = { added: [] as string[], already: [] as string[] };
    setBasket((prev) => {
      const r = appendChosen(prev, toAdd.map((it) => ({ ingredient: it.name, card: it.chosen_card! })), sessionId);
      res = r;
      return r.next;
    });
    const parts = [];
    if (res.added.length) parts.push(`${res.added.join("·")} — 장보기 목록에 담았어요`);
    if (res.already.length) parts.push(`${res.already.join("·")} — 이미 담겨 있어요(수량은 그대로)`);
    setMsg(parts.join(" · ") || "선택한 상품이 모두 이미 담겨 있어요");
  }
  return (
    <section className="my-3 rounded-2xl border border-line bg-surface px-4 py-3" aria-label={`${dish} 준비 목록`}>
      <header className="flex flex-wrap items-baseline gap-2">
        <h3 className="text-[15px] font-bold">{dish} 준비 목록</h3>
        {basis && <span className="rounded-full bg-chip px-2 py-0.5 text-[12.5px] text-ink2">{basis}</span>}
      </header>
      <ul className="mt-2 divide-y divide-line">
        {items.map((it) => (
          <li key={it.name} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-1.5 text-[14px]">
            <span className={cx("font-semibold", it.role === "optional" && "text-ink3")}>{it.name}</span>
            <span className={cx("rounded-md px-1.5 py-px text-[11.5px]",
              it.status === "고름" ? "bg-emerald-50 text-emerald-800" : it.status === "빼기" ? "bg-chip text-ink3 line-through" : "bg-chip text-ink2")}>
              {it.status}
            </span>
            {it.need && <span className="text-[12.5px] text-ink2">필요 {it.need}</span>}
            {it.must.map((m) => <span key={m} className="rounded-md border border-accent/40 px-1.5 py-px text-[11.5px] text-accent">조건 · {m}</span>)}
            {it.prefer.map((p) => <span key={p} className="rounded-md border border-line px-1.5 py-px text-[11.5px] text-ink3">권장 · {p}</span>)}
            {it.chosen && (
              <span className="flex w-full min-w-0 items-center gap-1.5 text-[12.5px]">
                <span className="shrink-0 rounded-md bg-emerald-50 px-1.5 py-px text-[11.5px] text-emerald-800">선택됨 ✓</span>
                {it.chosen_key && inBasket.has(it.chosen_key)
                  ? <span className="shrink-0 rounded-md bg-sky-50 px-1.5 py-px text-[11.5px] text-sky-800">바구니에 담김</span>
                  : <span className="shrink-0 rounded-md border border-line px-1.5 py-px text-[11.5px] text-ink3">바구니 전</span>}
                <span className="truncate text-emerald-800">{it.chosen}</span>
              </span>
            )}
          </li>
        ))}
      </ul>
      {chosen.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-line pt-2">
          {toAdd.length > 0 ? (
            <button type="button" onClick={addAll} className="chip-btn px-3.5 py-1.5 text-[13px] font-semibold">
              선택한 상품 {toAdd.length}개 담기
            </button>
          ) : (
            <span className="text-[12.5px] text-ink3">선택한 상품이 모두 장보기 목록에 담겨 있어요</span>
          )}
          <span className="text-[11.5px] text-ink3">기존 장보기 목록에 더해요 — 덮어쓰지 않고, 이미 담긴 상품은 수량을 늘리지 않아요. 주문·결제는 판매처에서</span>
          {msg && <p role="status" className="w-full text-[12.5px] text-emerald-800">{msg}</p>}
        </div>
      )}
      {hint && <p className="mt-1.5 text-[11.5px] text-ink3">{hint}</p>}
    </section>
  );
}

const CHECK_TONE: Record<string, string> = {
  "조건 충족": "bg-emerald-50 text-emerald-800", "확인 필요": "bg-amber-50 text-amber-800", "조건과 다름": "bg-rose-50 text-rose-700",
};

/** 5단계 — 보여 준 상품의 조건 판정(상품명 기준)과 [이 상품으로]. 주문·바구니가 아니라 준비 목록 표시. */
export function PrepPick({ block }: { block: PrepPickBlock }) {
  const { send, busy } = useChatActions();
  const { ingredient, rows, note } = block.data;
  return (
    <section className="my-3 rounded-2xl border border-line bg-surface/60 px-4 py-3" aria-label={`${ingredient} 고르기`}>
      <h3 className="text-[13.5px] font-semibold text-ink2">{ingredient} — 준비 목록에 표시할 상품 고르기</h3>
      <ul className="mt-1.5 space-y-1.5">
        {rows.map((r) => (
          <li key={r.no} className="flex flex-wrap items-center gap-2 text-[13.5px]">
            <span className="min-w-0 flex-1 truncate">{r.no}번 {r.title}</span>
            {r.check && <span title={r.reason ?? undefined} className={cx("rounded-md px-1.5 py-px text-[11.5px]", CHECK_TONE[r.check] ?? "bg-chip text-ink2")}>{r.check}</span>}
            <button type="button" disabled={busy} className="chip-btn px-3 py-1 text-[12.5px]"
              onClick={() => send({ message: r.send }, `${r.no}번으로 할게`)}>이 상품으로</button>
          </li>
        ))}
      </ul>
      {note && <p className="mt-1.5 text-[11.5px] text-ink3">{note} · 조건 판정은 상품명 기준이에요</p>}
    </section>
  );
}
