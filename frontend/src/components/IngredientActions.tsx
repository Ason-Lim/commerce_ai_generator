import type { IngredientActionsBlock, IngredientRow } from "../types/blocks";
import { useChatActions } from "./ChatActions";
import { cx } from "../lib/format";

/**
 * 2026-12-10 사용자 '가독성이 낮아요' · GPT 검토 — 요리에 곁들일 재료를 문장 목록 대신
 * 짧은 제목 + 재료별 행동([상품 보기]·[있어요]·[빼기]) + 접힌 현황 + 접힌 이색 대안으로.
 * 버튼은 그 말을 대화로 보낼 뿐 — 서버가 손님이 말한 것만 '있음·뺌'으로 기록한다.
 */
const STATE_STYLE: Record<string, string> = {
  open: "bg-chip text-ink2", have: "bg-emerald-50 text-emerald-800", exclude: "bg-chip text-ink3 line-through",
  none: "bg-amber-50 text-amber-800", enough: "bg-emerald-50 text-emerald-800", short: "bg-amber-50 text-amber-800",
};

/** 재료 한 줄 — 기본 행동은 1~2개, 나머지(빼기)는 '⋯' 안에 (2026-12-10 GPT 검토: 버튼이 많다) */
function Row({ r }: { r: IngredientRow }) {
  const { send, busy } = useChatActions();
  const main = r.actions.filter((a) => !a.more);
  const more = r.actions.filter((a) => a.more);
  const btn = (a: IngredientRow["actions"][number]) => (
    <button key={a.label} type="button" disabled={busy} onClick={() => send({ message: a.send }, a.send)}
      className={cx("rounded-full border px-3 py-1 text-[13px] transition disabled:opacity-40",
        a.primary ? "border-ink3 font-semibold text-ink hover:bg-chip" : "border-line text-ink2 hover:border-ink3 hover:text-ink")}>
      {a.label}
    </button>
  );
  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-1.5 py-2">
      <span className={cx("min-w-[4.5rem] text-[15px] font-semibold", (r.state === "have" || r.state === "exclude") && "text-ink3")}>{r.name}</span>
      <span className={cx("tag", STATE_STYLE[r.state] ?? STATE_STYLE.open)}>{r.label}</span>
      {/* 2026-12-13 기준 배합이 있을 때만 필요량 (없으면 지어내지 않음) */}
      {r.need && r.state !== "exclude" && <span className="text-[12.5px] text-ink2">필요 {r.need}</span>}
      <span className="ml-auto flex flex-wrap items-center gap-1.5">
        {main.map(btn)}
        {more.length > 0 && (
          <details className="relative">
            <summary className="cursor-pointer list-none rounded-full border border-line px-2.5 py-1 text-[13px] text-ink3 hover:text-ink" aria-label={`${r.name} 다른 행동`}>⋯</summary>
            <div className="absolute right-0 z-10 mt-1 flex gap-1.5 rounded-xl border border-line bg-white p-1.5 shadow-sm">{more.map(btn)}</div>
          </details>
        )}
      </span>
    </li>
  );
}

export function IngredientActions({ block }: { block: IngredientActionsBlock }) {
  const d = block.data;
  const { send, busy } = useChatActions();
  return (
    <section className="my-3 rounded-2xl border border-line bg-white px-4 py-3" aria-label={d.title}>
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
