import type { Block } from "../types/blocks";
import { seenLabel } from "../api/adapt";
import { Markdown } from "../lib/Markdown";
import { AnswerFeedback } from "./AnswerFeedback";
import { CandidateCompare } from "./CandidateCompare";
import { ChipsRow, LatestAnswer } from "./ChipsRow";
import { CookStatus } from "./CookStatus";
import { ClarifyForm } from "./ClarifyForm";
import { CompareCta } from "./CompareCta";
import { ComparisonCard } from "./ComparisonCard";
import { ProductCompareTable } from "./ProductCompareTable";
import { ProductList, SharedSeen, SponsoredList } from "./ProductList";
import { DishImage } from "./DishImage";
import { FoodPhotos } from "./FoodPhotos";
import { PickCards, chipsAfterPicks } from "./PickCards";
import { PrepCard, PrepPick } from "./PrepPlan";
import { IngredientActions } from "./IngredientActions";
import { RecipeCard } from "./RecipeCard";
import { MediaLinks } from "./MediaLinks";
import { SearchLinks } from "./SearchLinks";
import { SeasonBar } from "./SeasonBar";
import { DirectBuyInline } from "./DirectBuy";
import { HelpCard } from "./HelpCard";
import { ShopList } from "./ShopList";
import { ShippingOptions } from "./ShippingOptions";
import { TrendList } from "./TrendList";
import { TrendPostCard } from "./TrendPost";

/** blocks 배열을 순회하며 type 별 컴포넌트를 렌더링한다. 모르는 type 은 조용히 건너뛴다. */
export function BlockRenderer({ blocks, latest = true }: { blocks: Block[]; latest?: boolean }) {
  // 2026-12-22: 한 답의 상품 가격이 모두 같은 때 확인한 값이면, 카드마다 되풀이하지 않고 첫 목록 위에 한 번
  const seen = new Set(blocks.flatMap((b) => (b.type === "product_list" ? b.data.items.map((it) => seenLabel(it.seen_at)) : [])));
  const [only] = seen;
  const shared = seen.size === 1 && only ? only : null;
  const first = blocks.findIndex((b) => b.type === "product_list");
  return (
    <LatestAnswer.Provider value={latest}>
      <SharedSeen.Provider value={shared}>
        {blocks.map((b, i) => (
          <div key={i} className="rise" style={{ animationDelay: `${Math.min(i, 6) * 40}ms` }}>
            {shared && i === first && <p className="mt-4 text-xs text-ink3">가격은 {shared} 확인 기준이에요 · 지금은 다를 수 있어요</p>}
            <BlockView block={b} prev={blocks[i - 1]} next={blocks[i + 1]} />
          </div>
        ))}
      </SharedSeen.Provider>
    </LatestAnswer.Provider>
  );
}

// 2026-12-16 가독성: 문단 사이를 줄 간격보다 넓게 — 짧은 문단 1~2개가 한눈에 나뉘어 보이게
const BODY = "space-y-2.5 text-[16.5px] leading-[1.7]";

function BlockView({ block, prev, next }: { block: Block; prev?: Block; next?: Block }) {
  switch (block.type) {
    case "text":
      if (block.data.picks) return <PickCards picks={block.data.picks} chips={next?.type === "chips" ? next : undefined} body={BODY} />;
      // 2026-12-08: 추천 위 설명은 한 줄 + '자세히' (후보 번호별 이유는 접어 둔다 — 모바일에서 길어짐)
      if (block.data.more) {
        return (
          <div className="my-2.5">
            <Markdown text={block.data.md ?? block.data.text ?? ""} className={BODY} />
            <details className="mt-1.5">
              <summary className="cursor-pointer select-none py-1 text-sm text-ink2 hover:text-ink">{block.data.more_label ?? "자세히"}</summary>
              <Markdown text={block.data.more} className="mt-1 space-y-2 border-l-2 border-line pl-3 text-[15px] leading-relaxed text-ink2" />
            </details>
          </div>
        );
      }
      if (block.data.box) {
        return <Markdown text={block.data.md ?? block.data.text ?? ""} className="my-3 rounded-2xl border border-accent/25 bg-accentSoft/40 px-4 py-3 text-[15px] leading-relaxed" />;
      }
      return <Markdown text={block.data.md ?? block.data.text ?? ""} className={`my-2.5 ${BODY}`} />;
    case "conditions":
      // 2026-12-08 사용자: 대화가 기억하는 조건을 화면에도 — 바꾸려면 말로 (버튼 없이 읽기 전용)
      return block.data.items.length ? (
        <div className="my-2 flex flex-wrap items-center gap-1.5 text-[13px]" aria-label="지금 조건">
          <span className="font-semibold text-ink2">지금 조건</span>
          {block.data.items.map((it) => (
            <span key={it} className="rounded-full border border-line bg-chip px-2.5 py-0.5 text-ink">{it}</span>
          ))}
          {block.data.hint && <span className="w-full text-xs text-ink3">{block.data.hint}</span>}
        </div>
      ) : null;
    case "season":
      return <SeasonBar block={block} />;
    case "notice":
      if (block.data.tone === "caption") return <Markdown text={block.data.md} className="-mt-0.5 mb-4 text-xs leading-relaxed text-ink3" />;
      return (
        <Markdown text={block.data.md}
          className={`my-3 rounded-xl px-3.5 py-2.5 text-[15px] leading-relaxed ${block.data.affiliate ? "border border-line bg-surface text-[15px] font-medium text-ink" : block.data.tone === "warn" ? "bg-warnSoft text-warn" : "bg-chip text-ink2"}`} />
      );
    case "verdict":
      return <Markdown text={block.data.md} className="my-4 border-l-[3px] border-accent pl-3 text-[16.5px]" />;
    case "candidate_compare":
      return <CandidateCompare block={block} />;
    case "comparison_pair":
      return <ComparisonCard block={block} />;
    case "product_list":
      return <ProductList block={block} />;
    case "product_compare":
      return <ProductCompareTable block={block} />;
    case "compare_cta":
      return <CompareCta block={block} />;
    case "sponsored_list":
      return <SponsoredList block={block} />;
    case "clarify_form":
      return <ClarifyForm block={block} />;
    case "shipping_options":
      return <ShippingOptions block={block} />;
    case "chips": {
      // 바로 위 카드와 같은 말의 버튼은 되풀이하지 않는다 (2026-12-23)
      const rest = prev?.type === "text" && prev.data.picks ? chipsAfterPicks(block, prev.data.picks) : block;
      return rest.data.items.length ? <ChipsRow block={rest} /> : null;
    }
    case "recipe_card":
      return <RecipeCard block={block} />;
    case "dish_image":
      return <DishImage block={block} />;
    case "food_photos":
      return <FoodPhotos block={block} />;
    case "media_links":
      return <MediaLinks block={block} />;
    case "search_links":
      return <SearchLinks block={block} />;
    case "direct_buy":
      return <DirectBuyInline block={block} />;
    case "trend_list":
      return <TrendList block={block} />;
    case "trend_post":
      return <TrendPostCard block={block} />;
    case "answer_feedback":
      return <AnswerFeedback block={block} />;
    case "prep_card":
      return <PrepCard block={block} />;
    case "prep_pick":
      return <PrepPick block={block} />;
    case "cook_status":
      return <CookStatus block={block} />;
    case "help_card":
      return <HelpCard block={block} />;
    case "shop_list":
      return <ShopList block={block} />;
    case "ingredient_actions":
      return <IngredientActions block={block} />;
    default:
      return null;
  }
}
