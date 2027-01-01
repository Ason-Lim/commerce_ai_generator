import { createContext, useContext, useRef, useState } from "react";
import { Calculator, ExternalLink, Heart, Landmark, Lightbulb, MessageCircle, Store, TrendingUp, type LucideIcon } from "lucide-react";
import type { Candidate, PageItem, ProductListBlock, SponsoredListBlock, WhyBasis, WhyLine } from "../types/blocks";
import { cardToCandidate } from "../api/adapt";
import { goHref, logDirectClick } from "../api/client";
import { cx, won } from "../lib/format";
import { useSaved } from "../state/saved";
import { prefHits, usePrefs } from "../state/shelf";
import { setPlanPick, usePlanPick } from "../state/planSelection";
import { useChatActions } from "./ChatActions";
import { MallCheckNote, SourceMeta, Thumb, TotalPrice, UnitPrice, UnverifiedTags, VarietyMixTag, WeightNoteTag } from "./ui";

/** 사유의 근거 종류 — 화면에 그대로 보여 준다 (2026-11-01) */
export const BASIS: Record<WhyBasis, { label: string; title: string }> = {
  calc: { label: "비교 계산", title: "이번에 찾은 후보끼리 상품명 표기 중량·판매가로 계산했어요" },
  mall: { label: "판매처 표시", title: "판매처 검색 결과에 표시된 내용이에요" },
  you: { label: "말씀하신 조건", title: "대화에서 알려 주신 조건이에요" },
  public: { label: "공공 시세", title: "KAMIS(농산물유통정보) 공개 시세와 견줘 본 참고값이에요. 추천 순서에는 쓰지 않았어요" },
  note: { label: "안내", title: "이 상품이 어떤 칸에 있는지 알려 드리는 말이에요 (계산 아님)" },
  trend: { label: "검색 트렌드", title: "그 식품의 검색이 평소보다 크게 늘었다는 뜻이에요(자료: 네이버 데이터랩). 맛·품질을 뜻하지는 않아요" },
};

const ROLE_TONE: Record<string, string> = {
  value: "bg-accentSoft text-accent", lowest: "bg-accentSoft text-accent", fast: "bg-[#fdecea] text-[#c62828]",
  ample: "bg-chip text-ink", gift: "bg-sponsorSoft text-sponsor", alt: "bg-chip text-ink2",
  // 2026-11-13: 가정용 양은 가성비와 같은 계열, 당도 표기는 판매자 표기(선물용)와 같은 계열 — 판매자 주장임을 색으로도 구분
  house: "bg-accentSoft text-accent", sweet: "bg-sponsorSoft text-sponsor",
  // 2026-12-02: 붙여 넣은 상품명과 같은 상품
  exact: "bg-ink text-paper",
};

export function RoleBadge({ c }: { c: Pick<Candidate, "role" | "roleLabel"> }) {
  if (!c.role || !c.roleLabel) return null;
  return <span className={cx("tag font-bold", ROLE_TONE[c.role] ?? "bg-chip text-ink2")}>{c.roleLabel}</span>;
}

/** 근거 종류별 아이콘·색 (2026-11-04) — 무엇을 보고 골랐는지 한눈에 */
const BASIS_LOOK: Record<WhyBasis, { icon: LucideIcon; dot: string; pill: string }> = {
  calc: { icon: Calculator, dot: "bg-accentSoft text-accent", pill: "bg-accentSoft text-accent" },
  mall: { icon: Store, dot: "bg-chip text-ink2", pill: "bg-chip text-ink2" },
  you: { icon: MessageCircle, dot: "bg-reviewSoft text-review", pill: "bg-reviewSoft text-review" },
  public: { icon: Landmark, dot: "bg-warnSoft text-warn", pill: "bg-warnSoft text-warn" },
  trend: { icon: TrendingUp, dot: "bg-sponsorSoft text-sponsor", pill: "bg-sponsorSoft text-sponsor" },
  note: { icon: Store, dot: "bg-chip text-ink3", pill: "bg-chip text-ink3" },
};

/** 사유 속 숫자(가격·100g당·%·kg)를 굵게 — 근거가 되는 값이 먼저 보이게 */
function Emph({ text }: { text: string }) {
  // 2026-11-11: 사유 줄이 비어 오거나 모양이 다르면 화면 전체가 멈추지 않게 (냉동 목록 why 가 문자열로 와서 빈 화면이 됐다)
  if (typeof text !== "string") return null;
  const parts = text.split(/(\d[\d,.]*\s?(?:원\/100g|원|%|kg|g|개|배)?)/g);
  return <>{parts.map((p, i) => (i % 2 === 1 && /\d/.test(p) ? <strong key={i} className="font-semibold text-ink">{p}</strong> : <span key={i}>{p}</span>))}</>;
}

