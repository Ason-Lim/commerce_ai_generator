import { useEffect, useRef, useState } from "react";
import { AlertTriangle, BookOpen, Check, CheckCircle2, ChefHat, ChevronDown, ChevronUp, Clock, Copy, Flame, Lightbulb, ListChecks, Loader2, ShoppingBasket, Wrench } from "lucide-react";
import type { RecipeCardBlock, RecipeEasyStep, RecipeRowLive, RecipeEasyView, RecipeGeneralTips, RecipeHero, RecipeStockStatus, RecipeSupplement } from "../types/blocks";
import { fetchRecipeEasy, RECIPE_ROWS_EVENT, RECIPE_SHOPPED_EVENT } from "../api/client";
import { useChatActions } from "./ChatActions";
import { cx } from "../lib/format";

/**
 * 레시피 카드 (commerce /api/chat 의 recipe_card 블록). 순서: 완성 사진 → 특징·전체 진행 → 만드는 순서 → 재료 → 부족한 재료 → 팁 → 출처 (2026-11-12 사용자 요청).
 * 2026-11-23: 장보기 질문(layout=shopping — '재료 뭐 사야 해')이면 재료 → 만드는 순서(접힘, 펼치기) → 부족한 재료 → 상품 순.
 * - 사진: 공공데이터 사진(이용 조건 확인한 출처만), 없으면 'AI 생성 예시 이미지' 표시를 단 AI 이미지.
 * - 만드는 순서(easy-v2): 번호 목록. 단계마다 할 일 + 완료 신호(원문 구절이면 '원문', 아니면 '일반 제안'),
 *   원문 신호는 원문 구절 그대로 보여 준다(바꿔 쓴 문장은 쓰지 않음, easy-v3).
 *   2026-10-30: 단계마다 '원문/일반 제안' 배지를 반복하지 않는다. 원문이 기본이고, 일반 제안에만 작은 * 를 붙여
 *   맨 아래에서 한 번 설명한다. 주의(caution)만 강조하고 '잘 안 되면'은 흐리게.
 *   필요한 단계에만 주의·잘 안 되면(항상 '일반 제안'). 서버가 원문과 대조해 순서·재료 투입·분량·숫자를 검사한 것만 온다.
 *   준비 중이거나 다듬지 못했으면 공공데이터 문장을 번호 목록으로 그대로 보여 준다. 단계를 큰 카드로 감싸지 않는다.
 * - 재료: 원문 기준 인분 + 원문 분량. 컵 용량을 원문이 정하지 않으므로 기본 표에는 mL 환산을 넣지 않는다
 *   (고객이 기준을 고른 경우에만 서버가 reference 를 보낸다).
 * - 인분·시간·난이도·열량은 원문 표기 그대로이며 그렇게 표시한다.
 * - 출처는 맨 아래에서 원문과 일반 조리 제안을 구분해 밝힌다.
 * - '부족해요'·'없어요'는 버튼이다(누르면 대화 메시지로 전송·기록). 누르지 않은 재료는 부족으로 보지 않는다.
 *   답한 뒤에는 '내 답변: 부족' 태그로 상태를 보여 준다. 남은 양만으로 부족을 정하지 않는다.
 * - 재료 행은 재료명·현재 인분 분량·'부족해요'만 (2026-10-30). '원문 분량 보기'·'눈대중으로 보기'를 켤 때만
 *   원문 분량(인분 변경 시)과 눈대중 참고를 펼친다. 눈대중은 대략적인 참고이고 계산에 쓰지 않는다.
 * - 상품 검색은 '부족한 재료 상품 보기'를 눌렀을 때만.
 * - 2027-01-01 (사용자가 준 장보기 체크리스트 화면): 재료를 파는 자리별로 묶고, 체크 = '집에 있어요'로 기록한다. 체크를 풀면 '없어요'.
 *   체크하지 않은 재료는 '살 재료 상품 보기'를 눌렀을 때만 없다고 기록하고 찾는다. 소금·간장 같은 양념과 선택 재료는 저절로 살 것에 넣지 않는다.
 */

const POLL_MS = 2500;
const POLL_MAX = 36; // 약 1분 30초 (이미지 생성은 쉽게 보기보다 오래 걸린다)

const BTN = "shrink-0 rounded-full border border-line px-2.5 py-1 text-xs text-ink2 transition hover:border-ink3 hover:text-ink disabled:opacity-40";

/** 재료 행의 상태 글자 — 체크만으로 알 수 없는 것만 적는다. 부족량은 서버가 같은 단위일 때만 계산 (gap) */
function rowPill(
  i: { gap?: string | null; status_servings?: string | null }, st: RecipeStockStatus | null | undefined, stale: boolean,
): { text: string; cls: string; title?: string } | null {
  if (stale) return { text: `${i.status_servings} 기준 답변 · 다시 확인`, cls: "bg-chip text-ink3",
    title: "인분이 바뀌어 지금 필요량 기준으로는 다시 확인이 필요해요" };
  if (st === "absent") return { text: "살 것", cls: "bg-warnSoft text-warn" };
  if (i.gap && i.gap !== "enough" && i.gap !== "unknown") return { text: `${i.gap} 부족`, cls: "bg-warnSoft text-warn" };
  if (st === "short") return { text: "부족", cls: "bg-warnSoft text-warn" };
  return null;
}

function metaIcon(m: string) {
  if (/분$|시간/.test(m)) return <Clock size={13} aria-hidden />;
  if (/kcal/i.test(m)) return <Flame size={13} aria-hidden />;
  if (/^난이도/.test(m)) return <ChefHat size={13} aria-hidden />;
  return null;
}

/** 이미지가 없거나 불러오지 못하면 영역 자체를 숨긴다 (빈 상자를 남기지 않음) */
function Photo({ src, alt, className }: { src: string | null | undefined; alt: string; className: string }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) return null;
  return <img src={src} alt={alt} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} className={className} />;
}

