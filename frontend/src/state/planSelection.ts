/**
 * 2026-12-09 요리 준비 목록 — 재료별 '고른 상품' 화면 상태 (대화 한 화면 안에서만, 저장하지 않음).
 * 서버가 준 준비 카드(prep_card)의 chosen_key 가 기준이고, 카드 버튼을 누르면 답이 오기 전까지 먼저 바꿔 보인다.
 * '선택됨'(준비 목록 표시)과 '바구니에 담김'(장보기 목록, localStorage)은 서로 다른 상태다.
 */
import { useSyncExternalStore } from "react";

const picked = new Map<string, string | null>();   // 재료 → 고른 상품 key (null = 취소함)
const subs = new Set<() => void>();
let version = 0;

function emit() {
  version += 1;
  subs.forEach((f) => f());
}

export function setPlanPick(ingredient: string, key: string | null): void {
  if (picked.get(ingredient) === key) return;
  picked.set(ingredient, key);
  emit();
}

/** 서버 준비 카드가 알려 준 현재 선택으로 맞춘다. */
export function syncPlanPicks(items: { name: string; chosen_key?: string | null }[]): void {
  let changed = false;
  for (const it of items) {
    const k = it.chosen_key ?? null;
    if (picked.get(it.name) !== k) { picked.set(it.name, k); changed = true; }
  }
  if (changed) emit();
}

/** undefined = 이 화면에서 아직 모름(카드가 가진 값을 쓴다) */
export function usePlanPick(ingredient: string | undefined): string | null | undefined {
  useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => version);
  return ingredient && picked.has(ingredient) ? picked.get(ingredient) : undefined;
}
