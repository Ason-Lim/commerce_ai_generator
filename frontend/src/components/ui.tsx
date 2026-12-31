/** 작은 공용 조각: 썸네일 · 가격 · 근거/미확인 태그 · 출처 */
import { useState } from "react";
import type { Candidate, VarietyMix, WeightNote } from "../types/blocks";
import { cx, won } from "../lib/format";

export function Thumb({ c, size = "md" }: { c: Pick<Candidate, "image" | "title">; size?: "sm" | "md" | "lg" }) {
  const [failed, setFailed] = useState(false);
  const dim = size === "sm" ? "h-14 w-14 text-lg" : size === "lg" ? "h-28 w-28 text-3xl" : "h-20 w-20 text-2xl";
  const initial = (c.title.match(/[가-힣A-Za-z]/)?.[0] ?? "·");
  return (
    <div className={cx("grid shrink-0 place-items-center overflow-hidden rounded-2xl bg-chip font-extrabold text-ink3", dim)}>
      {c.image && !failed
        ? <img src={c.image} alt="" loading="lazy" onError={() => setFailed(true)} className="h-full w-full rounded-xl object-cover" />
        : initial}
    </div>
  );
}

/** 2026-11-13: 배송비 상태별 한 줄 — 무료 '표시'·적힌 금액은 조건부라 총액으로 합치지 않는다.
 *  2026-11-24: 큰 글씨가 이미 '상품가'이면(omitPrice) 상품가를 다시 적지 않는다 ('상품가 12,900원' 줄이 두 번 보였다) */
export function shippingLine(c: Candidate, omitPrice = false) {
  const price = omitPrice ? null : <>상품가 {won(c.price)} + </>;
  switch (c.shippingStatus) {
    case "confirmed": return <>상품가 {won(c.price)} + 배송비 {c.shippingFee ? won(c.shippingFee) : "0원"} (판매처 결제 단계에서 계산)</>;
    case "free_label": return <>{c.rocket ? "로켓배송 · " : ""}무료배송 <span className="text-ink3">(판매처 표시)</span></>;
    case "fee_label": return <>{c.rocket ? "로켓배송 · " : ""}{price}배송비 {won(c.shippingFee ?? 0)} <span className="text-ink3">(판매처 표시)</span></>;
    case "unknown": return <>{price}<b className="font-semibold text-warn">배송비 미확인</b> · 판매처에서 확인</>;
    default: return null;
  }
}

/** 총가격 = 배송비 포함. 배송비를 모르면 '확정 불가'로 보여 준다 (0원으로 가정하지 않음) */
export function TotalPrice({ c, best, size = "md" }: { c: Candidate; best?: boolean; size?: "md" | "lg" }) {
  return (
    <div>
      <div className="flex items-baseline gap-1.5">
        <span className="text-xs text-ink3">{c.total == null ? "상품가" : "총가격"}</span>
        <span className={cx("font-extrabold tabular-nums tracking-tight", size === "lg" ? "text-2xl" : "text-xl", best && "text-accent")}>
          {won(c.total ?? c.price)}
        </span>
        {best && <span className="tag bg-accentSoft text-accent">최저</span>}
      </div>
      <div className="text-xs text-ink2">
        {shippingLine(c, c.total == null) ?? (c.shippingFee == null
          ? <>{c.total == null ? null : <>상품가 {won(c.price)} + </>}<b className="font-semibold text-warn">배송비 미확인</b> · 판매처에서 확인</>
          : c.shippingFee === 0 ? <>무료배송 포함</> : <>상품가 {won(c.price)} + 배송비 {won(c.shippingFee)}</>)}
      </div>
    </div>
  );
}

/** 단위 가격 표 — 크기가 다른 상품을 견줄 때 먼저 보는 값이라 옅은 바탕으로 띄운다 (2026-12-31 Stitch 제안에서 고른 것) */
export function UnitPrice({ c }: { c: Pick<Candidate, "per100g" | "per100ml"> }) {
  const [unit, v] = c.per100g != null ? ["100g", c.per100g] : ["100ml", c.per100ml];
  if (v == null) return null;
  return <span className="inline-block whitespace-nowrap rounded-md bg-accentSoft px-1.5 py-px text-[12.5px] font-semibold tabular-nums text-ink">{unit}당 {won(v)}</span>;
}

