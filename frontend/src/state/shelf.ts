/**
 * '내 보관함' 브라우저 저장 (2026-11-22, 창 3-B).
 * - 장보기 목록: 대화 칸과 보관함이 같은 내용을 보도록 브라우저(localStorage)에 둔다. '새 대화'를 눌러도 남는다.
 * - 설정(선호 조건·피하고 싶은 재료): **기기 안에만** — 서버로 보내는 요청에 싣지 않는다. 화면 표시·숨기기에만 쓴다(순위 불변).
 * - 대화 세션 목록: 최근 검색을 여러 대화에서 모으고 '기록 지우기' 때 서버 기록을 지우려고, 이 브라우저가 쓴 세션 값만 기억한다.
 */
import { useEffect, useState } from "react";
import type { ApiCard, Block } from "../types/blocks";

export interface BasketEntry {
  ingredient: string;
  mode: "short" | "absent";
  blocks: Block[];
  sessionId?: string | null;
  at?: string;
}

export interface Prefs {
  vegetarian: boolean;
  mild: boolean;              // 맵지 않은 것
  household: "" | "1" | "2" | "3-4" | "5+";
  avoid: string[];            // 피하고 싶은 재료 (알레르기 정보로 받지 않음)
  hideAvoided: boolean;       // 표시만 할지, 목록에서 숨길지
}

export const DEFAULT_PREFS: Prefs = { vegetarian: false, mild: false, household: "", avoid: [], hideAvoided: false };

const KEYS = { basket: "ai-food-basket", prefs: "ai-food-prefs", sessions: "ai-food-sessions",
  interests: "ai-food-interests", recoOff: "ai-food-reco-off", viewed: "ai-food-viewed", ticks: "ai-food-list-ticks" } as const;
const EVENT = "ai-food-shelf";

function read<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function write(key: string, value: unknown): void {
  try {
    if (value == null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(value));
  } catch { /* 저장소가 막히면 이번 화면에서만 */ }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: key }));
}

