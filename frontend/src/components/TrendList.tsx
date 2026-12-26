/**
 * 지금 검색이 늘어난 식품 (2026-11-06) — 대화에서 '요즘 뜨는 식품'을 물었을 때.
 * 2026-12-16 사용자 결정: 배수·그래프·계기만 보여 준다 (계산 방법이 드러나는 꼬리표는 뺌).  이름을 누르면 그 식품을 대화로 물어본다.
 * 2026-12-24 사용자 요청: 읽기 쉬운 이름·한 줄 설명·관련 검색어·고르는 법은 '지금 뜨는 식품' 화면과 같게.
 * 2026-12-24 사용자 결정: 계기는 날짜·출처가 확인된 것만 출처 링크와 함께. 명절·계절 수요는 '추정' 표시를 붙여 보여 준다.
 */
import { ArrowRight, TrendingUp } from "lucide-react";
import type { TrendEntry, TrendListBlock } from "../types/blocks";
import { useChatActions } from "./ChatActions";

const md = (d: string | null) => (d ? `${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}` : "");

function Spark({ values }: { values: number[] }) {
  if (values.length < 2) return null;
  const w = 96, h = 30, max = Math.max(...values, 1);
  const pts = values.map((v, i) => `${(i * w) / (values.length - 1)},${h - 2 - (v * (h - 4)) / max}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-[30px] w-24 shrink-0 text-accent" aria-hidden>
      <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" points={pts} />
    </svg>
  );
}

function Row({ it, n }: { it: TrendEntry; n: number }) {
  const { send, busy } = useChatActions();
  return (
    <li className="py-3.5 first:pt-1 last:pb-1">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 w-5 shrink-0 text-center text-[15px] font-extrabold text-accent">{n}</span>
        <div className="min-w-0 flex-1">
          <button type="button" disabled={busy} onClick={() => send({ message: it.ask }, it.ask)}
            className="group inline-flex items-center gap-1 text-left text-[17px] font-bold leading-snug hover:underline disabled:opacity-60">
            {it.display || it.keyword}{it.size && <span className="text-[14px] font-medium text-ink2">{it.size} 검색</span>}<ArrowRight size={15} className="text-ink3 transition group-hover:translate-x-0.5 group-hover:text-accent" aria-hidden />
          </button>
          {it.what && <p className="break-keep text-[14.5px] text-ink2">{it.what}</p>}
          <p className="mt-0.5 text-[14.5px] text-ink2">
            {it.status === "surging" && it.times
              ? <>검색량이 평소의 <b className="text-accent">약 {it.times}배</b></>
              : <>최근 새로 검색되기 시작</>}
            {it.kind && <span className="text-ink3"> · {it.kind === "묶음" ? "여러 식품" : it.kind === "확인 중" ? "무엇인지 확인 중" : it.kind}</span>}
            {it.event && <span className="text-ink3"> · {it.event}</span>}
          </p>
          {!!it.aliases?.length && <p className="mt-0.5 break-keep text-[13.5px] text-ink2"><span className="font-semibold text-ink">관련 검색어</span> {it.aliases.join(" · ")}</p>}
          {it.cause && (
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink2">
              <span className="font-semibold text-ink">같은 시기 소식</span> {it.cause}
              {it.cause_url && <> · <a href={it.cause_url} target="_blank" rel="noopener noreferrer" className="underline hover:text-accent">출처</a></>}
            </p>
          )}
          {!it.cause && it.guess && (
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink2">
              <span className="mr-1 rounded-full bg-chip px-2 py-0.5 text-[12.5px] font-semibold text-ink2">추정</span>{it.guess}
            </p>
          )}
          {it.more && (
            <button type="button" disabled={busy} onClick={() => send({ message: it.more!.ask }, it.more!.ask)}
              className="mt-2 rounded-full border border-line px-3 py-1.5 text-[13.5px] font-semibold transition hover:border-ink3 disabled:opacity-60">
              {it.more.label}
            </button>
          )}
        </div>
        <Spark values={it.spark} />
      </div>
    </li>
  );
}

export function TrendList({ block }: { block: TrendListBlock }) {
  const { title, data_until, items, note } = block.data;
  if (!items.length) return null;
  return (
    <section aria-label={title} className="card my-3 px-4 py-3 sm:px-5">
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line pb-2">
        <h3 className="flex items-center gap-1.5 text-[16px] font-bold"><TrendingUp size={17} className="text-accent" aria-hidden />{title}</h3>
        {data_until && <span className="text-xs text-ink3">{md(data_until)} 기준</span>}
      </header>
      <ol className="divide-y divide-line">{items.map((it, i) => <Row key={it.keyword} it={it} n={i + 1} />)}</ol>
      {note && <p className="border-t border-line pt-2 text-xs text-ink3">{note}</p>}
    </section>
  );
}