function Hero({ hero, title, compact }: { hero: RecipeHero; title: string; compact?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  return (
    <figure className="relative">
      <img src={hero.src} alt={hero.kind === "ai" ? `${title} AI 생성 예시 이미지` : `${title} 완성 사진`}
        referrerPolicy="no-referrer" onError={() => setFailed(true)}
        className={cx("w-full bg-chip object-cover", compact ? "h-28 sm:h-36" : "h-44 sm:h-64")} />
      {hero.kind === "ai" && hero.label && (
        <figcaption className="absolute bottom-2 left-2 rounded-full bg-black/55 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur-sm">
          {hero.label}
        </figcaption>
      )}
    </figure>
  );
}

/** "약 300mL (1컵=200mL 기준 · 참고)" → "약 300mL" (기준 설명은 재료 아래 한 번만) */
const shortRef = (r: string) => r.split(" (")[0];


/** 원문에 없는 일반 조리 제안 표시 — 반복 배지 대신 작은 * (뜻은 카드 맨 아래 한 번만 설명) */
function Suggested() {
  return (
    <sup className="ml-0.5 text-[11px] font-semibold text-ink3" title="일반 조리 제안 (원문에 없음)">
      *<span className="sr-only">일반 조리 제안</span>
    </sup>
  );
}

function EasyStep({ s, last }: { s: RecipeEasyStep; last: boolean }) {
  return (
    <li className="flex gap-3 py-3 first:pt-1 last:pb-1">
      <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-accent text-xs font-bold text-surface">{s.no}</span>
      <div className="min-w-0 flex-1 space-y-1">
        <p className="font-semibold">{s.title}</p>
        <p className="text-[15px] leading-relaxed text-ink2">{s.text}</p>
        {s.done && (
          <p className="flex gap-1.5 text-sm leading-relaxed text-ink2">
            <CheckCircle2 size={15} className="mt-[3px] shrink-0 text-accent" aria-hidden />
            <span><span className="text-ink3">{last ? "완성" : "다음으로"}</span>{" "}
              {s.done.basis === "source" ? (s.done.quote ?? s.done.text) : s.done.text}
              {s.done.basis !== "source" && <Suggested />}</span>
          </p>
        )}
        {(s.notes ?? []).map((n) => (
          n.kind === "caution" ? (
            <p key={n.text} className="flex gap-1.5 text-sm leading-relaxed text-ink">
              <AlertTriangle size={15} className="mt-[3px] shrink-0 text-warn" aria-label="주의" />
              <span>{n.text}<Suggested /></span>
            </p>
          ) : (
            <p key={n.text} className="flex gap-1.5 text-sm leading-relaxed text-ink3">
              <Wrench size={14} className="mt-[3px] shrink-0" aria-label="잘 안 되면" />
              <span>{n.text}<Suggested /></span>
            </p>
          )
        ))}
      </div>
      <Photo src={s.image} alt={`${s.title} 사진`} className="h-16 w-24 shrink-0 rounded-xl object-cover sm:h-20 sm:w-28" />
    </li>
  );
}


/** 2026-12-07 GPT 검토: 물은 상품 장보기 대상이 아니다 (불림용·반죽용 물 모두) */
/** 2026-12-07 GPT 검토: 선택 재료(딸기잼 등)는 구매 버튼 대신 '선택 · 없어도 만들 수 있어요' */
const OPTIONAL = /\(선택\)|선택\s*재료|(?:^|\s)선택(?:\s|$)|생략\s*가능|없어도|취향껏|기호에\s*따라|옵션/;
// 2026-12-10 GPT 검토(해물파전): '물(반죽용)'에 구매 버튼이 보였다 — 괄호 속 용도는 떼고 판정
/** 2026-12-15: 마지막 재료를 정한 뒤 상품을 찾기까지 기다리는 시간 — 마음을 바꿀 틈 */
const AUTO_SEARCH_MS = 1800;
const NOT_SHOPPED = /^(?:물|찬물|뜨거운물|따뜻한물|미지근한물|끓는물|얼음물|반죽용물|생수\(반죽용\))$/;
export function RecipeCard({ block }: { block: RecipeCardBlock }) {
  const d = block.data;
  const { send, record, busy } = useChatActions();
  const [easy, setEasy] = useState<RecipeEasyView | null>(d.easy ?? null);
  const [tips, setTips] = useState<RecipeGeneralTips | null>(d.general_tips ?? null);
  const [hero, setHero] = useState<RecipeHero | null>(d.hero ?? null);
  const [easyPending, setEasyPending] = useState(d.easy_status === "pending" && !d.easy);
  const [heroPending, setHeroPending] = useState(d.hero_status === "pending" && !d.hero);
  // 원문에 빠진 핵심 단계를 AI가 보충한 것 (원문 아님 표시)
  const [supp, setSupp] = useState<RecipeSupplement | null>(d.supplement ?? null);
  const [suppPending, setSuppPending] = useState(d.supplement_status === "pending" && !d.supplement);
  const pending = easyPending || heroPending || suppPending;

  // 쉽게 보기 / AI 사진이 준비 중이면 잠깐 물어본다 (서버는 새 작업을 시작하지 않음)
  useEffect(() => {
    if (!pending || !d.easy_key) return;
    const ctrl = new AbortController();
    let tries = 0;
    let timer = 0;
    const stop = () => { setEasyPending(false); setHeroPending(false); setSuppPending(false); };
    const tick = async () => {
      tries += 1;
      try {
        const r = await fetchRecipeEasy(d.recipe_id, d.easy_key!, ctrl.signal);
        let waiting = false;
        if (r.status === "ready" && r.easy) {
          setEasy(r.easy);
          if (r.general_tips) setTips(r.general_tips);
          setEasyPending(false);
        } else if (r.status === "pending") waiting = true; else setEasyPending(false);
        if (r.hero_status === "ready" && r.hero) { setHero(r.hero); setHeroPending(false); }
        else if (r.hero_status === "pending") waiting = true; else setHeroPending(false);
        if (r.supplement) { setSupp(r.supplement); setSuppPending(false); }
        else if (r.supplement_status === "pending") waiting = true; else setSuppPending(false);
        if (!waiting || tries >= POLL_MAX) { stop(); return; }
      } catch {
        if (ctrl.signal.aborted || tries >= 3) { stop(); return; }
      }
      timer = window.setTimeout(tick, POLL_MS);
    };
    timer = window.setTimeout(tick, POLL_MS);
    return () => { ctrl.abort(); clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending, d.recipe_id, d.easy_key]);

  const [aisle, setAisle] = useState<string | null>(null);   // 고른 자리 (null = 전체)
  const [copied, setCopied] = useState("");
  const [stepsOpen, setStepsOpen] = useState(false);   // 장보기 질문(layout=shopping)일 때 만드는 순서 펼침
  // 이 화면에서 '부족/없음'을 눌러 보낸 재료 (서버 응답 전에도 바로 보이게)
  const [marked, setMarked] = useState<Record<string, RecipeStockStatus>>({});
  const keyOf = (i: { id: string | null; name: string }) => i.id ?? i.name;
  const total = d.ingredients.length;
  // 2026-11-12: 만드는 순서가 먼저라 카드가 길면 재료가 첫 화면에 안 보인다 — 순서 위의 작은 바로가기로 내려간다
  const ingredientsRef = useRef<HTMLElement>(null);
  const goIngredients = () => {
    const el = ingredientsRef.current;
    if (!el) return;
    const reduce = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    el.focus({ preventScroll: true });
  };
  const statusOf = (i: { id: string | null; name: string; status?: RecipeStockStatus | null }) =>
    marked[keyOf(i)] ?? i.status ?? null;
  // 2026-12-15 사용자 화면 영상: 재료 행 버튼은 기록만 한다 (말풍선·화면 이동·상품 검색 없음, 그 행만 잠깐 '기록 중').
  // 상품은 모든 재료를 정했을 때 아래 자동 검색이 한 번 찾는다 — '선택 끝' 버튼은 두지 않는다
  const [saving, setSaving] = useState<Record<string, number>>({});
  const touched = useRef(false);
  const save = (i: { id: string | null; name: string }, status: RecipeStockStatus | null, text: string, unbasket = false) => {
    const key = keyOf(i);
    touched.current = true;
    if (status) setMarked((m) => ({ ...m, [key]: status }));
    setSaving((p) => ({ ...p, [key]: (p[key] ?? 0) + 1 }));
    void record({ message: text }, unbasket ? i.name : undefined).then((ok) => {
      setSaving((p) => { const n = { ...p }; n[key] = (n[key] ?? 1) - 1; if (n[key] <= 0) delete n[key]; return n; });
      if (!ok && status) setMarked((m) => { const n = { ...m }; delete n[key]; return n; });
    });
  };
  const markShort = (i: { id: string | null; name: string; quantity_known?: boolean }) => {
    const absent = !i.quantity_known;
    save(i, absent ? "absent" : "short", absent ? `${i.name} 없어요` : `${i.name} 부족해요`);
  };
  // 2026-12-12 ① 재료 행 (GPT 검토 반영): 모든 재료의 상태를 고칠 수 있다 — 있어요(집에 있음·양 미확인) · 충분해요 ·
  // 부족해요 · 없어요 · 양 입력. '집에 있음'과 '필요량만큼 충분'은 다르게 기록한다 (같은 재료 기록)
  const markHave = (i: { id: string | null; name: string }) => save(i, "have", `${i.name} 있어요`, true);
  const [editFor, setEditFor] = useState<string | null>(null);
  const openQty = (key: string) => { setQtyFor((k) => (k === key ? null : key)); setQty(""); setEditFor(null); };
  const markEnough = (i: { id: string | null; name: string }) => save(i, "enough", `${i.name} 충분해요`, true);
  const markAbsent = (i: { id: string | null; name: string }) => save(i, "absent", `${i.name} 없어요`);
  // 열린 카드 이후의 기록(남은 양·뺌·다시 넣기)을 덮어 쓴다 — 서버가 보낸 최신 값, 이 카드가 가장 최근 카드일 때만 의미 있음
  const [live, setLive] = useState<Record<string, RecipeRowLive>>({});
  // 2026-12-15 GPT 검토: '없어요'는 보유 상태, 상품 찾기는 행동 요청 — 손님이 장보기·상품을 말했을 때만 자동으로 찾는다
  const [intent, setIntent] = useState<boolean>(!!d.shop_intent || d.layout === "shopping");
  useEffect(() => {
    const on = (e: Event) => {
      const p = (e as CustomEvent<{ recipe_id: string | null; rows: Record<string, RecipeRowLive>; shop_intent?: boolean }>).detail;
      if (!p?.rows || p.recipe_id !== d.recipe_id) return;     // 같은 레시피 카드만 (지난 다른 요리 카드는 그대로)
      setLive(p.rows);
      if (typeof p.shop_intent === "boolean") setIntent(p.shop_intent);
      setMarked({});
    };
    window.addEventListener(RECIPE_ROWS_EVENT, on);
    return () => window.removeEventListener(RECIPE_ROWS_EVENT, on);
  }, [d.recipe_id]);
  const ings = d.ingredients.map((i) => {
    const l = live[i.name];
    return l ? { ...i, ...l, status_stale: l.status ? i.status_stale : false } : i;
  });
  const [qtyFor, setQtyFor] = useState<string | null>(null);
  const [qty, setQty] = useState("");
  const sendQty = (i: { id: string | null; name: string }) => {
    const v = qty.trim();
    if (!v) return;
    // 남은 양은 서버가 계산해 행(보유·부족)을 고친다 — 화면에선 '있음'으로 먼저 표시
    save(i, "have", `${i.name} ${v} 있어요`, true);
    setQtyFor(null);
    setQty("");
  };

  // 다른 인분일 때 한 '부족' 답변은 지금 부족으로 세지 않고 '다시 확인'으로 따로 보여 준다 (기록은 서버에 그대로)
  const staleOf = (i: { id: string | null; name: string; status_stale?: boolean }) => !!i.status_stale && !marked[keyOf(i)];
  const shortage = [
    ...ings.filter((i) => !i.excluded && ["short", "absent"].includes(statusOf(i) ?? "") && !staleOf(i)).map((i) => i.name),
    ...d.extra_ingredients.filter((e) => ["short", "absent"].includes(e.status ?? "")).map((e) => e.name),
  ];
  const recheck = ings.filter((i) => statusOf(i) === "short" && staleOf(i)).map((i) => i.name);

  // 2027-01-01 장보기 체크리스트 — 체크 = 집에 있음(충분 포함). 잰 양이 모자라면 체크하지 않은 것으로 둔다
  type Row = (typeof ings)[number];
  const isWater = (i: Row) => i.aisle === null || NOT_SHOPPED.test(i.name.replace(/\([^)]*\)/g, "").replace(/\s+/g, ""));
  const isOptional = (i: Row) => OPTIONAL.test(`${i.name} ${i.amount ?? ""} ${i.raw ?? ""}`);
  const isShort = (i: Row) => !staleOf(i) && (["short", "absent"].includes(statusOf(i) ?? "") || (!marked[keyOf(i)] && !!i.gap && !["enough", "unknown"].includes(i.gap)));
  const isOn = (i: Row) => !isShort(i) && !staleOf(i) && (!!i.stock || ["have", "enough"].includes(statusOf(i) ?? ""));
  const goods = ings.filter((i) => !i.excluded && !isWater(i));
  const haveCount = goods.filter(isOn).length;
  const toBuy = goods.filter((i) => isShort(i) || (!isOn(i) && !staleOf(i) && !i.pantry && !isOptional(i)));
  const askFirst = goods.filter((i) => !isOn(i) && !toBuy.includes(i) && !staleOf(i)).map((i) => i.name.replace(/\(선택\)/, ""));
  const buyNames = [...toBuy.map((i) => i.name), ...d.extra_ingredients.filter((e) => ["short", "absent"].includes(e.status ?? "")).map((e) => e.name)];
  /** 체크하지 않은 재료를 '없어요'로 한 번에 기록하고 상품을 찾는다 (send 는 남은 기록을 기다린 뒤 보낸다) */
  const shopAll = () => {
    const fresh = toBuy.filter((i) => !isShort(i));
    if (fresh.length) {
      setMarked((m) => ({ ...m, ...Object.fromEntries(fresh.map((i) => [keyOf(i), "absent" as RecipeStockStatus])) }));
      void record({ message: `${fresh.map((i) => i.name).join(", ")} 없어요` }).then((ok) => {
        if (!ok) setMarked((m) => { const n = { ...m }; fresh.forEach((i) => delete n[keyOf(i)]); return n; });
      });
    }
    send({ message: "부족한 재료 상품 보여줘" }, "살 재료 상품 보여줘");
  };
  const copyList = async () => {
    const left = goods.filter((i) => !isOn(i));
    const text = [`${d.title} 장보기${d.servings ? ` (${d.servings})` : ""}`,
      ...(d.aisles ?? [""]).flatMap((a) => {
        const rows = left.filter((i) => (i.aisle ?? "") === a);
        return rows.length ? ["", ...(a ? [`[${a}]`] : []), ...rows.map((i) => `- ${i.name}${i.amount ? ` ${i.amount}` : ""}`)] : [];
      })].join("\n");
    try { await navigator.clipboard.writeText(text); setCopied("체크하지 않은 재료만 복사했어요"); }
    catch { setCopied("복사하지 못했어요. 화면을 길게 눌러 복사해 주세요"); }
  };

  // 2026-12-15 사용자: '선택 끝'을 자동으로 판단해 상품을 찾는다 — 이 카드에서 재료를 고른 뒤, 장보기 대상 재료(물·선택 재료·뺀 재료 제외)가
  // 모두 정해지고 기록이 끝나면 잠깐 알려 준 뒤 한 번만 찾는다. 살 재료 목록이 바뀌었을 때만 다시 찾는다
  const undecided = ings.filter((i) => {
    if (i.excluded) return false;
    if (NOT_SHOPPED.test(i.name.replace(/\([^)]*\)/g, "").replace(/\s+/g, ""))) return false;
    if (OPTIONAL.test(`${i.name} ${i.amount ?? ""} ${i.raw ?? ""}`)) return false;
    return !i.stock && !(statusOf(i) && !staleOf(i));
  }).length;
  const allSet = touched.current && undecided === 0 && Object.keys(saving).length === 0;
  const wantKey = allSet ? [...shortage].sort().join("|") : null;
  const [autoDone, setAutoDone] = useState<string | null>(null);   // 마지막으로 찾은 살 재료 목록
  // 2026-12-23 사용자 PDF: '살 재료 상품 보기'를 누르면 그 말이 장보기 뜻으로 기록돼, 자동 찾기가 이어서 같은 상품을 또 찾았다 (답이 두 번).
  // 손님이 먼저 찾았으면 지금 살 재료 목록은 찾은 것으로 적는다. 목록이 바뀌면 예전처럼 다시 찾는다
  const [shopped, setShopped] = useState(0);
  useEffect(() => {
    const on = (e: Event) => {
      const id = (e as CustomEvent<{ recipe_id: string | null }>).detail?.recipe_id;
      if (!id || id === d.recipe_id) setShopped((n) => n + 1);
    };
    window.addEventListener(RECIPE_SHOPPED_EVENT, on);
    return () => window.removeEventListener(RECIPE_SHOPPED_EVENT, on);
  }, [d.recipe_id]);
  const shortKey = [...shortage].sort().join("|");
  useEffect(() => {
    if (shopped) setAutoDone(shortKey);     // 이 답에 실린 최신 재료 상태까지 반영된 뒤의 목록
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shopped]);
  const [held, setHeld] = useState<string | null>(null);           // '잠깐, 더 고칠게요' — 이 목록으론 찾지 않음
  const autoWaiting = intent && !!wantKey && wantKey !== autoDone && wantKey !== held && !busy;
  useEffect(() => {
    if (!autoWaiting || !wantKey) return;
    const t = window.setTimeout(() => {
      setAutoDone(wantKey);
      send({ message: "부족한 재료 상품 보여줘" }, "");   // 말풍선 없이 — 손님이 쓴 말이 아니다
    }, AUTO_SEARCH_MS);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoWaiting, wantKey]);

  const showEasy = !!easy;
  const hasGauge = d.ingredients.some((i) => i.gauge);
  // 2026-10-30: 기본 행은 재료명·현재 인분 분량·부족해요만. 원문 분량과 눈대중은 펼쳐 볼 때만 (기본 접힘)
  const hasSource = !!d.servings_scaled || d.ingredients.some((i) => i.reference) || d.notes.length > 0;
  const [showSource, setShowSource] = useState(false);
  const [showGauge, setShowGauge] = useState(false);
  const summary = showEasy && (easy!.overview?.feature || easy!.summary) ? (easy!.overview?.feature || easy!.summary) : d.summary;
  const flow = showEasy ? easy!.overview?.flow : undefined;
  const provider = d.source.provider ?? d.source.name;
  // AI 제안 레시피 (원문 아님): 분량·순서가 AI 제안임을 카드 곳곳에서 밝힌다
  const isAi = d.source.level === "ai_suggestion";
  const basisWord = isAi ? "제안" : "원문";

  // 2026-11-23 (지인 의견 · 사용자 채택): '재료 뭐 사야 해' 같은 장보기 질문이면 재료 → (만드는 순서는 접어 둠) → 재료 상품 순.
  // 만드는 법을 물으면 지금처럼 만드는 순서가 먼저 (2026-11-12 결정).
  const shoppingFirst = d.layout === "shopping";
  const stepsSection = (
    <>
        {/* 2026-11-12: 만드는 순서를 먼저, 재료·부족한 재료는 그 아래 (사용자 요청) */}
        <section aria-label="만드는 순서" className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="flex items-center gap-1.5 text-sm font-bold">
              <BookOpen size={15} aria-hidden />만드는 순서
            </h4>
            {total > 0 && (
              <button type="button" onClick={goIngredients}
                className="inline-flex items-center gap-1 text-xs font-semibold text-accent underline-offset-2 hover:underline">
                <ListChecks size={13} aria-hidden />재료 {total}개 보기
              </button>
            )}
            {easyPending && (
              <span className="flex items-center gap-1.5 text-xs text-ink3" aria-live="polite">
                <Loader2 size={14} className="animate-spin" aria-hidden />읽기 쉽게 다듬고 있어요
              </span>
            )}
          </div>
          {showEasy ? (
            <ol className="divide-y divide-line">
              {easy!.steps.map((s, k) => <EasyStep key={s.no} s={s} last={k === easy!.steps.length - 1} />)}
            </ol>
          ) : (
            <ol className="divide-y divide-line">
              {d.steps.map((s) => (
                <li key={s.no} className="flex gap-3 py-3 first:pt-1 last:pb-1">
                  <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-accent text-xs font-bold text-surface">{s.no}</span>
                  <p className="min-w-0 flex-1 text-[15px] leading-relaxed">{s.text}</p>
                  <Photo src={s.image} alt={`${s.no}단계 사진`} className="h-16 w-24 shrink-0 rounded-xl object-cover sm:h-20 sm:w-28" />
                </li>
              ))}
            </ol>
          )}
        </section>

        {d.source_gap && (
          <section aria-label="원문에 없는 단계" className="rounded-2xl border border-dashed border-line px-4 py-3">
            <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
              <AlertTriangle size={15} className="text-warn" aria-hidden />{d.source_gap}
              {supp && <span className="tag bg-reviewSoft text-review">{supp.label}</span>}
            </p>
            {supp ? (
              <>
                <p className="mt-1 text-xs leading-relaxed text-ink3">원문 단계 다음에 이어질 내용을 AI가 일반 조리 제안으로 보충했어요. 원문에는 없는 내용이에요.</p>
                <ol className="mt-1 divide-y divide-line">
                  {supp.steps.map((st, k) => (
                    <li key={st.title} className="flex gap-3 py-3 last:pb-1">
                      <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full border border-review text-xs font-bold text-review">{d.steps.length + k + 1}</span>
                      <p className="min-w-0 flex-1 text-[15px] leading-relaxed"><b className="font-semibold">{st.title}</b> — {st.text}</p>
                    </li>
                  ))}
                </ol>
              </>
            ) : suppPending ? (
              <p className="mt-1 flex items-center gap-1.5 text-xs text-ink3" aria-live="polite">
                <Loader2 size={14} className="animate-spin" aria-hidden />빠진 단계를 일반 조리 제안으로 보충하고 있어요
              </p>
            ) : (
              <p className="mt-1 text-xs leading-relaxed text-ink3">이 단계는 원문에 없어 안내하지 못했어요. 비슷한 다른 원문 레시피도 살펴보세요.</p>
            )}
          </section>
        )}

    </>
  );
  const aisles = d.aisles ?? [];
  const groups = [
    ...(aisles.length ? aisles.map((a) => ({ name: a, rows: ings.filter((i) => i.aisle === a) })) : [{ name: "", rows: ings.filter((i) => !isWater(i)) }]),
    { name: "사지 않아도 되는 것", rows: ings.filter(isWater) },
  ].filter((g) => g.rows.length);
  const renderRow = (i: Row) => {
    const key = keyOf(i);
    const st = statusOf(i);
    const out = !!i.excluded;
    const water = isWater(i);
    const on = isOn(i);
    const pill = out || water ? null : rowPill(marked[key] ? { ...i, gap: null } : i, st, staleOf(i));
    const editing = editFor === key;
    const steps = i.used?.length ? `${i.used.join("·")}번 순서에 써요` : "";
    const sub = out ? "이번 요리에서 뺐어요" : on ? (i.stock ? `집에 ${i.stock} 있음` : st === "enough" ? "충분히 있음" : "집에 있음")
      : [i.stock && `집에 ${i.stock} 있음`, i.pick || steps].filter(Boolean).join(" · ");
    const label = (
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
          <span className={cx("text-[15.5px]", on || out ? "text-ink3 line-through" : "font-semibold")}>{i.name}</span>
          {i.amount && <span className={cx("text-[14.5px]", on || out ? "text-ink3" : "text-ink2")}>{i.amount}</span>}
          {pill && <span className={cx("tag", pill.cls)} title={pill.title}>{pill.text}</span>}
          {!!saving[key] && <Loader2 size={13} className="animate-spin text-ink3" role="status" aria-label="기록 중" />}
        </span>
        {sub && <span className="mt-0.5 block text-[13px] leading-snug text-ink3">{sub}</span>}
        {showSource && !out && i.reference && <span className="block text-xs text-ink3" title={i.reference}>{shortRef(i.reference)}</span>}
        {showSource && !out && i.scaled && i.source_amount && <span className="block text-xs text-ink3">{basisWord} {i.source_amount}</span>}
        {showGauge && i.gauge && <span className="mt-0.5 block text-xs leading-snug text-ink3">{i.gauge}</span>}
      </span>
    );
    return (
      <li key={key} className="flex flex-wrap items-center gap-x-1">
        {out || water ? <span className="flex min-h-11 min-w-0 flex-1 items-center py-1.5 pl-8">{label}</span> : (
          <button type="button" role="checkbox" aria-checked={on} aria-label={`${i.name} 집에 있어요`} disabled={busy}
            onClick={() => (on ? markAbsent(i) : markHave(i))}
            className="flex min-h-11 min-w-0 flex-1 items-center gap-3 py-1.5 text-left">
            <span className={cx("grid h-5 w-5 shrink-0 place-items-center rounded-full border",
              on ? "border-accent bg-accent text-surface" : "border-ink3 bg-surface")}>
              {on && <Check size={13} strokeWidth={3} aria-hidden />}
            </span>
            {label}
          </button>
        )}
        {out ? (
          <button type="button" disabled={busy} onClick={() => send({ message: `${i.name} 다시 넣을래` }, `${i.name} 다시 넣을래`)}
            aria-label={`${i.name} 다시 넣기`} className={BTN}>다시 넣기</button>
        ) : !water && (
          <>
            {!on && <button type="button" disabled={busy} aria-label={`${i.name} 상품 보기`}
              onClick={() => send({ message: `${i.name} 상품 보여줘` }, `${i.name} 상품 보여줘`)}
              className="min-h-9 shrink-0 px-1.5 text-[13px] font-semibold text-accent hover:underline disabled:opacity-40">상품 보기</button>}
            <button type="button" disabled={busy} aria-expanded={editing} aria-label={`${i.name} 상태 수정`}
              onClick={() => { setEditFor(editing ? null : key); setQtyFor(null); }}
              className="min-h-9 shrink-0 px-1.5 text-[13px] text-ink3 hover:text-ink hover:underline disabled:opacity-40">수정</button>
          </>
        )}
        {editing && (
          <div className="flex w-full flex-wrap items-center gap-1 pb-2.5 pl-8">
            {i.quantity_known && <button type="button" disabled={busy} onClick={() => { markEnough(i); setEditFor(null); }} className={BTN}>충분해요</button>}
            {i.quantity_known && <button type="button" disabled={busy} onClick={() => { markShort(i); setEditFor(null); }} className={BTN}>부족해요</button>}
            <button type="button" disabled={busy} onClick={() => { markAbsent(i); setEditFor(null); }} className={BTN}>없어요</button>
            <button type="button" disabled={busy} onClick={() => openQty(key)} className={BTN}>남은 양 입력</button>
          </div>
        )}
        {qtyFor === key && (
          <form className="flex w-full items-center gap-2 pb-2.5 pl-8" onSubmit={(e) => { e.preventDefault(); sendQty(i); }}>
            <input autoFocus value={qty} onChange={(e) => setQty(e.target.value)} placeholder={i.amount ? `예: ${i.amount}` : "예: 200g"}
              aria-label={`${i.name} 남은 양`} className="w-32 rounded-lg border border-line bg-surface px-2.5 py-1 text-sm outline-none focus:border-ink3" />
            <span className="text-xs text-ink2">있어요</span>
            <button type="submit" disabled={busy || !qty.trim()} className="rounded-full bg-accent px-3 py-1 text-xs font-semibold text-onAccent disabled:opacity-30">알려 주기</button>
          </form>
        )}
      </li>
    );
  };
  const ingredientsSection = (
        <section ref={ingredientsRef} tabIndex={-1} aria-label="재료" className="scroll-mt-24 rounded-2xl border border-line outline-none">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 pt-3">
            <h4 className="flex flex-wrap items-center gap-x-1.5 text-base font-bold">
              <ListChecks size={16} className="shrink-0" aria-hidden />재료 장보기 체크리스트
              <span className="text-[13px] font-normal text-ink3">{d.servings ? `${d.servings} 기준` : `${basisWord} 분량`}{isAi && d.servings && " · AI 제안 분량"}</span>
            </h4>
            <span className="text-[13px] text-ink2" role="status">{goods.length}가지 중 {haveCount}가지 있음</span>
            <button type="button" onClick={copyList} className="chip-btn ml-auto gap-1.5 px-3 py-1 text-[13px]">
              <Copy size={13} aria-hidden />목록 복사
            </button>
          </div>
          <p className="px-4 pt-1 text-[13px] leading-relaxed text-ink2" role={copied ? "status" : undefined}>{copied || "집에 있는 재료에 체크해 주세요. 체크하지 않은 것이 살 재료예요."}</p>
          {aisles.length > 1 && (
            <div role="group" aria-label="재료 갈래" className="flex gap-1.5 overflow-x-auto px-4 pb-1 pt-2.5 [scrollbar-width:none] sm:flex-wrap">
              {[null, ...aisles].map((a) => (
                <button key={a ?? "전체"} type="button" aria-pressed={aisle === a} onClick={() => setAisle(a)}
                  className={cx("shrink-0 whitespace-nowrap rounded-full border px-3 py-1.5 text-[13px] transition",
                    aisle === a ? "border-accent bg-accentSoft font-semibold text-accent" : "border-line bg-surface text-ink2 hover:border-ink3")}>
                  {a ?? "전체"}
                </button>
              ))}
            </div>
          )}
          {(hasSource || hasGauge) && (
            <div className="flex flex-wrap items-center gap-1.5 px-4 pt-2">
              {hasSource && (
                <button type="button" aria-pressed={showSource} onClick={() => setShowSource((v) => !v)}
                  className={cx("rounded-full border px-2.5 py-0.5 text-xs transition", showSource ? "border-ink3 bg-chip text-ink" : "border-line text-ink3 hover:text-ink2")}>
                  {basisWord} 분량 보기
                </button>
              )}
              {hasGauge && (
                <button type="button" aria-pressed={showGauge} onClick={() => setShowGauge((v) => !v)}
                  className={cx("rounded-full border px-2.5 py-0.5 text-xs transition", showGauge ? "border-ink3 bg-chip text-ink" : "border-line text-ink3 hover:text-ink2")}>
                  눈대중으로 보기
                </button>
              )}
              {showSource && d.servings_scaled && <span className="text-[11px] text-ink3">{basisWord} {d.servings_source}에서 계산했어요</span>}
              {showGauge && <span className="text-[11px] text-ink3">눈대중은 대략적인 참고예요 · 남은 양·부족 계산에는 쓰지 않아요</span>}
            </div>
          )}
          {groups.filter((g) => !aisle || g.name === aisle).map((g) => (
            <div key={g.name || "재료"} role="group" aria-label={g.name || "재료"} className="border-b border-line px-4 pb-1.5 pt-3 last:border-b-0">
              {g.name && <h5 className="text-[13px] font-semibold text-ink2">{g.name}</h5>}
              <ul>{g.rows.map(renderRow)}</ul>
            </div>
          ))}
          {d.extra_ingredients.length > 0 && (
            <p className="border-t border-line px-4 py-2.5 text-xs text-ink2">
              <b className="font-semibold">조리 과정에만 나와요</b>{" "}
              {d.extra_ingredients.map((e) => `${e.name}(${e.short ?? e.note})`).join(", ")}
            </p>
          )}
          {showSource && d.notes.map((n) => (
            <p key={n} className="border-t border-line px-4 py-2 text-xs leading-relaxed text-ink3">{n}</p>
          ))}
        </section>
  );

  return (
    <article className="card my-3 overflow-hidden" aria-label={`${d.title} 레시피`}>
      {hero ? (
        <Hero hero={hero} title={d.title} compact={shoppingFirst} />
      ) : heroPending ? (
        <div className="grid h-44 w-full animate-pulse place-items-center bg-chip text-ink3 sm:h-64">
          <span className="flex items-center gap-1.5 text-xs"><Loader2 size={14} className="animate-spin" aria-hidden />완성 사진을 준비하고 있어요</span>
        </div>
      ) : null}

      <div className="space-y-4 p-4 sm:p-5">
        <header className="flex items-start gap-4">
          {!hero && !heroPending && (
            <div className="grid h-16 w-16 shrink-0 place-items-center rounded-2xl bg-accentSoft text-accent sm:h-20 sm:w-20" aria-hidden>
              <ChefHat size={30} strokeWidth={1.6} />
            </div>
          )}
          <div className="min-w-0 flex-1 space-y-2">
            {isAi && <span className="tag bg-reviewSoft text-review">{d.source.label}</span>}
            <h3 className="text-xl font-bold leading-snug tracking-tight sm:text-2xl">{d.title}</h3>
            {summary && <p className="text-[15px] leading-relaxed text-ink2">{summary}</p>}
            {flow && <p className="text-sm leading-relaxed text-ink2"><b className="font-semibold text-ink">전체 진행</b> {flow}</p>}
            {d.meta.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {/* 2027-01-01: 30인분으로 바꿨는데 맨 위에 '2인분'이 그대로 보였다 — 바꾼 인원을 적고 원래 기준은 옆에 */}
                {d.meta.map((m) => (
                  <span key={m} className="tag bg-chip text-ink2">{metaIcon(m)}{d.servings_scaled && m === d.servings_source ? d.servings : m}</span>
                ))}
                <span className="text-[11px] text-ink3">{d.servings_scaled ? `${basisWord} ${d.servings_source}에서 계산` : `${basisWord} 표기`}</span>
              </div>
            )}
          </div>
        </header>

        {shoppingFirst ? (
          <>
            {ingredientsSection}
            <section aria-label="만드는 순서 펼치기" className="rounded-2xl border border-line">
              <button type="button" aria-expanded={stepsOpen} onClick={() => setStepsOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-sm font-bold">
                <span className="flex items-center gap-1.5"><BookOpen size={15} aria-hidden />만드는 순서 {d.steps.length > 0 && <span className="font-normal text-ink3">{d.steps.length}단계</span>}</span>
                <span className="flex items-center gap-1 text-xs font-semibold text-accent">{stepsOpen ? <>접기 <ChevronUp size={14} aria-hidden /></> : <>펼치기 <ChevronDown size={14} aria-hidden /></>}</span>
              </button>
              {stepsOpen && <div className="space-y-2.5 border-t border-line px-4 py-3">{stepsSection}</div>}
            </section>
          </>
        ) : (
          <>
            {stepsSection}
            {ingredientsSection}
          </>
        )}

        <section aria-label="살 재료" className={cx("rounded-2xl px-4 py-3", buyNames.length ? "bg-warnSoft/50" : "bg-chip/50")}>
          <h4 className="flex items-center gap-1.5 text-sm font-bold">
            <ShoppingBasket size={15} aria-hidden />살 재료{buyNames.length > 0 && <span className="text-warn">{buyNames.length}</span>}
          </h4>
          {buyNames.length > 0 ? (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {buyNames.map((n) => <span key={n} className="tag bg-surface text-ink">{n}</span>)}
              {!autoWaiting && !(wantKey && wantKey === autoDone) && <button type="button" disabled={busy} onClick={shopAll}
                className="ml-auto rounded-full bg-accent px-3.5 py-1.5 text-sm font-semibold text-onAccent transition hover:opacity-90 disabled:opacity-30">
                살 재료 상품 보기
              </button>}
            </div>
          ) : <p className="mt-1 text-[13px] leading-relaxed text-ink2">{askFirst.length || recheck.length ? "꼭 사야 할 재료는 없어요." : "살 재료가 없어요. 있다고 하신 재료는 양이 넉넉한지 한 번 봐 주세요."}</p>}
          {askFirst.length > 0 && (
            <p className="mt-1.5 text-[13px] leading-relaxed text-ink2">{askFirst.join(", ")} — 집에 있는지 먼저 봐 주세요. 없으면 그 줄의 '상품 보기'를 눌러 주세요.</p>
          )}
          {recheck.length > 0 && (
            <p className="mt-1.5 text-[13px] leading-relaxed text-ink2">
              다시 확인: {recheck.join(", ")} — 다른 인분일 때 '부족'이라고 하셨어요. 지금 인분에서도 모자라면 '수정'에서 골라 주세요.
            </p>
          )}
          {autoWaiting && (
            <p className="mt-1.5 flex flex-wrap items-center gap-x-2 text-[13px] leading-relaxed text-ink2" role="status">
              <Loader2 size={12} className="animate-spin" aria-hidden />
              모든 재료를 확인했어요. 살 재료 상품을 찾을게요.
              <button type="button" onClick={() => setHeld(wantKey)} className="underline underline-offset-2 hover:text-ink">잠깐, 더 고칠게요</button>
            </p>
          )}
          {!!wantKey && wantKey === autoDone && (
            <p className="mt-1.5 text-[13px] leading-relaxed text-ink2">상품은 아래 답에서 볼 수 있어요. 체크를 바꾸면 다시 찾을 수 있어요.</p>
          )}
        </section>

        {d.tips.length > 0 && (
          <section aria-label="레시피 팁" className="rounded-2xl bg-accentSoft/50 px-4 py-3">
            <h4 className="mb-1 flex items-center gap-1.5 text-sm font-bold text-accent"><Lightbulb size={15} aria-hidden />레시피 팁</h4>
            <ul className="space-y-1 text-sm leading-relaxed text-ink2">
              {d.tips.map((t) => <li key={t}>{t}</li>)}
            </ul>
          </section>
        )}

        {tips && tips.items.length > 0 && (
          <section aria-label="맛있게 만드는 팁" className="rounded-2xl border border-line px-4 py-3">
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <h4 className="flex items-center gap-1.5 text-sm font-bold"><Lightbulb size={15} aria-hidden />맛있게 만드는 팁</h4>
              <span className={cx("tag", tips.kind === "ai" ? "bg-reviewSoft text-review" : "bg-chip text-ink3")}>{tips.label}</span>
            </div>
            <ul className="space-y-1.5 text-sm leading-relaxed text-ink2">
              {tips.items.map((t) => (
                <li key={t.title}><b className="font-semibold text-ink">{t.title}</b> — {t.text}</li>
              ))}
            </ul>
          </section>
        )}

        <footer className="text-xs leading-relaxed text-ink3">
          {isAi ? (
            <p>
              AI가 일반 조리 지식으로 만든 제안 레시피예요. 특정 블로그·유명인의 레시피를 재현한 것이 아니며, 재료 분량·조리 시간은 검증하지 않았어요.
              외부 원문의 분량을 옮긴 것이 아니에요.
              {d.generated && ` AI 생성: ${[d.generated.servings && `${d.generated.servings} 기준`, `재료 ${d.generated.ingredients}개`,
                `${d.generated.steps}단계`, d.generated.at].filter(Boolean).join(" · ")}.`}
              {/* 2026-12-11 GPT 검토: '이견 없음'이 실제 조리 검증으로 읽히지 않게 */}
              {d.generated?.review?.status === 'ok' && ' 재료·분량·순서가 서로 맞는지 다른 AI로 검토했어요(실제로 만들어 본 것은 아니에요).'}
              {d.generated?.review?.status === 'failed' && ' 다른 AI의 검토는 이번에 되지 않았어요.'}
              {hero?.kind === "ai" && " 맨 위 사진은 AI가 만든 예시 이미지예요. 실제 결과와 다를 수 있어요."}
            </p>
          ) : null}
          {isAi && d.generated?.review?.status === 'notes' && d.generated.review.notes.length > 0 ? (
            <div className="mt-1">
              <p className="font-semibold text-ink2">검토 AI 의견 (한 번 고쳐 쓴 뒤에도 남은 의견)</p>
              <ul className="list-disc pl-4">
                {d.generated.review.notes.map(n => <li key={n}>{n}</li>)}
              </ul>
            </div>
          ) : null}
          {isAi ? null : (
          <p>
            출처: {provider} 「{d.title}」 공공데이터.
            {showEasy || supp
              ? " 재료·분량·시간·열량은 원문 그대로이고, 조리 설명은 원문을 참조해 정리한 것으로 원문 그대로가 아니에요."
              : " 재료·분량·조리 순서·시간·열량은 원문 그대로예요."}
            {showEasy ? " 조리 설명은 AI가 원문을 읽기 쉽게 다듬었고, * 표시는 원문에 없는 일반 조리 제안이에요." : ""}
            {supp ? ` '${supp.action}' 단계(${d.steps.length + 1}단계~)는 원문에 없어 AI가 보충한 일반 조리 제안이에요.` : ""}
            {hero?.kind === "ai" && " 맨 위 사진은 AI가 만든 예시 이미지예요."}
          </p>
          )}
        </footer>
      </div>
    </article>
  );
}
