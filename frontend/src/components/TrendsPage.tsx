import { useEffect, useState } from "react";
import { Brand } from "./Brand";
import { ArrowRight, ChevronDown, ChevronUp, CircleHelp, FlaskConical, Moon, Package, SendHorizontal, Store, TrendingUp, type LucideIcon } from "lucide-react";
import { CategoryArt } from "./CategoryArt";
import { MobileTabBar, MOBILE_TAB_H, ShelfLink, SiteFooter, SiteNav } from "./SiteNav";
import { photoCredit, photoNote, photosFor } from "../lib/foodPhotos";
import { fetchNightFoods, fetchTrends, type NightFood, type TrendItem, type TrendView } from "../api/client";

/**
 * 지금 뜨는 식품 (2026-10-31) — 네이버 데이터랩 검색량이 평소보다 크게 늘어난 식품.
 * 2026-12-16 사용자 결정: 카드에는 배수·그래프·계기(12-22부터 출처가 확인된 것만)·상품 보기만 — 계산 방법이 드러나는 꼬리표(순위·유튜브·블로그 단서)는 보이지 않는다.
 * '상품 보기'는 대화 화면으로 돌아가 그 상품을 물어본다 (상품 검색은 고객이 누를 때만).
 */
export const PENDING_ASK = "ai-food-pending-ask";
/** 2026-12-21: 입력창에서 물을 때 보이던 식품 수 — 대화가 보던 목록에 이어지게 함께 보낸다 */
export const PENDING_HOT = "ai-food-pending-hot";
/** 2026-12-04 사용자 요청: 처음 6개, '펼치기'를 누르면 10개 더 (최대 16개). */
export const FIRST_SHOWN = 6;
export const MORE_SHOWN = 10;

