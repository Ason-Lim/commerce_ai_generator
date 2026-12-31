import { ArrowRight, Heart, ListOrdered } from "lucide-react";
import { useSaved } from "../state/saved";
import { won } from "../lib/format";
import { cardToCandidate } from "../api/adapt";
import { goHref, logDirectClick } from "../api/client";
import { ME_HASH } from "./SiteNav";
import { Thumb, UnitPrice } from "./ui";

/**
 * 넓은 PC 대화 화면의 오른쪽 옆 칸 (2026-12-31 Stitch 제안에서 고른 것) — 관심 상품 · 물어본 것(대화 목차).
 * 가운데 900px 본문은 그대로 두고 남는 자리에만 놓는다. 자리가 없는 폭(1400px 미만)에서는 보이지 않는다.
 */
export function ChatRail({ questions, onGo }: { questions: { id: string; text: string }[]; onGo: (id: string) => void }) {
  const { view } = useSaved();
  const saved = view.saved;
  return (
    <aside aria-label="대화 옆 칸" className="fixed left-[calc(50%+446px)] top-24 hidden max-h-[calc(100dvh-7rem)] w-[232px] flex-col gap-4 overflow-y-auto [scrollbar-width:thin] min-[1400px]:flex print:!hidden">
      <section aria-label="관심 상품" className="rounded-2xl border border-line bg-surface p-4">
        <h2 className="flex items-center gap-1.5 text-sm font-bold"><Heart size={15} className="text-accent" aria-hidden />관심 상품
          {saved.length > 0 && <span className="ml-auto text-xs font-semibold text-accent">{saved.length}개</span>}</h2>
        {saved.length ? (
          <>
            <ul className="mt-2 divide-y divide-line">
              {saved.slice(0, 3).map((card) => {
                const c = cardToCandidate(card);
                const href = goHref(c, null);   // 다른 대화에서 담은 것일 수 있어 고정 이동 주소만 쓴다 (보관함과 같음)
                const body = <>
                  <Thumb c={c} size="sm" />
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-2 text-[13px] font-semibold leading-snug">{c.title.replace(/\[[^\]]*\]\s*/g, "").trim() || c.title}</span>
                    <span className="mt-1 flex flex-wrap items-center gap-1 text-[13px] font-bold tabular-nums">{won(c.total ?? c.price)}<UnitPrice c={c} /></span>
                    <span className="mt-0.5 block text-[11px] text-ink3">{[c.affiliate ? "제휴" : null, c.seenAt ? `${c.seenAt} 확인 가격` : null].filter(Boolean).join(" · ")}</span>
                  </span>
                </>;
                return (
                  <li key={c.key} className="py-2.5">
                    {href ? <a href={href} target="_blank" rel={c.affiliate ? "sponsored noopener" : "noopener"} title="판매처에서 보기 (새 창)"
                      onClick={() => logDirectClick({ direct: c.direct, url: c.url, rank: c.rank }, null)}
                      className="flex items-start gap-2.5 hover:underline">{body}</a> : <div className="flex items-start gap-2.5">{body}</div>}
                  </li>
                );
              })}
            </ul>
            <a href={"/" + ME_HASH} className="mt-1 flex items-center justify-between rounded-full border border-line px-3 py-1.5 text-xs font-semibold text-ink2 transition hover:border-ink3 hover:text-ink">
              보관함에서 모두 보기<ArrowRight size={13} aria-hidden /></a>
          </>
        ) : <p className="mt-1.5 text-[13px] leading-relaxed text-ink2">상품 카드의 관심을 누르면 여기에 모여요.</p>}
      </section>
      {questions.length > 1 && (
        <nav aria-label="물어본 것" className="rounded-2xl border border-line bg-surface p-4">
          <h2 className="flex items-center gap-1.5 text-sm font-bold"><ListOrdered size={15} className="text-accent" aria-hidden />물어본 것</h2>
          <ol className="mt-1.5">
            {questions.map((q, i) => (
              <li key={q.id}>
                <button type="button" onClick={() => onGo(q.id)} title={q.text}
                  className="group flex w-full items-baseline gap-2 rounded-lg py-1.5 text-left text-[13px] leading-snug text-ink2 transition hover:text-accent">
                  <span className="shrink-0 text-xs font-semibold tabular-nums text-ink3 group-hover:text-accent">{i + 1}</span>
                  <span className="line-clamp-2 min-w-0">{q.text}</span>
                </button>
              </li>
            ))}
          </ol>
        </nav>
      )}
    </aside>
  );
}