/** 왜 추천했나요 — 첫 사유를 크게, 사유마다 근거 종류 아이콘·라벨 */
export function WhyList({ c, upTo, from }: { c: Candidate; upTo?: number; from?: number }) {
  // 2026-12-12 화면 개편 ②: 카드에는 이유 2개까지(upTo), 나머지는 '근거 더 보기' 안에서(from)
  const all = (c.why ?? []).filter((w) => w && typeof w === "object" && typeof w.text === "string");
  const why = from != null ? all.slice(from) : upTo != null ? all.slice(0, upTo) : all;
  if (!why.length) return null;
  const [lead, ...rest] = why;
  const look = (b: WhyBasis) => BASIS_LOOK[b] ?? BASIS_LOOK.mall;
  const Row = ({ w, main }: { w: WhyLine; main?: boolean }) => {
    const { icon: Icon, dot, pill } = look(w.basis);
    return (
      <li className="flex items-start gap-2.5">
        <span className={cx("mt-0.5 flex shrink-0 items-center justify-center rounded-full", main ? "h-7 w-7" : "h-6 w-6", dot)} aria-hidden>
          <Icon size={main ? 15 : 13} />
        </span>
        <div className="min-w-0 flex-1">
          {/* 2026-12-07 GPT 검토: 라벨이 문장 아래에 있어 다음 줄의 라벨로 읽혔다('말씀하신 조건'이 로켓배송 줄에 붙은 것처럼) — 문장 앞에 */}
          <p className={cx("leading-snug", main ? "text-[15px] text-ink" : "text-[14px] text-ink2")}>
            <span className={cx("mr-1.5 inline-block rounded-md px-1.5 py-px align-[1px] text-[10.5px] font-medium", pill)} title={BASIS[w.basis]?.title}>
              {BASIS[w.basis]?.label ?? "근거"}
            </span>
            <Emph text={w.text} />
          </p>
        </div>
      </li>
    );
  };
  if (from != null) return <ul className="space-y-2">{why.map((w) => <Row key={w.text} w={w} />)}</ul>;
  return (
    <section aria-label="왜 추천했나요" className="rounded-xl border border-accent/15 bg-accentSoft/40 px-3.5 py-3">
      <p className="mb-2 flex items-center gap-1.5 text-[12.5px] font-bold text-accent">
        <Lightbulb size={14} aria-hidden />왜 추천했나요
      </p>
      <ul className="space-y-2.5">
        <Row w={lead} main />
        {rest.map((w) => <Row key={w.text} w={w} />)}
      </ul>
    </section>
  );
}

export function SellerClaims({ c }: { c: Candidate }) {
  if (!c.sellerClaims?.length) return null;
  return (
    <p className="text-xs text-ink3" title="판매자가 상품명에 적은 문구예요. 확인되지 않았고 추천 순서에 쓰지 않았어요.">
      <span className="font-semibold text-ink2">판매자 표기</span> {c.sellerClaims.join(" · ")} <span className="text-ink3">(판매자 주장 · 우리가 확인하지 않음)</span>
    </p>
  );
}

export function SaveButton({ c, compact }: { c: Candidate; compact?: boolean }) {
  const { keys, pending, toggle } = useSaved();
  if (!c.cardKey) return null;
  const on = keys.has(c.cardKey);
  return (
    <button type="button" disabled={pending.has(c.cardKey)} onClick={() => void toggle(c.cardKey!, !on)}
      aria-pressed={on} aria-label={on ? "관심 상품에서 빼기" : "관심 상품에 담기"}
      className={cx("inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold transition disabled:opacity-50",
        on ? "border-[#e4312b]/40 bg-[#fdecea] text-[#c62828]" : "border-line bg-surface text-ink2 hover:border-ink3")}>
      <Heart size={14} fill={on ? "currentColor" : "none"} />{compact ? null : on ? "담음" : "관심"}
    </button>
  );
}

/** 상품명 속 [빨간특가] 같은 대괄호 태그를 분리한다. */
function splitTitle(title: string): { tags: string[]; name: string } {
  // [평점 4.93]·[후기 1,200] 같은 판매자 숫자 주장은 태그로 보이면 확인된 사실처럼 읽혀 빼고, '판매자 표기'로만 보여 준다
  const tags = (title.match(/\[([^\]]*)\]/g) ?? []).map((m) => m.slice(1, -1).trim())
    .filter((t) => t && !/평점|별점|만족도|리뷰|후기/.test(t));
  const name = title.replace(/\[[^\]]*\]\s*/g, "").trim();
  return { tags: [...new Set(tags)], name: name || title };
}