function Spark({ values }: { values: number[] }) {
  const w = 120, h = 36, max = Math.max(...values, 1);
  const pts = values.map((v, i) => `${(i * w) / Math.max(values.length - 1, 1)},${h - 2 - (v * (h - 4)) / max}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-8 w-full" preserveAspectRatio="none" aria-hidden>
      <polyline fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" points={pts} />
    </svg>
  );
}

const TAG = "inline-block rounded-full bg-chip px-2.5 py-1 text-[13px] font-semibold text-ink2";

/** 보이는 높이 36px, 누르는 자리는 위아래로 넓혀 44px */
const CARD_BTN = "relative inline-flex h-9 items-center gap-1 rounded-full px-4 text-sm font-semibold transition after:absolute after:inset-x-0 after:-inset-y-1 after:content-['']";

/** 식품이 아닌 갈래의 그림 (2026-12-26) — 사진 대신 무엇의 이름인지 보인다 */
const KIND_ICONS: Record<string, LucideIcon> = { "판매자": Store, "건강 성분": FlaskConical, "묶음": Package, "확인 중": CircleHelp };
const KIND_LABELS: Record<string, string> = { "묶음": "여러 식품", "확인 중": "무엇인지 확인 중" };
const BUY_LABELS: Record<string, string> = { "판매자": "취급 상품 보기", "건강 성분": "관련 상품 보기", "확인 중": "이름으로 찾아보기" };

/** 맞는 사진이 없는 카드 — 다른 식품 사진으로 채우지 않는다 (2026-12-26 사용자: '상추'에 바나나, '황가오리회'에 브로콜리) */
function NoPhoto({ it }: { it: TrendItem }) {
  const Icon = it.kind ? KIND_ICONS[it.kind] : undefined;
  const art = it.kind === "조미료" ? "cook" : it.art ?? "cook";      // '참치액'은 생선이 아니라 조미료 그림
  const name = it.display || it.keyword;
  const long = name.split(" ").some((w) => w.length > 6);            // 한 글자만 다음 줄로 넘어가지 않게
  return (
    <span aria-hidden data-nophoto={it.kind ?? art}
      className="flex h-28 w-28 shrink-0 items-center justify-center rounded-xl bg-chip text-ink2">
      {/* 2026-12-26 사용자: 사진이 없으면 썸네일에 이름을 글씨로 (한라 참치액, 인삼 다당체) */}
      <span className={`flex h-full w-full flex-col items-center justify-center gap-1 rounded-xl p-2 text-center ${Icon ? "" : "bg-accentSoft text-accent"}`}>
        {Icon ? <Icon size={30} strokeWidth={1.5} /> : <CategoryArt tag={art} size={44} />}
        <span className={`line-clamp-2 break-keep font-bold leading-tight ${long ? "text-[13px]" : "text-[16px]"}`} style={{ overflowWrap: "anywhere" }}>{name}</span>
      </span>
    </span>
  );
}

/** 2026-12-23 (Stitch 시안에서 고른 것): 두 줄 배치 · 배수 배지 · 진한 버튼. 사진은 이름이 맞을 때만 */
function Card({ it, photo }: { it: TrendItem; photo: string | null }) {
  const ask = () => askInChat(it.ask);
  const note = photoNote(photo, it.keyword);
  const buy = (it.kind && BUY_LABELS[it.kind]) || "상품 보기";
  return (
    <li className="card flex flex-col gap-3 p-4">
      <div className="flex gap-4">
        {photo
          ? (
            <span className="relative h-28 w-28 shrink-0">
              <img src={photo} alt="" loading="lazy" className="h-full w-full rounded-xl bg-chip object-cover" />
              {note && <span className="absolute bottom-1.5 left-1.5 rounded-full bg-black/65 px-2 py-0.5 text-[12px] font-medium text-white">{note}</span>}
            </span>
          )
          : <NoPhoto it={it} />}
        <div className="flex min-w-0 flex-1 flex-col">
          <p className="flex flex-wrap gap-1.5">
            <span className="inline-block rounded-full bg-accentSoft px-2.5 py-1 text-[13px] font-semibold text-accent">
              {it.status === "surging" && it.times ? <>검색량 평소의 약 {it.times}배</> : <>최근 새로 검색돼요</>}
            </span>
            {it.kind && <span className={TAG}>{KIND_LABELS[it.kind] ?? it.kind}</span>}
            {it.event && <span className={TAG}>{it.event}</span>}
            {it.cause && <span className={TAG}>보도·방송</span>}
          </p>
          <h2 className="mt-1.5 break-keep text-lg font-bold leading-snug" style={{ textWrap: "balance" }}>{it.display || it.keyword}
            {/* 검색어에 중량이 붙어 있던 것 — 배수는 '상추 4kg' 검색의 것이라 숨기지 않고 옆에 적는다 */}
            {it.size && <span className="ml-1.5 whitespace-nowrap text-sm font-medium text-ink2">{it.size} 검색</span>}
          </h2>
          {it.what && <p className="mt-0.5 break-keep text-sm leading-snug text-ink2">{it.what}</p>}
          <span className="mt-auto block pt-2 text-accent"><Spark values={it.spark} /></span>
          {it.spark.length > 1 && <span className="text-[12px] text-ink3">최근 {it.spark.length}일 검색 관심</span>}
        </div>
      </div>
      {/* 날짜·출처가 확인된 계기는 출처 링크와 함께, 명절·계절 수요는 '추정' 표시로 (2026-12-24 사용자 결정) */}
      {it.cause && (
        <p className="text-sm leading-relaxed text-ink2">
          <b className="font-semibold text-ink">같은 시기 소식</b> {it.cause}
          {it.cause_url && <> · <a href={it.cause_url} target="_blank" rel="noopener noreferrer" className="underline hover:text-accent">출처</a></>}
        </p>
      )}
      {!it.cause && it.guess && (
        <p className="text-sm leading-relaxed text-ink2">
          <span className="mr-1 rounded-full bg-chip px-2 py-0.5 text-[12.5px] font-semibold text-ink2">추정</span>{it.guess}
        </p>
      )}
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
      {/* 2026-12-24 사용자: 넓은 검정 버튼이 사진보다 먼저 보였다 — 글자 너비만 한 청록 버튼을 오른쪽에 */}
      <div className="mt-auto flex flex-wrap items-center justify-end gap-2">
        {/* 같은 상품을 부르는 검색어는 한 카드에 — 배수는 대표 검색어 것만 */}
        {!!it.aliases?.length && <p className="mr-auto min-w-0 break-keep text-[13px] text-ink2"><b className="font-semibold text-ink">관련 검색어</b> {it.aliases.join(" · ")}</p>}
        <div className="ml-auto flex shrink-0 gap-2">
          {it.more && (
            <button type="button" onClick={() => askInChat(it.more!.ask)}
              className={`${CARD_BTN} bg-chip text-ink2 hover:text-ink`}>
              {it.more.label}
            </button>
          )}
          <button type="button" onClick={ask} aria-label={`${it.display || it.keyword} ${buy}`}
            className={`${CARD_BTN} bg-accent text-onAccent hover:opacity-90`}>
            {buy} <ArrowRight size={15} aria-hidden />
          </button>
        </div>
      </div>
    </li>
  );
}

function askInChat(text: string, seenHot = 0) {
  try {
    sessionStorage.setItem(PENDING_ASK, text);
    if (seenHot > 0) sessionStorage.setItem(PENDING_HOT, String(seenHot)); else sessionStorage.removeItem(PENDING_HOT);
  } catch { /* 저장이 막혀도 대화 화면으로는 간다 */ }
  window.location.hash = "";
}

/** 2026-12-04 사용자: 지금 뜨는 식품에서도 바로 물어보기 — 보내면 대화 화면으로 가서 그 질문에 답하고, 이어서 계속 묻는다. */
function AskBar({ seen, top }: { seen: number; top?: TrendItem }) {
  const [q, setQ] = useState("");
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    const text = q.trim();
    if (text) askInChat(text, seen);
  };
  return (
    <form onSubmit={send} className="sticky z-10 mt-6 sm:!bottom-4" style={{ bottom: MOBILE_TAB_H + 8 }}>
      <div className="flex items-center gap-2 rounded-full border border-line bg-surface py-1.5 pl-4 pr-1.5 shadow-sm transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15">
        <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={200} aria-label="식품·레시피 질문"
          placeholder={top ? `예: ${top.display || top.keyword} 추천해줘` : "뜨는 식품이 궁금하면 물어보세요"}
          className="boxed-input min-w-0 flex-1 bg-transparent py-1.5 text-[15px] outline-none placeholder:text-ink3" />
        <button type="submit" disabled={!q.trim()} aria-label="물어보기"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent text-onAccent transition disabled:opacity-40">
          <SendHorizontal size={16} aria-hidden />
        </button>
      </div>
    </form>
  );
}

/** 요즘 찾는 야식 (2026-12-31) — 늘어난 야식이 없는 날은 묶음째 숨긴다 */
function NightFoods({ rows }: { rows: NightFood[] }) {
  const photos = photosFor(rows.map((r) => ({ keyword: r.name })));
  return (
    <section aria-labelledby="hot-night-title" className="mt-8">
      <h2 id="hot-night-title" className="flex items-center gap-2 text-lg font-bold"><Moon size={18} className="text-accent" aria-hidden />요즘 찾는 야식</h2>
      <p className="mt-1 text-sm leading-6 text-ink2">최근 한 주 검색이 앞선 네 주보다 늘어난 야식이에요. 하루 전체 검색이고, 밤에만 센 숫자는 아니에요.</p>
      <ul id="hot-night" className="mt-3 grid gap-3 sm:grid-cols-2">
        {rows.map((r, i) => (
          <li key={r.name}>
            <button type="button" onClick={() => askInChat(r.ask)}
              className="card flex w-full items-center gap-3 p-3 text-left transition hover:border-accent">
              {photos[i]
                ? <img src={photos[i]!} alt="" loading="lazy" className="h-16 w-16 shrink-0 rounded-xl bg-chip object-cover" />
                : <span aria-hidden className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl bg-accentSoft p-1 text-center text-[13px] font-bold leading-tight text-accent">{r.name}</span>}
              <span className="min-w-0 flex-1">
                <span className="block break-keep font-bold">{r.name}</span>
                <span className="block text-sm text-ink2">검색 {r.ratio.toFixed(1)}배{r.yearly && " · 작년 이맘때도 늘었어요"}</span>
              </span>
              <ArrowRight size={16} className="shrink-0 text-accent" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function TrendsPage() {
  const [view, setView] = useState<TrendView | null>(null);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [night, setNight] = useState<NightFood[]>([]);
  useEffect(() => {
    const ctrl = new AbortController();
    fetchNightFoods(ctrl.signal).then(setNight).catch(() => { /* 야식 묶음은 덤 — 없으면 숨긴다 */ });
    fetchTrends(ctrl.signal).then(setView).catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof Error ? e.message : "오류"); });
    return () => ctrl.abort();
  }, []);
  const shown = (view?.items ?? []).slice(0, expanded ? FIRST_SHOWN + MORE_SHOWN : FIRST_SHOWN);
  const photos = photosFor(shown.map((it) => ({ keyword: it.keyword, food: it.food })), true);
  const credits = [...new Map(photos.flatMap((p) => { const c = photoCredit(p); return c ? [[c.href, c] as const] : []; })).values()];
  const foods = shown.filter((it) => it.section !== "aside").length;      // 서버가 식품을 먼저 보낸다
  useEffect(() => { document.title = "Trending | AI 식품 추천"; }, []);
  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/95 backdrop-blur">
        {/* 대화 화면과 같은 머리줄 (2026-11-18 헤더 B안): 로고는 본문 왼쪽 끝, 메뉴는 오른쪽 */}
        <div className="mx-auto flex h-[64px] w-full max-w-[900px] items-center justify-between gap-3 px-4 sm:px-8">
          <Brand />
          <div className="flex items-center gap-2"><SiteNav current="hot" /><ShelfLink /></div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[900px] px-4 pt-8 sm:px-8 sm:!pb-12" style={{ paddingBottom: MOBILE_TAB_H + 32 }}>
        <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight sm:text-3xl"><TrendingUp className="text-accent" />지금 뜨는 식품</h1>
        {/* 2026-12-16 사용자 요청: 계산 방법(비교 기간·함께 보는 신호)은 첫 안내에 쓰지 않는다 — 뜻과 기준일만. 출처는 맨 아래 한 줄 */}
        <p className="mt-3 text-[15px] leading-7 text-ink2">
          평소보다 검색량이 크게 늘어난 식품이에요. 인기 순위나 판매량은 아니에요.{view?.data_until && <span className="whitespace-nowrap text-ink3"> {view.data_until} 기준</span>}
        </p>
        {/* 2026-12-26: 순서와 숫자 읽는 법. 비교 기간은 12-16 결정대로 적지 않는다 */}
        <details className="mt-2 text-sm leading-6 text-ink2">
          <summary className="w-fit cursor-pointer py-1.5 font-semibold text-ink2 underline underline-offset-4 hover:text-ink">숫자 읽는 법</summary>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            <li>식품을 먼저, 그 안에서 많이 늘어난 순서로 보여 드려요.</li>
            <li>'약 5배'는 그 검색어의 평소 검색량과 견준 값이에요. 원래 적게 찾던 말은 조금만 늘어도 배수가 커져요.</li>
            <li>실제 검색 횟수는 알 수 없어요. 배수가 크다고 더 많이 찾는 식품은 아니에요.</li>
            <li>그래프는 카드마다 눈금이 달라서 높이로 식품끼리 비교할 수 없어요.</li>
          </ul>
        </details>
        {/* 2026-11-23 사용자 요청: 지금 뜨는 식품은 예전처럼 급상승 식품만 — 급상승·카테고리·쿠팡 식품 랭킹 탭(창 3-C 전체 화면)은 뺌.
            홈 '지금 순위'는 그대로. */}
        {error && <p className="mt-6 rounded-xl bg-warnSoft px-4 py-3 text-sm text-warn">불러오지 못했어요. 잠시 후 다시 열어 주세요.</p>}
        {!view && !error && <p className="mt-6 text-sm text-ink2">불러오는 중…</p>}
        {view && view.items.length === 0 && (
          <p className="mt-6 rounded-xl bg-chip px-4 py-3 text-[15px] text-ink2">
            {view.status === "empty" ? "아직 오늘의 리포트가 없어요." : "지금은 평소보다 크게 늘어난 식품이 없어요."}
          </p>
        )}
        {foods > 0 && (
          <ul id="hot-list" className="mt-6 grid gap-3 sm:grid-cols-2">
            {shown.slice(0, foods).map((it, i) => <Card key={it.keyword} it={it} photo={photos[i]} />)}
          </ul>
        )}
        {foods < shown.length && (
          <section aria-labelledby="hot-aside-title" className="mt-8">
            <h2 id="hot-aside-title" className="text-lg font-bold">따로 볼 이름</h2>
            <p className="mt-1 text-sm leading-6 text-ink2">판매자·성분 이름이거나, 행사가 지났거나, 무엇인지 아직 확인하지 못한 검색어예요.</p>
            <ul id="hot-aside" className="mt-3 grid gap-3 sm:grid-cols-2">
              {shown.slice(foods).map((it, i) => <Card key={it.keyword} it={it} photo={photos[foods + i]} />)}
            </ul>
          </section>
        )}
        {view && view.items.length > FIRST_SHOWN && (
          <button type="button" onClick={() => setExpanded((v) => !v)} aria-expanded={expanded} aria-controls="hot-list hot-aside"
            className="mt-4 flex w-full items-center justify-center gap-1.5 rounded-full border border-line bg-surface px-4 py-3 text-sm font-semibold transition hover:border-ink3">
            {expanded
              ? <>접기 <ChevronUp size={16} aria-hidden /></>
              : <>펼치기 · {Math.min(view.items.length - FIRST_SHOWN, MORE_SHOWN)}개 더 보기 <ChevronDown size={16} aria-hidden /></>}
          </button>
        )}
        {view && night.length > 0 && <NightFoods rows={night} />}
        {view && <AskBar top={view.items[0]} seen={Math.min(view.items.length, expanded ? FIRST_SHOWN + MORE_SHOWN : FIRST_SHOWN)} />}
        <p className="mt-8 text-[13px] leading-6 text-ink3">
          자료: 네이버 데이터랩 · '같은 시기 소식'은 날짜와 출처가 확인된 보도·방송이에요. 그 때문에 검색이 늘었다고 확인된 것은 아니에요. '추정'은 명절이나 계절 수요로 짐작한 것이에요.
          {photos.some(Boolean) && " 사진은 알아보기 쉽게 넣은 참고 이미지이고 실제 상품이 아니에요."}
          {credits.map((c) => <span key={c.href}> <a href={c.href} target="_blank" rel="noopener noreferrer" className="underline hover:text-accent">{c.text}</a>.</span>)}
        </p>
        <SiteFooter />
      </main>
      <MobileTabBar current="hot" />
    </div>
  );
}
