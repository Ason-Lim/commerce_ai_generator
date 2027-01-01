import { ExternalLink, Search } from "lucide-react";
import type { SearchLinksBlock } from "../types/blocks";

/** 네이버쇼핑에서 직접 찾아보기 — 추천 카드보다 조용한 보조 영역 (제휴 아님 · 수수료 없음, 2026-11-04) */
export function SearchLinks({ block }: { block: SearchLinksBlock }) {
  const { title, badge, links, note } = block.data;
  if (!links?.length) return null;
  return (
    <section aria-label={title} className="my-4 rounded-2xl border border-line bg-surface/70 px-4 py-3">
      <header className="mb-2 flex flex-wrap items-center gap-2">
        <Search size={15} className="text-ink3" aria-hidden />
        <h3 className="text-[13.5px] font-semibold text-ink2">{title}</h3>
        {badge && <span className="rounded-md bg-chip px-1.5 py-px text-[11px] text-ink3">{badge}</span>}
      </header>
      <ul className={links.length > 1 ? "grid gap-2 sm:grid-cols-2" : undefined}>
        {links.map((l) => (
          <li key={l.query}>
            {/* 2026-12-31: 작은 글자 링크 대신 칸 전체를 누른다 */}
            <a href={l.url} target="_blank" rel="noopener noreferrer nofollow"
              className="group block h-full rounded-xl border border-line bg-surface px-3 py-2.5 transition hover:border-ink3">
              <span className="flex items-center justify-between gap-2 text-[14px] font-semibold text-ink">{l.query}
                <ExternalLink size={13} className="shrink-0 text-ink3 group-hover:text-ink2" aria-hidden /></span>
              <span className="mt-0.5 block text-[12.5px] leading-snug text-ink2">{l.check}</span>
            </a>
          </li>
        ))}
      </ul>
      {note && <p className="mt-1.5 text-[11.5px] text-ink3">{note}</p>}
    </section>
  );
}