/** 같은 상품 중복 제거 — 2026-12-26: 이름만 같고 값이 다른 상품까지 지워 ⑤번이 비고 '다른 후보 5개'에 4개만 보였다 */
function uniqueByTitle<T extends { title: string; price?: number | null }>(items: T[]): T[] {
  const seen = new Set<string>();
  return items.filter((it) => {
    const key = `${it.title.trim()}|${it.price ?? ""}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** 2026-12-08 같은 상품 페이지로 묶인 판매 항목 — 접어 두고, 펼치면 항목마다 구성(상품명 표기 그대로)·가격·판매처 링크.
 *  옵션 관계·판매자는 확인하지 않았으므로 '옵션'이라 부르지 않는다. 가격은 카드와 같은 확인 시각의 값. */
function PageItems({ items, affiliate }: { items?: PageItem[]; affiliate?: boolean }) {
  if (!items || items.length < 2) return null;
  const won = (n: number) => `${n.toLocaleString("ko-KR")}원`;
  return (
    <details className="rounded-lg border border-line bg-chip/40 px-3 py-1.5 text-sm">
      <summary className="cursor-pointer select-none py-0.5 text-xs font-semibold text-ink2">
        같은 상품 페이지의 판매 항목 {items.length}개 보기
      </summary>
      <ul className="mt-1.5 divide-y divide-line">
        {items.map((r) => (
          <li key={r.go} className="flex items-center gap-2 py-1.5">
            <span className={cx("min-w-0 flex-1 truncate", r.label ? "text-ink" : "text-ink3")}>
              {r.label ?? "구성 표기 없음"}
              {r.current && <span className="ml-1.5 rounded bg-accent/10 px-1 py-px text-[11px] text-accent">이 카드</span>}
            </span>
            <span className="shrink-0 tabular-nums font-semibold">{r.price != null ? won(r.price) : "가격 확인 필요"}</span>
            <a href={r.go} target="_blank" rel={affiliate ? "sponsored noopener" : "noopener"}
              aria-label={`${r.label ?? "구성 표기 없는 항목"} 판매처에서 보기 (새 창)`}
              className="inline-flex shrink-0 items-center gap-0.5 text-xs text-ink2 hover:text-accent">
              보기 <ExternalLink size={12} aria-hidden />
            </a>
          </li>
        ))}
      </ul>
      <p className="pb-1 pt-1 text-[11px] text-ink3">
        구성은 상품명 표기 그대로예요(계산하지 않음) · 가격은 이 카드와 같은 확인 시각 기준 · 옵션 관계·판매자는 판매처에서 확인해 주세요
      </p>
    </details>
  );
}

/** 한 답의 상품이 모두 같은 때 확인한 가격이면 그 시각 — 목록 위에 한 번만 쓰고 카드에서는 뺀다 (BlockRenderer, 2026-12-22) */
export const SharedSeen = createContext<string | null>(null);

/** 카드에 보이는 추천 이유 한 줄 (2026-12-22) — 나머지 이유·긴 까닭은 '근거 보기' 안에 */
function LeadReason({ w }: { w: WhyLine }) {
  return (
    <p className="text-[14.5px] leading-snug text-ink">
      <span className={cx("mr-1.5 inline-block rounded-md px-1.5 py-px align-[1px] text-[10.5px] font-medium", (BASIS_LOOK[w.basis] ?? BASIS_LOOK.mall).pill)} title={BASIS[w.basis]?.title}>
        {BASIS[w.basis]?.label ?? "근거"}
      </span>
      <Emph text={w.short ?? w.text} />
    </p>
  );
}

const CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳".split("");

/** 세로로 쌓이는 개별 상품 카드 — 썸네일 왼쪽, 정보 오른쪽 */
function ProductCard({ c, sponsored, prefHit }: { c: Candidate; sponsored?: boolean; prefHit?: string[] }) {
  const { openDetail, sessionId, askAbout, aboutKey } = useChatActions();
  const sharedSeen = useContext(SharedSeen);
  const whys = (c.why ?? []).filter((w) => w && typeof w === "object" && typeof w.text === "string");
  // 2026-12-04: 카드마다 판매처 이동 — 구매·결제는 판매처에서 (구매 완료처럼 보이지 않게 '판매처에서 보기')
  const href = goHref({ goPath: c.goPath, url: c.url, rank: c.rank, direct: c.direct }, sessionId);
  const { tags, name } = splitTitle(c.title);
  // 미확인 태그는 실제 데이터(c.unverified)에서만, 중복 없이 표시.
  // 2026-11-24: 가격 줄에 이미 '배송비 미확인'이 보이면 '? 배송비' 태그는 뺀다 (같은 말이 두 번 보였다)
  const shipShown = c.shippingStatus === "unknown" || (!c.shippingStatus && c.shippingFee == null);
  const unverified = [...new Set(c.unverified)].filter((x) => !(shipShown && x === "배송비"));
  return (
    <article
      className={cx(
        "flex items-start gap-4 rounded-2xl border bg-surface p-4 transition hover:shadow-card",
        sponsored ? "border-dashed border-sponsor/40" : "border-line hover:border-accent/40",
      )}
    >
      <button type="button" onClick={() => openDetail(c)} aria-label={`${name} 상세 보기`} className="shrink-0">
        <Thumb c={c} />
      </button>
      <div className="min-w-0 flex-1 space-y-2">
        {(sponsored || c.affiliate || tags.length > 0 || c.roleLabel || c.cardKey || c.weightNote || c.varietyMix) && (
          <div className="flex flex-wrap items-center gap-1">
            {!sponsored && <RoleBadge c={c} />}
            {sponsored && <span className="tag bg-sponsorSoft text-sponsor">유료 소개</span>}
            {!sponsored && c.affiliate && (
              <span className="tag bg-chip text-ink2" title={`${c.affiliateProgram ?? "제휴"} 링크 — 구매 시 일정액의 수수료를 제공받습니다`}>
                제휴
              </span>
            )}
            {/* 2026-12-08 GPT 검토: 상품명 대괄호 문구(한정특가·최고17brix)는 서비스 보증처럼 보이지 않게 출처를 붙인다 */}
            {/* 2026-12-08 GPT 검토: [로켓프레시]·[로켓배송]은 쿠팡이 붙이는 표시 — 본문('쿠팡 표시')과 출처를 맞춘다 */}
            {tags.map((t) => {
              const mall = /로켓|쿠팡/.test(t);
              return <span key={t} className="tag bg-chip text-ink2"
                title={mall ? "쿠팡이 상품명에 붙인 표시예요 — 도착일은 판매처에서 확인해 주세요" : "판매자가 상품명에 적은 문구예요 — 확인되지 않았어요"}>
                <span className="text-ink3">{mall ? "쿠팡 표시 · " : "판매자 표기 · "}</span>{t}</span>;
            })}
            <WeightNoteTag note={c.weightNote} withDetail={!c.pageItems?.length} />
            <VarietyMixTag mix={c.varietyMix} />
            {!sponsored && <span className="ml-auto"><SaveButton c={c} /></span>}
          </div>
        )}
        <button type="button" onClick={() => openDetail(c)}
          className="line-clamp-2 block text-left text-base font-bold leading-snug hover:underline">
          {/* 2026-12-04 ①②③ — '두 번째 거 살래'처럼 짚어 말할 수 있게 (한 답 안의 화면 순서) */}
          {c.no != null && !sponsored && <span className="mr-1.5 text-accent" aria-label={`${c.no}번`}>{CIRCLED[c.no - 1] ?? `${c.no}.`}</span>}
          {name}
          {c.sliced && <span className="ml-1.5 inline-block rounded-md bg-chip px-1.5 py-px align-middle text-[11px] font-medium text-ink2"
            title="상품명에 썰어서 판다는 표시가 있어요 (덩어리 필렛이 아닐 수 있어요)">썬 회</span>}
        </button>
        {prefHit && prefHit.length > 0 && (
          <p className="rounded-lg bg-warnSoft px-2.5 py-1.5 text-xs text-warn">
            내 보관함 설정: 상품명에 '{prefHit.join("·")}'가 있어요 — 원재료·알레르기 표시는 판매처에서 꼭 확인하세요
          </p>
        )}
        <TotalPrice c={c} size="lg" />
        {/* 2026-12-12 화면 개편 ② (GPT 검토): 용량·단위 가격을 가격 바로 아래에 — 용량을 모르면 모른다고 (최저로 앞세우지 않음) */}
        {!sponsored && <SizeLine c={c} />}
        {!sponsored && (whys.length
          ? <LeadReason w={whys[0]} />
          : c.reasons[0] && <p className="text-sm leading-relaxed text-ink2">{c.reasons[0]}</p>)}
        {c.seenAt && c.seenAt !== sharedSeen && <p className="text-[11px] text-ink3">{c.seenAt} 확인 가격 · 지금은 다를 수 있어요</p>}
        {unverified.length > 0 && <UnverifiedTags items={unverified} compact />}
        {!sponsored && c.planPick && <PlanPickRow c={c} />}
        <div className="flex flex-wrap items-center gap-1.5">
        {href && (
          <a href={href} target="_blank" rel={c.affiliate || sponsored ? "sponsored noopener" : "noopener"}
            onClick={() => logDirectClick({ direct: c.direct, url: c.url, rank: c.rank }, sessionId)}
            className="inline-flex items-center gap-1.5 rounded-full bg-accent px-4 py-2 text-sm font-semibold text-onAccent transition hover:opacity-90">
            판매처에서 보기 <ExternalLink size={14} aria-hidden />
          </a>
        )}
        {!sponsored && c.cardKey && askAbout && (
          <button type="button" onClick={() => askAbout(c)} aria-pressed={aboutKey === c.cardKey}
            className={cx("inline-flex items-center gap-1.5 rounded-full border px-3.5 py-[7px] text-sm font-semibold transition",
              aboutKey === c.cardKey ? "border-accent bg-accentSoft text-ink" : "border-line bg-surface text-ink2 hover:border-ink3 hover:text-ink")}>
            <MessageCircle size={14} aria-hidden />이 상품 질문
          </button>
        )}
        </div>
        <CardMore c={c} sponsored={sponsored} />
      </div>
    </article>
  );
}

/** 나머지 근거·판매자 표기·판매 항목·출처는 접어 둔다 (카드가 길어 한 답이 화면 3쪽이 되던 문제) */
function CardMore({ c, sponsored }: { c: Candidate; sponsored?: boolean }) {
  const whys = (c.why ?? []).filter((w) => w && typeof w === "object" && typeof w.text === "string");
  const from = whys[0]?.short ? 0 : 1;          // 카드에 짧게 쓴 이유는 여기서 전체를 보여 준다
  const more = !sponsored && whys.length > from;
  const noSize = !sponsored && sizeUnknown(c);
  const claims = !sponsored && !!c.sellerClaims?.length;
  const items = !sponsored && (c.pageItems?.length ?? 0) > 1;
  return (
    <details className="group rounded-lg text-sm">
      <summary className="cursor-pointer select-none py-0.5 text-xs font-semibold text-ink2 hover:text-ink">
        근거·확인할 점 보기
      </summary>
      <div className="mt-2 space-y-2">
        {more && <WhyList c={c} from={from} />}
        {noSize && <p className="text-xs text-ink3">{SIZE_UNKNOWN}</p>}
        {claims && <SellerClaims c={c} />}
        {items && <PageItems items={c.pageItems} affiliate={c.affiliate} />}
        <MallCheckNote c={c} />
        <SourceMeta c={c} />
      </div>
    </details>
  );
}

/** 2026-12-22: '2~3개 비교해서 추천해 줘' — 같은 항목이 같은 높이에 오게 나란히 (휴대폰에서는 좌우로 넘긴다).
 *  사진은 판매처 상품 사진만, 판매자 표기는 상품명에 적힌 것만 (없으면 '적힌 것 없음'). */
function sidePer(c: Candidate): [string, string | null] {
  return c.per100g != null ? ["100g당", won(c.per100g)] : c.per100ml != null ? ["100ml당", won(c.per100ml)] : ["단위 가격", null];
}

/** 넓은 화면은 나란히, 휴대폰은 좌우로 넘긴다. 카드가 줄 높이를 함께 써서(subgrid) 넘겨도 같은 항목이 같은 자리에 온다.
 *  넘기지 않아도 견줄 수 있게 위에 번호별 가격 단추를 둔다 — 누르면 그 상품으로 간다. */
function SideCards({ cards }: { cards: { c: Candidate; prefHit?: string[] }[] }) {
  const track = useRef<HTMLUListElement>(null);
  const [index, setIndex] = useState(0);
  const onScroll = () => {
    const el = track.current;
    if (!el) return;
    const left = [...el.children].map((x) => Math.abs((x as HTMLElement).getBoundingClientRect().left - el.getBoundingClientRect().left - 16));
    const atEnd = el.scrollLeft + el.clientWidth >= el.scrollWidth - 2;
    setIndex(atEnd ? left.length - 1 : left.indexOf(Math.min(...left)));
  };
  const go = (i: number) => {
    const el = track.current;
    const card = el?.children[i];
    if (el && card) el.scrollBy({ left: card.getBoundingClientRect().left - el.getBoundingClientRect().left - 16, behavior: "smooth" });
  };
  return (
    <>
      <div className="mb-2 flex gap-1.5 overflow-x-auto md:hidden" role="group" aria-label="상품별 가격">
        {cards.map(({ c }, i) => {
          const [unit, per] = sidePer(c);
          return (
            <button key={c.cardKey ?? i} type="button" onClick={() => go(i)} aria-current={i === index}
              className={cx("min-w-[96px] flex-1 rounded-xl border px-2 py-1.5 text-center transition", i === index ? "border-accent bg-accentSoft" : "border-line bg-surface")}>
              <span className="block whitespace-nowrap text-sm font-bold"><span className="mr-0.5 text-accent">{CIRCLED[(c.no ?? i + 1) - 1] ?? `${c.no}.`}</span>{won(c.total ?? c.price)}</span>
              <span className="block whitespace-nowrap text-[11px] text-ink2">{per ? `${unit} ${per}` : "단위 가격 없음"}</span>
            </button>
          );
        })}
      </div>
      <ul ref={track} onScroll={onScroll}
        className={cx("-mx-4 grid snap-x snap-mandatory auto-cols-[84%] grid-flow-col grid-rows-[repeat(6,auto)] gap-3 overflow-x-auto scroll-px-4 px-4 pb-1 [scrollbar-width:none]",
          "md:mx-0 md:auto-cols-auto md:grid-flow-row md:grid-rows-none md:overflow-visible md:p-0",
          cards.length === 2 || cards.length === 4 ? "md:grid-cols-2" : "md:grid-cols-3")}>
        {cards.map(({ c, prefHit }, i) => <SideCard key={`${c.cardKey ?? i}-${c.title}`} c={c} prefHit={prefHit} />)}
      </ul>
      <p className="mt-1 text-center text-xs text-ink3 md:hidden">옆으로 넘겨 보세요 · <span aria-live="polite">{index + 1} / {cards.length}</span></p>
    </>
  );
}

function SideCard({ c, prefHit }: { c: Candidate; prefHit?: string[] }) {
  const { openDetail, sessionId, askAbout, aboutKey } = useChatActions();
  const sharedSeen = useContext(SharedSeen);
  const href = goHref({ goPath: c.goPath, url: c.url, rank: c.rank, direct: c.direct }, sessionId);
  const { tags, name } = splitTitle(c.title);
  const why = (c.why ?? []).find((w) => w && typeof w === "object" && typeof w.text === "string");
  const per = sidePer(c);
  const mall = tags.filter((t) => /로켓|쿠팡/.test(t));
  // '국내산찹쌀 50.8%'가 있으면 같은 뜻의 '국내산 표기'는 되풀이하지 않는다
  const marks = [...(c.labelMarks ?? []), ...(c.sellerClaims ?? []).filter((x) => !(x.startsWith("국내산") && c.labelMarks?.some((m) => /국내산|국산/.test(m))))];
  const Row = ({ k, children }: { k: string; children: React.ReactNode }) => (
    <div className="flex items-baseline justify-between gap-3 border-t border-line py-1.5">
      <dt className="shrink-0 text-xs text-ink3">{k}</dt><dd className="min-w-0 text-right text-[13px] text-ink">{children}</dd>
    </div>
  );
  return (
    <li className="row-span-6 grid min-w-0 snap-start grid-rows-subgrid gap-2 rounded-2xl border border-line bg-surface p-4">
      <div className="flex flex-wrap content-start items-center gap-1">
        <RoleBadge c={c} />
        {c.affiliate && <span className="tag bg-chip text-ink2" title={`${c.affiliateProgram ?? "제휴"} 링크 — 구매 시 일정액의 수수료를 제공받습니다`}>제휴</span>}
        <WeightNoteTag note={c.weightNote} withDetail={false} />
        <VarietyMixTag mix={c.varietyMix} />
        <span className="ml-auto"><SaveButton c={c} compact /></span>
      </div>
      <button type="button" onClick={() => openDetail(c)} className="flex items-start gap-3 text-left hover:underline">
        <Thumb c={c} />
        <span className="line-clamp-4 min-w-0 text-[15px] font-bold leading-snug">
          {c.no != null && <span className="mr-1 text-accent" aria-label={`${c.no}번`}>{CIRCLED[c.no - 1] ?? `${c.no}.`}</span>}{name}
        </span>
      </button>
      <div>
        <TotalPrice c={c} size="lg" />
        {c.seenAt && c.seenAt !== sharedSeen && <p className="text-[11px] text-ink3">{c.seenAt} 확인 가격 · 지금은 다를 수 있어요</p>}
      </div>
      <dl>
        <Row k="용량">{c.weightLabel ?? <span className="text-warn">미확인</span>}</Row>
        <Row k={per[0]}>{per[1] ? <b className="rounded-md bg-accentSoft px-1.5 py-px font-semibold tabular-nums">{per[1]}</b> : <span className="text-ink3">계산 안 함</span>}</Row>
        <Row k="배송 표시">{c.rocket ? "로켓배송" : mall.length ? mall.join(" · ") : <span className="text-ink3">로켓 표시 없음</span>}</Row>
        <Row k="판매자 표기">{marks.length ? marks.join(" · ") : <span className="text-ink3">적힌 것 없음</span>}</Row>
      </dl>
      <div>
        {why && <LeadReason w={why} />}
        {prefHit && prefHit.length > 0 && (
          <p className="mt-1.5 rounded-lg bg-warnSoft px-2.5 py-1.5 text-xs text-warn">내 보관함 설정: 상품명에 '{prefHit.join("·")}'가 있어요 — 원재료·알레르기 표시는 판매처에서 꼭 확인하세요</p>
        )}
      </div>
      <div className="space-y-2">
        {href && (
          <a href={href} target="_blank" rel={c.affiliate ? "sponsored noopener" : "noopener"}
            onClick={() => logDirectClick({ direct: c.direct, url: c.url, rank: c.rank }, sessionId)}
            className="flex items-center justify-center gap-1.5 rounded-full bg-accent px-4 py-2 text-sm font-semibold text-onAccent transition hover:opacity-90">
            판매처에서 보기 <ExternalLink size={14} aria-hidden />
          </a>
        )}
        {c.cardKey && askAbout && (
          <button type="button" onClick={() => askAbout(c)} aria-pressed={aboutKey === c.cardKey}
            className={cx("flex w-full items-center justify-center gap-1.5 rounded-full border px-3.5 py-[7px] text-sm font-semibold transition",
              aboutKey === c.cardKey ? "border-accent bg-accentSoft text-ink" : "border-line bg-surface text-ink2 hover:border-ink3 hover:text-ink")}>
            <MessageCircle size={14} aria-hidden />이 상품 질문
          </button>
        )}
        <CardMore c={c} />
      </div>
    </li>
  );
}

const SIZE_UNKNOWN = "상품명 표기로 총량을 확정하지 못해 단위 가격은 계산하지 않았어요";
const sizeUnknown = (c: Candidate) => !c.weightLabel && c.per100g == null && c.per100ml == null;

/** 용량 · 단위 가격 한 줄 — 상품명 표기 기준. 용량을 모르면 '용량 미확인' (단위 가격 계산 안 함) */
function SizeLine({ c }: { c: Candidate }) {
  if (sizeUnknown(c)) {
    // 2026-12-22: 카드마다 되풀이하던 긴 설명은 '근거 보기' 안으로 — 모른다는 사실은 칩으로 늘 보인다.
    // 역할 배지가 이미 '표시 가격 · 용량 미확인'이면 같은 말을 또 쓰지 않는다
    if (c.roleLabel?.includes("용량 확인 필요") || c.madeOf) return null;   // 케이크·키트는 크기·구성 줄이 따로 있다
    return <p><span className="tag border border-dashed border-ink3/50 text-ink2" title={SIZE_UNKNOWN}>용량 확인 필요</span></p>;
  }
  return (
    <p className="text-[13px] text-ink2">
      {c.weightLabel && <b className="font-semibold text-ink">{c.weightLabel}</b>}
      {c.weightLabel && " "}
      <UnitPrice c={c} />
      <span className="ml-1.5 text-[11px] text-ink3">상품명 표기 기준</span>
    </p>
  );
}

const CHECK_TONE: Record<string, string> = {
  "조건 충족": "bg-emerald-50 text-emerald-800", "확인 필요": "bg-amber-50 text-amber-800", "조건과 다름": "bg-rose-50 text-rose-700",
};

/** 2026-12-09 요리 준비 목록 재료 카드 — [이 상품으로] → [선택됨 ✓] (준비 목록 표시일 뿐, 바구니·주문 아님) */
function PlanPickRow({ c }: { c: Candidate }) {
  const { send, busy } = useChatActions();
  const p = c.planPick!;
  const cardKey = c.key.replace(/^k:/, "");
  const known = usePlanPick(p.ingredient);
  const selected = known === undefined ? !!p.selected : known === cardKey;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl bg-chip/60 px-2.5 py-2">
      {p.check && <span title={p.reason ? `상품명 기준 · ${p.reason}` : "상품명 기준 판정"}
        className={cx("rounded-md px-1.5 py-px text-[11.5px]", CHECK_TONE[p.check] ?? "bg-chip text-ink2")}>{p.check}</span>}
      {selected ? (
        <>
          <span className="inline-flex items-center rounded-full bg-emerald-700 px-3 py-1 text-[12.5px] font-semibold text-white"
            aria-label={`${p.ingredient} 준비 목록에 선택됨`}>선택됨 ✓</span>
          <button type="button" disabled={busy} className="text-[12px] text-ink3 underline underline-offset-2 disabled:opacity-50"
            onClick={() => { setPlanPick(p.ingredient, null); send({ message: p.cancel }, p.cancel); }}>선택 취소</button>
        </>
      ) : (
        <button type="button" disabled={busy} className="chip-btn px-3 py-1 text-[12.5px] disabled:opacity-50"
          onClick={() => { setPlanPick(p.ingredient, cardKey); send({ message: p.send }, p.send); }}>이 상품으로 선택</button>
      )}
      <span className="text-[11px] text-ink3">{p.ingredient} 준비 목록 표시 · 바구니는 준비 카드에서 담아요</span>
    </div>
  );
}

/** product_list — 후보가 1~2개이거나, 순위 비교에서 분리된 참고용 목록 */
export function ProductList({ block }: { block: ProductListBlock }) {
  // 2026-11-22 (3-B): 내 보관함 설정(기기 안에만)으로 표시·숨기기 — 순서는 그대로, 서버로 보내지 않음
  const [prefs] = usePrefs();
  const all = uniqueByTitle(block.data.items);
  const hits = new Map(all.map((it) => [it, prefHits(it.title, prefs)]));
  const items = prefs.hideAvoided ? all.filter((it) => !(hits.get(it) ?? []).length) : all;
  const hidden = all.length - items.length;
  if (!items.length) return hidden ? (
    <p className="my-3 text-xs text-ink3">내 보관함 설정으로 상품 {hidden}개를 숨겼어요 ·{" "}
      <a href="/#/me" className="underline underline-offset-2">설정에서 다시 보이게 하기</a></p>
  ) : null;
  const reference = items.every((c) => c.rankable === false);
  const { title, note, collapsed, range, plan_lead: lead, plan_note: planNote } = block.data;
  const cards = items.map((it) => <ProductCard key={`${it.key ?? it.rank}-${it.title}`} c={cardToCandidate(it)} prefHit={hits.get(it)} />);
  if (block.data.side && !collapsed && items.length > 1) {
    return (
      <section className="my-3" aria-label="나란히 비교">
        <h3 className="mb-2 text-[15px] font-bold">{items.length}개 나란히 비교</h3>
        <SideCards cards={items.map((it) => ({ c: cardToCandidate(it), prefHit: hits.get(it) }))} />
        <p className="mt-2 text-xs text-ink3">판매자 표기는 상품명에 적힌 그대로이고, 우리가 확인한 내용은 아니에요.</p>
        {hidden > 0 && (
          <p className="mt-1 text-xs text-ink3">내 보관함 설정으로 상품 {hidden}개를 숨겼어요 (순서는 그대로) ·{" "}
            <a href="/#/me" className="underline underline-offset-2">설정에서 다시 보이게 하기</a></p>
        )}
      </section>
    );
  }
  // 2026-12-09 준비 목록 재료: 추천 가능한 1개만 먼저, 나머지는 [다른 후보 N개 보기]
  const leadAt = lead ? items.findIndex((it) => it.key === lead) : -1;
  if (leadAt >= 0 && !collapsed && items.length > 1) {
    const rest = cards.filter((_, i) => i !== leadAt);
    return (
      <section className="my-3 flex flex-col gap-3">
        {title && <h3 className="text-[15px] font-bold">{title}{range && <span className="ml-1 font-normal text-ink3">{range}</span>}</h3>}
        {note && <p className="-mt-2 text-xs text-ink3">{note}</p>}
        {cards[leadAt]}
        {planNote && <p className="-mt-1 text-[11.5px] text-ink3">{planNote}</p>}
        <details className="rounded-2xl border border-line bg-surface/60 px-4 py-2">
          <summary className="cursor-pointer select-none py-1.5 text-sm font-semibold text-ink2">다른 후보 {rest.length}개 보기</summary>
          <div className="mb-2 mt-2 flex flex-col gap-3">{rest}</div>
        </details>
      </section>
    );
  }
  if (collapsed) {
    return (
      <details className="my-3 rounded-2xl border border-line bg-surface/60 px-4 py-2">
        <summary className="cursor-pointer select-none py-1.5 text-sm font-semibold text-ink2">
          {/* 2026-11-11: '냉동 상품 N개 따로 보기'처럼 제목이 이미 '보기'로 끝나면 '펼치기'를 붙이지 않는다 */}
          {/* 2026-12-08: 칸 번호 범위(⑤·⑥~⑧) — 접힌 칸 때문에 번호가 끊겨 보이지 않게 */}
          {title?.endsWith("보기") ? <>{title}{range && <span className="ml-1 font-normal text-ink3">{range}</span>}</> : `${title ?? "다른 후보"}${range ? ` (${range})` : ""} 펼치기`}
        </summary>
        {note && <p className="mb-2 text-xs text-ink3">{note}</p>}
        <div className="mb-2 mt-2 flex flex-col gap-3">{cards}</div>
        {hidden > 0 && <p className="mb-2 text-xs text-ink3">내 보관함 설정으로 상품 {hidden}개를 숨겼어요</p>}
      </details>
    );
  }
  return (
    <section className="my-3 flex flex-col gap-3">
      {/* 자세한 사유·가격 기준 안내는 서버가 notice 블록으로 함께 내려준다 */}
      {title && <h3 className="text-[15px] font-bold">{title}{range && <span className="ml-1 font-normal text-ink3">{range}</span>}</h3>}
      {note && <p className="-mt-2 text-xs text-ink3">{note}</p>}
      {reference && <p className="text-xs font-semibold text-warn">참고용 후보</p>}
      {cards}
      {hidden > 0 && (
        <p className="text-xs text-ink3">내 보관함 설정으로 상품 {hidden}개를 숨겼어요 (순서는 그대로) ·{" "}
          <a href="/#/me" className="underline underline-offset-2">설정에서 다시 보이게 하기</a></p>
      )}
    </section>
  );
}

/** 유료 소개 — 일반 추천과 분리된 별도 영역. 색·라벨·위치 모두 구분한다. */
export function SponsoredList({ block }: { block: SponsoredListBlock }) {
  const items = uniqueByTitle(block.data.items);
  if (!items.length) return null;
  return (
    <section aria-label="유료 소개" className="my-4 flex flex-col gap-3 rounded-card bg-sponsorSoft/40 p-3">
      <header className="flex flex-wrap items-baseline gap-2 px-1">
        <h3 className="text-sm font-bold text-sponsor">유료 소개</h3>
        <p className="text-xs text-ink2">{block.data.note ?? "판매처가 비용을 내고 소개하는 상품이에요. 추천 순위에 반영하지 않아요."}</p>
      </header>
      {items.map((c) => <ProductCard key={c.key} c={c} sponsored />)}
    </section>
  );
}
