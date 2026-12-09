import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useViewed } from "../state/shelf";

/**
 * 최근 본 상품 (2026-11-23 사용자 채택) — 이 브라우저에만 최대 30개·7일. 서버에 저장하지 않는다.
 * 홈(가로 줄, 있을 때만) · 내 보관함(칸). 가격은 보여 주지 않는다 — 판매처에서 확인.
 * 2026-12-09 사용자 요청: 홈 줄은 개수가 늘어도 좌우로 넘겨 볼 수 있게(밀기·화살표 버튼·칸 맞춤).
 */
/** 2026-12-09: 서버가 그 상품을 잊었을 때(대화 최근 검색 5번·'이번 주 주목' 10분이 지남) 홈으로 돌아오지 않게
 *  쿠팡 상품 번호(?p=)·상품명(?t=)을 붙인다 — 번호가 있으면 상세 파트너스 링크, 없으면 이름으로 검색.
 *  서버는 이동에만 쓰고 저장하지 않는다. */
const recentHref = (href: string, title: string, pid?: string | null) =>
  `${href}${href.includes("?") ? "&" : "?"}${pid ? `p=${pid}&` : ""}t=${encodeURIComponent(title.slice(0, 60))}`;

export function RecentViewed({ variant }: { variant: "home" | "shelf" }) {
  const [items, remove] = useViewed();
  const rail = useRef<HTMLUListElement>(null);
  const [edge, setEdge] = useState({ left: false, right: false });

  // 지금 줄이 어디까지 밀려 있는지 — 넘길 곳이 있을 때만 화살표를 보인다
  const measure = () => {
    const el = rail.current;
    if (!el) return;
    setEdge({ left: el.scrollLeft > 4, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 4 });
  };
  useEffect(() => {
    measure();
    const el = rail.current;
    if (!el) return;
    el.addEventListener("scroll", measure, { passive: true });
    window.addEventListener("resize", measure);
    return () => { el.removeEventListener("scroll", measure); window.removeEventListener("resize", measure); };
  }, [items.length]);
  const slide = (dir: 1 | -1) => {
    const el = rail.current;
    if (el) el.scrollBy({ left: dir * Math.max(el.clientWidth * 0.8, 120), behavior: "smooth" });
  };

  if (!items.length) return variant === "shelf" ? <p className="text-sm text-ink3">최근에 연 상품이 없어요.</p> : null;
  const home = variant === "home";
  const list = (
    <ul ref={home ? rail : undefined} aria-label={home ? "최근 본 상품 목록" : undefined}
      className={home ? "-mx-1 flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-smooth px-1 pb-2" : "grid grid-cols-3 gap-3 sm:grid-cols-5"}>
      {items.map((v) => (
        <li key={v.key} className={home ? "relative w-28 shrink-0 snap-start" : "relative"}>
          <a href={recentHref(v.href, v.title, v.pid)} target="_blank" rel="sponsored nofollow noopener" className="block" aria-label={`${v.title} — 판매처에서 보기 (새 창)`}>
            <span className="block aspect-square overflow-hidden rounded-2xl border border-stone-200 bg-chip">
              {v.image && <img src={v.image} alt="" loading="lazy" className="h-full w-full object-cover" />}
            </span>
            <span className="mt-1 line-clamp-2 text-xs leading-snug text-ink2 break-keep">{v.title}</span>
          </a>
          <button type="button" onClick={() => remove(v.key)} aria-label={`${v.title} 최근 본 상품에서 빼기`}
            className="absolute right-1 top-1 rounded-full bg-white/90 p-0.5 text-stone-500 hover:text-ink"><X size={13} aria-hidden /></button>
        </li>
      ))}
    </ul>
  );
  if (!home) return <>{list}<p className="mt-2 text-xs text-stone-500">이 기기에만 7일 동안 남아요. 가격은 판매처에서 확인해 주세요.</p></>;
  const arrow = "absolute top-[3.5rem] z-10 -translate-y-1/2 rounded-full border border-stone-200 bg-white/95 p-1.5 text-ink shadow-sm hover:bg-white";
  return (
    <section aria-label="최근 본 상품" className="mt-12">
      <div className="flex items-baseline justify-between">
        <h2 className="text-lg font-semibold">최근 본 상품 <span className="text-sm font-normal text-stone-500">{items.length}개</span></h2>
        <button type="button" onClick={() => remove()} className="text-xs text-stone-500 hover:text-ink">모두 지우기</button>
      </div>
      <div className="relative mt-3">
        {list}
        {edge.left && (
          <button type="button" onClick={() => slide(-1)} aria-label="최근 본 상품 앞으로 넘기기" className={`${arrow} left-0`}>
            <ChevronLeft size={18} aria-hidden />
          </button>
        )}
        {edge.right && (
          <button type="button" onClick={() => slide(1)} aria-label="최근 본 상품 뒤로 넘기기" className={`${arrow} right-0`}>
            <ChevronRight size={18} aria-hidden />
          </button>
        )}
      </div>
    </section>
  );
}
