import type { Block } from "../types/blocks";
import { Markdown } from "../lib/Markdown";
import { AnswerFeedback } from "./AnswerFeedback";
import { CandidateCompare } from "./CandidateCompare";
import { ChipsRow } from "./ChipsRow";
import { ClarifyForm } from "./ClarifyForm";
import { CompareCta } from "./CompareCta";
import { ComparisonCard } from "./ComparisonCard";
import { ProductCompareTable } from "./ProductCompareTable";
import { ProductList, SponsoredList } from "./ProductList";
import { DishImage } from "./DishImage";
import { PrepCard, PrepPick } from "./PrepPlan";
import { IngredientActions } from "./IngredientActions";
import { RecipeCard } from "./RecipeCard";
import { SearchLinks } from "./SearchLinks";
import { DirectBuyInline } from "./DirectBuy";
import { ShippingOptions } from "./ShippingOptions";
import { TrendList } from "./TrendList";
import { TrendPostCard } from "./TrendPost";

/** blocks 배열을 순회하며 type 별 컴포넌트를 렌더링한다. 모르는 type 은 조용히 건너뛴다. */
export function BlockRenderer({ blocks }: { blocks: Block[] }) {
  return (
    <>
      {blocks.map((b, i) => (
        <div key={i} className="rise" style={{ animationDelay: `${Math.min(i, 6) * 40}ms` }}>
          <BlockView block={b} />
        </div>
      ))}
    </>
  );
}

function BlockView({ block }: { block: Block }) {
  switch (block.type) {
    case "text":
      // 2026-12-08: 추천 위 설명은 한 줄 + '자세히' (후보 번호별 이유는 접어 둔다 — 모바일에서 길어짐)
      if (block.data.more) {
        return (
          <div className="my-1.5">
            <Markdown text={block.data.md ?? block.data.text ?? ""} className="space-y-1 text-[16.5px] leading-relaxed" />
            <details className="mt-1">
              <summary className="cursor-pointer select-none text-sm font-medium text-ink3 underline underline-offset-2">자세히</summary>
              <Markdown text={block.data.more} className="mt-1.5 space-y-1 text-[15px] leading-relaxed text-ink2" />
            </details>
          </div>
        );
      }
      return <Markdown text={block.data.md ?? block.data.text ?? ""} className="my-1.5 space-y-1 text-[16.5px] leading-relaxed" />;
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
    case "notice":
      return (
        <Markdown text={block.data.md}
          className={`my-3 rounded-xl px-3.5 py-2.5 text-[15px] leading-relaxed ${block.data.affiliate ? "border border-stone-300 bg-white text-[15px] font-medium text-ink" : block.data.tone === "warn" ? "bg-warnSoft text-warn" : "bg-chip text-ink2"}`} />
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
    case "chips":
      return <ChipsRow block={block} />;
    case "recipe_card":
      return <RecipeCard block={block} />;
    case "dish_image":
      return <DishImage block={block} />;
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
    case "ingredient_actions":
      return <IngredientActions block={block} />;
    default:
      return null;
  }
}
