import type { CookStatusBlock } from "../types/blocks";

/** 2026-12-16 조리 상담 상태 — 본문과 구분되는 한 줄(요리 · 몇 번째 장 · 말씀하신 상태)과 접어 둔 이전 기록.
 *  고친 이력은 적지 않고 최신 상태만 보여 준다 (서버 cook_flow.status). */
export function CookStatus({ block }: { block: CookStatusBlock }) {
  const { dish, piece, tags, history } = block.data;
  return (
    <div className="mt-4 rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[14px] leading-relaxed" aria-label="지금 상담 상태">
      <p className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <span className="font-semibold text-ink">{dish} · {piece}</span>
        {tags.length > 0 && <span className="text-ink2">{tags.join(" · ")}</span>}
      </p>
      {history.length > 0 && (
        <details className="mt-1">
          <summary className="cursor-pointer select-none py-1 text-[13px] text-ink2 hover:text-ink">이전 조리 기록</summary>
          <dl className="mt-1 space-y-1.5 border-t border-line pt-2">
            {history.map((h) => (
              <div key={h.label} className="flex gap-3">
                <dt className="w-[5.5rem] shrink-0 text-ink2">{h.label}</dt>
                <dd className="min-w-0 text-ink">{h.tags.join(" · ")}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </div>
  );
}