function useStored<T>(key: string, fallback: T): [T, (v: T | ((p: T) => T)) => void] {
  const [value, setValue] = useState<T>(() => read(key, fallback));
  useEffect(() => {
    const sync = (e: Event) => {
      const k = e instanceof StorageEvent ? e.key : (e as CustomEvent).detail;
      if (k === key || k === null) setValue(read(key, fallback));
    };
    window.addEventListener("storage", sync);
    window.addEventListener(EVENT, sync);
    return () => { window.removeEventListener("storage", sync); window.removeEventListener(EVENT, sync); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const set = (v: T | ((p: T) => T)) => {
    const next = typeof v === "function" ? (v as (p: T) => T)(read(key, fallback)) : v;
    write(key, next);
    setValue(next);
  };
  return [value, set];
}

export const useBasket = () => useStored<BasketEntry[]>(KEYS.basket, []);

/** 장보기 목록에 이미 있는 상품 key (상품 카드 key 기준). */
export function basketKeys(basket: BasketEntry[]): Set<string> {
  const out = new Set<string>();
  for (const e of basket)
    for (const b of e.blocks)
      if (b.type === "product_list") for (const c of b.data.items) if (c.key) out.add(c.key);
  return out;
}

/**
 * 2026-12-09 [선택한 상품 담기] — 기존 장보기 목록에 **덧붙이기만** 한다.
 * 덮어쓰지 않고, 이미 있는 상품은 수량을 늘리지 않고 건너뛴다(already).
 * 같은 재료 칸이 있으면 그 칸에 상품 줄을 더하고, 없으면 새 칸을 만든다.
 */
export function appendChosen(prev: BasketEntry[], picks: { ingredient: string; card: ApiCard }[], sessionId?: string | null):
  { next: BasketEntry[]; added: string[]; already: string[] } {
  const have = basketKeys(prev);
  const next = prev.map((e) => ({ ...e, blocks: [...e.blocks] }));
  const added: string[] = [], already: string[] = [];
  for (const { ingredient, card } of picks) {
    if (have.has(card.key ?? "")) { already.push(ingredient); continue; }
    const block: Block = { type: "product_list", data: { items: [card] } };
    const at = next.findIndex((e) => e.ingredient === ingredient);
    if (at >= 0) next[at].blocks.push(block);
    else next.push({ ingredient, mode: "absent", blocks: [block], sessionId: sessionId ?? null, at: new Date().toISOString() });
    have.add(card.key ?? "");
    added.push(ingredient);
  }
  return { next, added, already };
}
export const usePrefs = () => useStored<Prefs>(KEYS.prefs, DEFAULT_PREFS);

/** 이 브라우저가 쓴 대화 세션 (최근 100개, 2026-12-29 5→100 — 기억하지 못하면 손님이 지울 수 없어서). */
export function rememberSession(sid: string | null): void {
  if (!sid) return;
  const list = read<string[]>(KEYS.sessions, []);
  if (list[0] === sid) return;
  write(KEYS.sessions, [sid, ...list.filter((s) => s !== sid)].slice(0, 100));
}
/** 대화 하나를 지운 뒤 이 브라우저의 값도 지운다 — 지금 이어 쓰던 대화면 대화 화면도 비운다. */
export function dropSession(sid: string): void {
  write(KEYS.sessions, read<string[]>(KEYS.sessions, []).filter((s) => s !== sid));
  try {
    if (window.localStorage.getItem("ai-food-chat-session") !== sid) return;
    window.localStorage.removeItem("ai-food-chat-session");
    window.sessionStorage.removeItem("ai-food-chat-messages");
  } catch { /* 저장소 막힘 */ }
}

export const knownSessions = (): string[] => read<string[]>(KEYS.sessions, []);

/** 최근 관심 품목 (2026-11-23, 홈 '함께 보면 좋은 상품'의 출발점) — 이 브라우저에만, 최근 5개.
 *  홈 순위·추천 상품이나 카테고리 키워드를 누를 때 그 품목 낱말을 남긴다. 서버에는 추천을 부를 때 본문으로만 보낸다. */
export function rememberInterest(word: string | null | undefined): void {
  const w = (word || "").trim().slice(0, 20);
  if (!w) return;
  const list = read<string[]>(KEYS.interests, []);
  write(KEYS.interests, [w, ...list.filter((x) => x !== w)].slice(0, 5));
}
export const recentInterests = (): string[] => read<string[]>(KEYS.interests, []);
/** '맞춤 추천 끄기' — 켜져 있으면 출발점을 보내지 않고 일반 추천만 본다. */
export const useRecoOff = () => useStored<boolean>(KEYS.recoOff, false);

/** 최근 본 상품 (2026-11-23 사용자 채택 — 홈 '지금 순위' 위 가로 줄 · 내 보관함 칸).
 *  **이 브라우저에만**(서버로 보내지 않음 · 서버 저장 없음 — 쿠팡 약관 제5조 ③), 최대 30개(2026-12-09 10→30, 홈은 좌우로 넘기는 줄), 7일 뒤 사라짐.
 *  가격은 남기지 않는다(오래된 가격을 보여 주지 않게) — 이름·그림 주소·우리 이동 주소(/go…·/home/go…)만. */
export interface ViewedItem { key: string; title: string; image?: string | null; href: string; at: number;
  /** 2026-12-09 쿠팡 상품 번호(숫자) — 서버가 잊은 뒤에도 상세 파트너스 링크로 열기 위해 (이 브라우저에만) */
  pid?: string | null }
const VIEWED_MAX = 30;
const VIEWED_DAYS = 7;
const freshViewed = (list: ViewedItem[]) => list.filter((v) => Date.now() - v.at < VIEWED_DAYS * 86400_000).slice(0, VIEWED_MAX);

export function rememberViewed(item: { key: string; title: string; image?: string | null; href: string | null | undefined; pid?: string | null }): void {
  const title = (item.title || "").trim().slice(0, 80);
  // 우리 이동 주소만 (서버가 클릭을 기록하고 판매처로 보냄) — 외부 주소·자바스크립트 주소는 담지 않는다
  if (!item.key || !title || !item.href || !/^\/(go|home\/go|home\/hgo|trends)\//.test(item.href)) return;
  const image = item.image && /^https:\/\//.test(item.image) ? item.image : null;
  const pid = item.pid && /^\d{1,20}$/.test(String(item.pid)) ? String(item.pid) : null;
  const list = read<ViewedItem[]>(KEYS.viewed, []).filter((v) => v.key !== item.key);
  write(KEYS.viewed, freshViewed([{ key: item.key, title, image, href: item.href, at: Date.now(), pid }, ...list]));
}

export function useViewed(): [ViewedItem[], (key?: string) => void] {
  const [list, setList] = useStored<ViewedItem[]>(KEYS.viewed, []);
  const remove = (key?: string) => setList((prev) => (key ? prev.filter((v) => v.key !== key) : []));
  return [freshViewed(list), remove];
}

/** 장보기·설정·세션 목록·지금 대화 값을 지운다 — **서버 삭제가 성공한 뒤에만** 부른다(실패하면 세션 값을 남겨 다시 시도할 수 있게). */
export function clearLocalShelf(): void {
  write(KEYS.basket, null);
  write(KEYS.prefs, null);
  write(KEYS.sessions, null);
  write(KEYS.interests, null);
  write(KEYS.viewed, null);
  write(KEYS.ticks, null);
  try { window.localStorage.removeItem("ai-food-chat-session"); } catch { /* 없음 */ }
  try { window.sessionStorage.removeItem("ai-food-chat-messages"); } catch { /* 없음 — 2026-12-10 새로고침 복원용 대화 화면 */ }
}

/** 장보기 체크리스트의 산 표시 (2026-12-30) — 대화마다 {재료 이름: 표시}, 최근 대화 3개. 목록을 고쳐 새로 받아도 표시가 이어진다. 서버로 보내지 않는다. */
type Ticks = { sid: string; on: Record<string, boolean> }[];
export function useListTicks(sessionId: string | null): [Record<string, boolean>, (name: string, on: boolean) => void] {
  const sid = sessionId ?? "";
  const [all, setAll] = useStored<Ticks>(KEYS.ticks, []);
  const set = (name: string, on: boolean) => setAll((prev) => {
    const now = prev.find((t) => t.sid === sid)?.on ?? {};
    return [{ sid, on: { ...now, [name]: on } }, ...prev.filter((t) => t.sid !== sid)].slice(0, 3);
  });
  return [all.find((t) => t.sid === sid)?.on ?? {}, set];
}

const MEAT = ["소고기", "쇠고기", "한우", "돼지", "삼겹", "목살", "닭", "오리", "양고기", "육포", "햄", "소시지", "베이컨", "차돌", "갈비", "등심", "안심"];
const SPICY = ["매운", "매콤", "불닭", "청양", "고추", "마라", "핫소스", "캡사이신", "땡초"];

/** 상품명에 걸리는 설정 말 — 화면 표시용. 걸리는 것이 없으면 []. */
export function prefHits(title: string, prefs: Prefs): string[] {
  const t = (title || "").replace(/\s+/g, "");
  const hits = prefs.avoid.filter((w) => w && t.includes(w.replace(/\s+/g, "")));
  if (prefs.vegetarian) hits.push(...MEAT.filter((w) => t.includes(w)).slice(0, 1));
  if (prefs.mild) hits.push(...SPICY.filter((w) => t.includes(w)).slice(0, 1));
  return [...new Set(hits)];
}
