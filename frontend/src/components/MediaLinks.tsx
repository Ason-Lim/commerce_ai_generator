import { CirclePlay, ExternalLink, FileText } from "lucide-react";
import type { MediaItem, MediaLinksBlock } from "../types/blocks";

const web = (url?: string | null) => (url?.startsWith("https://") || url?.startsWith("http://") ? url : undefined);
const about = (m: MediaItem) => [m.source, m.date?.replace(/-/g, ".")].filter(Boolean).join(" · ");

/** 2026-12-29: 이야기하던 주제의 유튜브 영상(작은 그림과 함께)과 블로그 글. 찾은 것이 없어도 더 찾아볼 검색 화면을 둔다 */
export function MediaLinks({ block }: { block: MediaLinksBlock }) {
  const { note } = block.data;
  const videos = block.data.videos.filter(v => web(v.url));
  const posts = block.data.posts.filter(p => web(p.url));
  const more = block.data.more.filter(m => web(m.url));
  return (
    <div className="my-3 space-y-4">
      {videos.length > 0 && (
        <section aria-label="유튜브 영상">
          <h3 className="mb-2 flex items-center gap-1.5 text-[13.5px] font-semibold text-ink2"><CirclePlay size={15} aria-hidden />유튜브 영상</h3>
          <ul className="grid gap-2 sm:grid-cols-3">
            {videos.map(v => (
              <li key={v.url}>
                <a href={web(v.url)} target="_blank" rel="noopener noreferrer nofollow"
                  className="flex h-full gap-3 overflow-hidden rounded-2xl border border-line bg-surface hover:border-ink3 sm:block">
                  {web(v.thumb)
                    ? <img src={web(v.thumb)} alt="" loading="lazy" className="aspect-video w-32 shrink-0 bg-chip object-cover sm:w-full" />
                    : <span className="grid aspect-video w-32 shrink-0 place-items-center bg-chip text-ink3 sm:w-full"><CirclePlay size={24} aria-hidden /></span>}
                  <span className="block min-w-0 py-2 pr-3 sm:px-3">
                    <span className="line-clamp-2 text-[13.5px] font-medium leading-snug text-ink">{v.title}</span>
                    <span className="mt-1 block truncate text-[12px] text-ink3">{about(v)}</span>
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
      {posts.length > 0 && (
        <section aria-label="블로그 글">
          <h3 className="mb-2 flex items-center gap-1.5 text-[13.5px] font-semibold text-ink2"><FileText size={15} aria-hidden />블로그 글</h3>
          <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface">
            {posts.map(p => (
              <li key={p.url}>
                <a href={web(p.url)} target="_blank" rel="noopener noreferrer nofollow" className="block px-4 py-2.5 hover:bg-chip">
                  <span className="line-clamp-2 text-[13.5px] font-medium leading-snug text-ink">{p.title}</span>
                  <span className="mt-0.5 block truncate text-[12px] text-ink3">{about(p)}</span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
      {more.length > 0 && (
        <ul className="flex flex-col gap-1.5">
          {more.map(m => (
            <li key={m.url}>
              <a href={web(m.url)} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-[13px] text-ink2 underline underline-offset-2 hover:text-ink">
                {m.query}<ExternalLink size={12} className="shrink-0" aria-hidden />
              </a>
            </li>
          ))}
        </ul>
      )}
      {note && <p className="text-[11.5px] text-ink3">{note}</p>}
    </div>
  );
}