/** 2026-11-11: 중량 옵션·증정분 안내 — 상세페이지를 열기 전에 알 수 있게 (100g당 가격은 계산하지 않음) */
export function WeightNoteTag({ note, withDetail = true }: { note?: WeightNote | null; withDetail?: boolean }) {
  if (!note) return null;
  const hint = note.kind === "options"
    ? "상품명에 중량이 여러 개 적혀 있어요. 고르는 옵션에 따라 가격이 달라 100g당 가격은 계산하지 않았어요."
    : note.kind === "yield"
      ? "원물(손질 전 생선) 무게와 손질 후 받는 양이 함께 적혀 있어요. 받는 양이 '약'이라 100g당 가격은 계산하지 않았어요."
      : "상품명에 증정분이 적혀 있어요. 증정 조건(선착순·기간 등)은 판매처에서 확인해 주세요. 100g당 가격은 계산하지 않았어요.";
  return (
    <span className="tag bg-warnSoft text-warn" title={hint}>
      {note.label}{withDetail && note.detail ? ` · ${note.detail}` : ""}
    </span>
  );
}

/** 2026-11-11: 여러 품종 구성 — 상품명에 품종이 2개 이상 */
export function VarietyMixTag({ mix }: { mix?: VarietyMix | null }) {
  if (!mix) return null;
  return (
    <span className="tag bg-chip text-ink2" title="상품명에 품종이 여러 개 적혀 있어요. 구성과 비율은 판매처에서 확인해 주세요.">
      {mix.label}{mix.detail ? ` · ${mix.detail}` : ""}
    </span>
  );
}

export function EvidenceTags({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((x) => <span key={x} className="tag bg-chip text-ink2">✓ {x}</span>)}
    </div>
  );
}

export function UnverifiedTags({ items, compact }: { items: string[]; compact?: boolean }) {
  if (!items.length) return <span className="text-xs text-ink3">확인되지 않은 조건 없음</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((x) => (
        <span key={x} className="tag bg-warnSoft text-warn" title="판매자 표기나 리뷰로 확인되지 않았어요">
          ? {x}{compact ? "" : " 미확인"}
        </span>
      ))}
    </div>
  );
}

/** 판매처 API가 평점·후기·도착일을 주지 않을 때의 안내 (경고 아님) */
export function MallCheckNote({ c }: { c: Candidate }) {
  // 2026-11-24: 근거 줄에 이미 '로켓배송 표시'가 있으면 태그를 또 달지 않는다 (같은 말이 두 번 보였다)
  const hintWord = c.deliveryHint?.replace(/\s*표시$/, "");
  const hint = c.deliveryHint && !(hintWord && (c.why ?? []).some((w) => w.text.includes(hintWord))) ? c.deliveryHint : null;
  if (!c.checkAtMall && !hint) return null;
  return (
    <p className="flex flex-wrap items-center gap-1.5 text-xs text-ink3">
      {hint && <span className="tag bg-chip text-ink2">{hint}</span>}
      {c.checkAtMall && <span>평점·후기·도착일은 {c.source} 상품 페이지에서 확인할 수 있어요</span>}
    </p>
  );
}

export function SourceMeta({ c }: { c: Candidate }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-ink3">
      <span className="inline-flex items-center gap-1.5 rounded-full bg-chip px-2.5 py-0.5 text-ink2">
        <i className={cx("inline-block h-2 w-2 rounded-full", c.mall === "naver" ? "bg-[#03c75a]" : c.mall === "coupang" ? "bg-[#e4312b]" : "bg-ink3")} />
        {c.source}
      </span>
      {c.observed && <span className={cx(c.stale && "font-semibold text-warn")}>{c.observed}{c.stale ? " · 다시 확인 필요" : ""}</span>}
      {c.isSample && <span className="tag bg-warnSoft text-warn">예시 데이터</span>}
    </div>
  );
}
