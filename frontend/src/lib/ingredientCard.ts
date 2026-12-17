import type { Block, IngredientActionsBlock } from "../types/blocks";

type Card = IngredientActionsBlock["data"];

/** 2026-12-16: 재료 카드의 버튼은 누른 줄을 그 자리에서 고친다 (새 말풍선 없음).
 *  보이던 재료는 그대로 두고 상태만 바꾼다 — 누른 줄이 갑자기 사라지지 않게. 뺀 재료는 아래 '뺀 재료'로, 다시 넣으면 위로. */
export function mergeCard(old: Card, next: Card): Card {
  const shown = new Set([...old.rows.map((r) => r.name), ...(old.excluded ?? []).map((x) => x.name)]);
  return {
    ...next,
    mode: old.mode, title: old.title, lead: old.lead, alts: old.alts, parked: old.parked, tip: old.tip,
    changed: null,
    rows: next.rows.filter((r) => shown.has(r.name) && r.state !== "exclude"),
    excluded: next.rows.filter((r) => r.state === "exclude").map((r) => ({ name: r.name, send: r.actions[0]?.send ?? `${r.name}도 다시 넣을래` })),
  };
}

/** 대화에 있는 같은 요리의 재료 카드를 모두 최신 기록으로 */
export function patchIngredientCards<M extends { blocks?: Block[] }>(messages: M[], next: Card): M[] {
  return messages.map((m) => {
    if (!m.blocks?.some((b) => b.type === "ingredient_actions" && b.data.dish === next.dish)) return m;
    return { ...m, blocks: m.blocks.map((b) => (b.type === "ingredient_actions" && b.data.dish === next.dish ? { ...b, data: mergeCard(b.data, next) } : b)) };
  });
}
