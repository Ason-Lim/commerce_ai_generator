import { useEffect, useState } from "react";
import { Brand } from "./Brand";
import { ArrowRight, ChevronDown, ChevronUp, SendHorizontal, TrendingUp } from "lucide-react";
import { MobileTabBar, MOBILE_TAB_H, ShelfLink, SiteFooter, SiteNav } from "./SiteNav";
import { fetchTrends, type TrendItem, type TrendView } from "../api/client";

/**
 * 지금 뜨는 식품 (2026-10-31) — 네이버 데이터랩 검색량이 평소보다 크게 늘어난 식품.
 * 배수는 그 식품 자신의 평소(약 한 달 전) 검색량과 비교한 값이고, 원인은 블로그 제목에서 찾은 단서·AI 추정일 뿐이다.
 * '추천 상품 보기'는 대화 화면으로 돌아가 그 상품을 물어본다 (상품 검색은 고객이 누를 때만).
 */
export const PENDING_ASK = "ai-food-pending-ask";
/** 2026-12-04 사용자 요청: 처음 6개, '펼치기'를 누르면 10개 더 (최대 16개). */
export const FIRST_SHOWN = 6;
export const MORE_SHOWN = 10;

function Spark({ values }: { values: number[] }) {
  const w = 120, h = 36, max = Math.max(...values, 1);
  const pts = values.map((v, i) => `${(i * w) / Math.max(values.length - 1, 1)},${h - 2 - (v * (h - 4)) / max}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-9 w-28 shrink-0" aria-hidden>
      <polyline fill="none" stroke="currentColor" strokeWidth="2" points={pts} />
    </svg>
  );
}

function Card({ it }: { it: TrendItem }) {
  const ask = () => askInChat(it.ask);
  const signals = Object.entries(it.cross.parts).filter(([, v]) => v).map(([k]) => k);
  return (
    <li className="card flex flex-col gap-3 p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-bold leading-snug">{it.keyword}</h2>
          <p className="mt-1 text-[15px] text-ink2">
            {it.status === "surging" && it.times
              ? <>검색량이 평소의 <b className="text-accent">약 {it.times}배</b>{it.onset && <> · {it.onset.slice(5).replace("-", "/")}부터</>}</>
              : <>최근 새로 검색되기 시작했어요{it.onset && <> · {it.onset.slice(5).replace("-", "/")}부터</>}</>}
          </p>
        </div>
        <span className="text-accent"><Spark values={it.spark} /></span>
      </div>
      <div className="flex flex-wrap gap-1.5 text-xs">
        {it.rank && <span className="tag bg-chip text-ink2">식품 검색어 {it.rank}위</span>}
        {signals.map((s) => <span key={s} className="tag bg-accentSoft text-accent">{s}</span>)}
        {it.youtube && it.youtube.previous != null && (
          <span className="tag bg-chip text-ink2">
            유튜브 최근 {it.youtube.window_days}일 영상 {it.youtube.recent}{it.youtube.recent_more ? "개 이상" : "개"}
            {" · 한 달 전 같은 기간 "}{it.youtube.previous}{it.youtube.previous_more ? "개 이상" : "개"}
          </span>
        )}
        {it.clues.map((c) => <span key={c} className="tag bg-chip text-ink2">블로그 단서: {c}</span>)}
      </div>
      {it.cause && <p className="text-sm leading-relaxed text-ink2"><b className="font-semibold text-ink">계기(추정)</b> {it.cause}</p>}
      {/* 2026-11-20: 카드의 '트렌드 글 읽기'는 뺐다. 2026-12-04: 관리자가 승인한 연결만 — 답이 있는 곳(글·상품 묶음)으로 바로 */}
      {it.link && (
        <a href={it.link.href}
          className="flex items-center gap-3 rounded-xl border border-accent/30 bg-accentSoft px-3.5 py-2.5 text-left transition hover:border-accent">
          <span className="min-w-0 flex-1">
            <span className="block text-xs font-semibold text-accent">{it.link.relation === "products" ? "관련 상품 보기" : "관련 글"}</span>
            <span className="block truncate text-sm font-semibold text-ink">{it.link.title}</span>
            {it.link.reason && <span className="block text-xs text-ink2">{it.link.reason}</span>}
          </span>
          <ArrowRight size={16} className="shrink-0 text-accent" aria-hidden />
        </a>
      )}
      <div>
        <button type="button" onClick={ask}
          className="flex w-full items-center justify-center gap-1.5 rounded-full border border-line bg-surface px-4 py-2.5 text-sm font-semibold transition hover:border-ink3">
          추천 상품 보기 <ArrowRight size={15} aria-hidden />
        </button>
      </div>
    </li>
  );
}

function askInChat(text: string) {
  try { sessionStorage.setItem(PENDING_ASK, text); } catch { /* 저장이 막혀도 대화 화면으로는 간다 */ }
  window.location.hash = "";
}

/** 2026-12-04 사용자: 지금 뜨는 식품에서도 바로 물어보기 — 보내면 대화 화면으로 가서 그 질문에 답하고, 이어서 계속 묻는다. */
function AskBar() {
  const [q, setQ] = useState("");
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    const text = q.trim();
    if (text) askInChat(text);
  };
  return (
    <form onSubmit={send} className="sticky z-10 mt-6 sm:!bottom-4" style={{ bottom: MOBILE_TAB_H + 8 }}>
      <div className="flex items-center gap-2 rounded-full border border-line bg-surface py-1.5 pl-4 pr-1.5 shadow-sm focus-within:border-accent">
        <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={200} aria-label="식품·레시피 질문"
          placeholder="뜨는 식품이 궁금하면 물어보세요 (예: 방어 추천해줘, 방어 손질법)"
          className="min-w-0 flex-1 bg-transparent py-1.5 text-[15px] outline-none placeholder:text-stone-400" />
        <button type="submit" disabled={!q.trim()} aria-label="물어보기"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent text-white transition disabled:opacity-40">
          <SendHorizontal size={16} aria-hidden />
        </button>
      </div>
    </form>
  );
}

export function TrendsPage() {
  const [view, setView] = useState<TrendView | null>(null);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    fetchTrends(ctrl.signal).then(setView).catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof Error ? e.message : "오류"); });
    return () => ctrl.abort();
  }, []);
  useEffect(() => { document.title = "Trending | AI 식품 추천"; }, []);
  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="sticky top-0 z-10 border-b border-stone-200/70 bg-paper/95 backdrop-blur">
        {/* 대화 화면과 같은 머리줄 (2026-11-18 헤더 B안): 로고는 본문 왼쪽 끝, 메뉴는 오른쪽 */}
        <div className="mx-auto flex h-[64px] w-full max-w-[900px] items-center justify-between gap-3 px-4 sm:px-8">
          <Brand />
          <div className="flex items-center gap-2"><SiteNav current="hot" /><ShelfLink /></div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[900px] px-4 pt-8 sm:px-8 sm:!pb-12" style={{ paddingBottom: MOBILE_TAB_H + 32 }}>
        <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight sm:text-3xl"><TrendingUp className="text-accent" />지금 뜨는 식품</h1>
        <p className="mt-3 text-[15px] leading-7 text-stone-600">
          네이버 데이터랩에서 검색량이 <b>평소보다 크게 늘어난</b> 식품이에요. 배수는 그 식품의 평소(약 한 달 전) 검색량과 비교한 값이고,
          블로그 글·식품 검색어 순위·유튜브 영상이 함께 늘었는지도 표시해요.
        </p>
        {/* 2026-11-23 사용자 요청: 지금 뜨는 식품은 예전처럼 급상승 식품만 — 급상승·카테고리·쿠팡 식품 랭킹 탭(창 3-C 전체 화면)은 뺌.
            홈 '지금 순위'는 그대로. */}
        {view?.data_until && <p className="mt-1 text-sm text-stone-500">{view.data_until}까지의 검색량 기준 · 하루 한 번 갱신</p>}
        {error && <p className="mt-6 rounded-xl bg-warnSoft px-4 py-3 text-sm text-warn">불러오지 못했어요. 잠시 후 다시 열어 주세요.</p>}
        {!view && !error && <p className="mt-6 text-sm text-stone-500">불러오는 중…</p>}
        {view && view.items.length === 0 && (
          <p className="mt-6 rounded-xl bg-chip px-4 py-3 text-[15px] text-ink2">
            {view.status === "empty" ? "아직 오늘의 리포트가 없어요." : "지금은 평소보다 크게 늘어난 식품이 없어요."}
          </p>
        )}
        {view && view.items.length > 0 && (
          <ul id="hot-list" className="mt-6 grid gap-4">
            {view.items.slice(0, expanded ? FIRST_SHOWN + MORE_SHOWN : FIRST_SHOWN).map((it) => <Card key={it.keyword} it={it} />)}
          </ul>
        )}
        {view && view.items.length > FIRST_SHOWN && (
          <button type="button" onClick={() => setExpanded((v) => !v)} aria-expanded={expanded} aria-controls="hot-list"
            className="mt-4 flex w-full items-center justify-center gap-1.5 rounded-full border border-line bg-surface px-4 py-3 text-sm font-semibold transition hover:border-ink3">
            {expanded
              ? <>접기 <ChevronUp size={16} aria-hidden /></>
              : <>펼치기 · {Math.min(view.items.length - FIRST_SHOWN, MORE_SHOWN)}개 더 보기 <ChevronDown size={16} aria-hidden /></>}
          </button>
        )}
        {view && <AskBar />}
        <p className="mt-8 text-[13px] leading-6 text-stone-500">
          검색량은 네이버 데이터랩 검색어 트렌드(상대 지수)로 계산했어요. 검색이 늘어난 원인은 확인된 사실이 아니라 블로그 제목에서 찾은 단서와 AI 추정이에요.
        </p>
        <SiteFooter />
      </main>
      <MobileTabBar current="hot" />
    </div>
  );
}
