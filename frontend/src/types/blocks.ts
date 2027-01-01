/**
 * 서버 주도 UI(server-driven UI) 블록 계약.
 *
 * - 기존 블록: consumer/presenter.py 가 이미 내려주는 형태 (text · notice · verdict · product_list ·
 *   comparison_pair · clarify_form · chips · shipping_options)
 * - 제안 블록: 이번 화면 흐름을 위해 추가를 제안하는 형태 (candidate_compare · sponsored_list)
 *   → 백엔드가 아직 내려주지 않으면 api/adapt.ts 가 기존 블록에서 만들어 준다.
 */

/** 2026-11-13 배송비 상태 */
export type ShippingStatus = "confirmed" | "free_label" | "fee_label" | "unknown";

export type ChipMode = "chip" | "message";

export interface ChipItem {
  label: string;
  /** 서버로 보낼 값. 없으면 label 을 그대로 보낸다. */
  value?: string;
}

/* ───────── 기존 블록 ───────── */

export interface TextBlock { type: "text"; data: { md?: string; text?: string; /** 2026-12-08: 접어 둔 자세한 설명 */ more?: string; /** 펼치기 줄의 말 (없으면 '자세히') */ more_label?: string; /** 2026-12-22: '고른 기준' 상자 */ box?: boolean; /** 2026-12-23: 종류 목록을 누르는 카드로 (app/services/chat/pick_cards.py) */ picks?: PickList } }
export interface PickList { head: string; items: { name: string; what: string; group?: string | null; /** 누르면 보낼 말 */ say: string }[]; /** 작게 보이는 안내 */ note?: string; tail?: string }
/** 2026-12-16 조리 상담: 지금 상태 한 줄 + 접어 둔 이전 기록 */
export interface CookStatusBlock { type: "cook_status"; data: { dish: string; piece: string; tags: string[]; history: { label: string; tags: string[] }[] } }
export interface NoticeBlock { type: "notice"; data: { md: string; tone?: "info" | "warn" | /** 상자 없이 작은 글씨 (2026-12-22) */ "caption"; affiliate?: boolean } }
/** 2026-12-22 제철 결론 한 줄 + 열두 달 칸 — 달은 답에 실린 제철 한 줄에서 읽은 것 */
export interface SeasonBlock { type: "season"; data: { md: string; months: number[]; now: number; in_season: boolean; /** 산지마다 때가 다른 식품의 범례 말 */ legend?: string } }
export interface VerdictBlock { type: "verdict"; data: { md: string } }
/** 네이버쇼핑 검색 링크 (2026-11-04) — 고객 편의용, 제휴 아님 · 수수료 없음. 상품이 아니라 검색 화면으로만 연결 */
export interface SearchLink { query: string; url: string; check: string }
/** 해외 직구 칸 (2026-11-27) — 상품은 담지 않음, 화면이 /api/direct/item/{key} 로 조회 */
export interface DirectBuyBlock { type: "direct_buy"; data: { key: string; label: string; status: "ok" | "caution" | "blocked"; note?: string;
  /** 이번 대화 쿠팡 후보의 100g(ml)당 중간값 — 직구 추정가와 견줄 때만 */
  domestic?: { per100: number; unit: "g" | "ml"; n: number };
  /** 같은 답의 국내 추천 후보 — 국내·직구 함께 비교 표 */
  compare?: DomesticRow[];
  /** 손님 검색어 ('버터 쿠키') — 꾸밈말을 해외 검색어에 반영 */
  term?: string;
  /** 2026-12-09 GPT 검토(모바일): 같은 대화에서 이미 보여 준 직구 목록 — 접어 두고 누를 때만 조회 */
  collapsed?: boolean;
  /** 2026-12-09 사용자: 손님이 말한 브랜드 — 해외 상점에서도 그 브랜드 상품만 (없으면 없다고 한 줄) */
  brand?: { name: string; en: string; aliases: string[] } } }
export interface DomesticRow { title: string; price: number; total_known: boolean; per100: number | null; unit: "g" | "ml" | null;
  rocket: boolean; mall?: string | null; go?: string | null }
export interface SearchLinksBlock { type: "search_links"; data: { title: string; badge?: string; links: SearchLink[]; note?: string } }

/** 2026-12-29 찾은 유튜브 영상과 블로그 글 — 제목과 주소만 (내용은 확인하지 않은 것) */
export interface MediaItem { title: string; url: string; source?: string | null; date?: string | null; thumb?: string | null }
export interface MediaLinksBlock { type: "media_links"; data: { videos: MediaItem[]; posts: MediaItem[]; more: { query: string; url: string }[]; note?: string | null } }

export interface ChipsBlock {
  type: "chips";
  /** once: 이 답에만 맞는 버튼 — 다음 말이 오면 화면에서 거둔다 (2026-12-16) */
  data: { items: (string | ChipItem)[]; mode?: ChipMode; ask?: AskRef; once?: boolean };
}
/** 2026-12-12 화면 개편 ③: AI 조리 질문 버튼의 질문 표지 — 누를 때 서버에 보내고(검증), 지난 질문 표시에 쓴다 */
export interface AskRef { qid: string; dish: string; round: string | null; question?: string; answers?: string[] }

export interface ClarifyOption {
  label: string; value: string; hint?: string;
  /** layout 'cards' (레시피 고르기): 원문 요약 한 줄 · 인분/시간 · 원문 사진 */
  desc?: string | null; meta?: string | null; image?: string | null;
  /** 외부 원문 링크 후보: 누르면 새 창으로 원문을 연다 (서버로 보내지 않음) */
  href?: string | null;
  /** 외부 원문 후보의 종류 (사진이 없을 때 아이콘): blog · cafearticle · video */
  source_kind?: string | null;
}
export interface ClarifyQuestion {
  id: string;
  label: string;
  /** 왜 묻는지 — 선택에 어떤 영향을 주는지 한 줄 (제안 필드) */
  why?: string;
  options: ClarifyOption[];
  /** 건너뛰기 허용 여부 (제안 필드, 기본 true) */
  skippable?: boolean;
}
export interface ClarifyFormBlock {
  type: "clarify_form";
  data: {
    questions?: ClarifyQuestion[];
    submit?: string;
    /** 첨부 예시 형식 호환: 질문 1개짜리 */
    title?: string;
    options?: ClarifyOption[];
    /** 제안 필드: 'sequential' 이면 한 번에 한 질문씩 보여 준다 */
    layout?: "sequential" | "stacked" | "cards";
  };
}

/** presenter.card() 가 만드는 카드 (필드 일부) */
export interface ApiCard {
  rank: number;
  /** 2026-12-04 한 답 안의 화면 순서 번호 (①②…) — '두 번째 거 살래' */
  no?: number;
  /** 2026-12-04 '필렛' 검색에서 상품명에 썰어 판다는 말이 있는 상품 — 이름 옆 '썬 회' */
  sliced?: boolean;
  mall?: string;
  pid?: string | null;
  title: string;
  image?: string | null;
  image_url?: string | null;
  price: number;
  shipping_fee?: number | null;
  total?: number | null;
  /** 2026-11-13 배송비 상태 — confirmed(주문 단계 계산)·free_label(무료 표시)·fee_label(적힌 금액)·unknown */
  shipping_status?: ShippingStatus | null;
  original_price?: number | null;
  unit_price?: number | null;
  unit_count?: number | null;
  spec?: string | null;
  reason?: string;
  reasoning?: string;
  evidence?: string[];
  unverified?: string[];
  badges?: string[];
  source?: string;
  observed?: string;
  stale?: boolean;
  url?: string | null;
  is_sample?: boolean;
  cta?: string;
  follow_up?: ChipItem[];
  rankable?: boolean;
  missing_terms?: string[];
  /* 제안 필드 (백엔드 추가 요청) */
  weight_g?: number | null;
  /** 2026-11-12: 액체 용량(ml)·100ml당 — 중량이 없을 때만 (g 와 섞지 않음) */
  volume_ml?: number | null;
  per100ml?: number | null;
  made_of?: string | null;
  delivery_terms?: string | null;
  is_sponsored?: boolean;
  /** 수수료가 발생하는 제휴 링크 (쿠팡 파트너스 등) */
  affiliate?: boolean;
  affiliate_program?: string | null;
  /** true: 서버 /go 를 거치지 않고 url 로 바로 이동 (네이버 쇼핑커넥트 발급 링크) */
  direct?: boolean;
  /** 평점·후기·도착일을 판매처 API가 제공하지 않음 → 판매처에서 확인 안내 */
  check_at_mall?: boolean;
  delivery_hint?: string | null;
  /** 식약처 품목제조보고(식품정보24) — 제조사까지 맞은 경우에만 */
  public_info?: { name: string; company: string; item_type?: string; raw: string; expiry?: string | null;
                  allergens: string[]; source: string } | null;
  detail?: ProductDetail;
  /* 2026-11-01 추천 사유 (commerce /api/chat) */
  /** 카드 고유 키 — 판매처 이동(/go/…/k/{key})·관심 상품 담기에 쓴다 */
  key?: string;
  /** 서버가 정한 판매처 이동 경로 (/go/{sid}/k/{key} · 관심 상품은 /go/s/{owner}/{key}) */
  go?: string | null;
  /** 2026-12-08: 같은 상품 페이지로 묶인 판매 항목 — 카드 안 접힌 목록 (구성은 상품명 표기 그대로, 링크는 /go/…/o/{n}) */
  page_items?: PageItem[] | null;
  /** 역할: value 가성비 · lowest 최저가 · fast 로켓배송 표시 · serving 인분에 맞춘 선택 · ample 넉넉한 양 · gift 선물용 · alt 다른 선택 */
  role?: "value" | "serving" | "lowest" | "fast" | "ample" | "gift" | "sweet" | "house" | "alt" | "exact" | null;
  role_label?: string | null;
  /** 왜 골랐는지 — basis: calc 후보끼리 계산 · mall 판매처 표시 · you 고객이 말한 조건 */
  why?: WhyLine[];
  /** 판매자가 상품명에 적은 문구 (고당도·등급·국내산 …) — 확인되지 않음, 사유·순서에 쓰지 않음 */
  seller_claims?: string[];
  label_marks?: string[];
  per100g?: number | null;
  /** 2026-11-11: 중량 옵션·증정분 안내 — 상세페이지를 열기 전에 알 수 있게 */
  weight_note?: WeightNote | null;
  /** 2026-11-11: 상품명에 품종이 2개 이상 — "여러 품종 구성 · 금실 · 킹스베리" */
  variety_mix?: VarietyMix | null;
  per_unit?: number | null;
  rocket?: boolean | null;
  free_shipping?: boolean | null;
  /** 관심 상품 비교 목록에서 온 카드 */
  saved?: boolean;
  query?: string | null;
  seen_at?: string | null;
  /** 2026-12-09 요리 준비 목록 재료 카드 — 카드 안 [이 상품으로]/[선택됨 ✓] (준비 목록 표시, 주문·바구니 아님) */
  plan_pick?: PlanPick | null;
  saved_at?: string | null;
}

export interface PageItem { label: string | null; price: number | null; current: boolean; go: string }

export type WhyBasis = "calc" | "mall" | "you" | "public" | "trend" | "note";
export interface WhyLine { text: string; basis: WhyBasis; /** 카드에 쓰는 짧은 말 (2026-12-22) — 전체는 근거 보기 안에 */ short?: string }

export interface ComparisonPair {
  pair_index: number;
  cards: ApiCard[];
  compare?: boolean;
  chips?: ChipItem[];
}
export interface ComparisonPairBlock { type: "comparison_pair"; data: { pairs: ComparisonPair[] } }
export interface ProductListBlock {
  type: "product_list";
  /** title/note: 목록 머리말 · collapsed: 처음에는 접어 둠 (예: '다른 후보 6개') */
  data: { items: ApiCard[]; compare?: boolean; /** 2026-12-22: 비교를 부탁한 답 — 나란히 보기 */ side?: boolean; title?: string; note?: string; collapsed?: boolean; /** 2026-12-08: 칸 번호 범위 (⑤ · ⑥~⑧) */ range?: string;
    /** 2026-12-09 준비 목록 재료: 먼저 보일 상품 1개(key) — 나머지는 [다른 후보 N개 보기] */
    plan_lead?: string | null; plan_note?: string | null };
}

export interface ShippingEstimate {
  agency?: string;
  total_krw?: number;
  eta_days_min?: number;
  eta_days_max?: number;
  shipping_krw?: number;
  duty_krw?: number;
  vat_krw?: number;
}
export interface ShippingOptionsBlock {
  type: "shipping_options";
  data: {
    title?: string;
    note?: string;
    options?: { id: string; label: string; desc?: string }[];
    items?: { title: string; mall?: string; estimate?: ShippingEstimate }[];
    /* 첨부 예시 형식 호환 */
    is_overseas?: boolean;
    estimated_days?: string;
    total_landed_cost?: number;
    agency?: string;
  };
}

/* ───────── 제안 블록 ───────── */

/** ③ 후보 비교 — 3개 내외 후보를 같은 기준으로 나란히 비교 */
export interface CandidateCompareBlock {
  type: "candidate_compare";
  data: {
    title?: string;
    /** 사용자가 고른 조건 요약 (예: "3~4인 · 구이용 · 이번 주 도착") */
    conditions?: string[];
    candidates: Candidate[];
  };
}

/** 유료 소개 — 일반 추천 순위와 분리해 별도 영역에 표시 */
export interface SponsoredListBlock {
  type: "sponsored_list";
  data: { note?: string; items: Candidate[] };
}

/** 레시피 카드 — 출처 레시피(원문)를 사진·재료 체크리스트·단계 카드로 보여 준다 (commerce /api/chat) */
export type RecipeSourceLevel = "source" | "source_modified" | "ai_draft" | "ai_suggestion";
export interface RecipeCardIngredient {
  id: string | null;
  name: string;
  /** 표시 분량: 원문 분량(감싼 괄호만 제거), 인분을 바꿨으면 계산한 분량 */
  amount: string;
  /** 원문 분량과, amount 가 인분 변경으로 계산된 값인지 */
  source_amount?: string;
  scaled?: boolean;
  /** 눈대중 가늠 ("500원 동전 굵기 묶음 1개") — 일반 제안, 원문 아님, 계산에 쓰지 않음 */
  gauge?: string | null;
  raw: string;
  /** 컵 분량의 mL 참고값 (기본 1컵=200mL · 원문 아님 · 보유량 계산에 쓰지 않음) */
  reference: string | null;
  /** 원문에 분량이 있는 재료인지 (없으면 '부족' 대신 '없음'으로 묻는다) */
  quantity_known?: boolean;
  /** 이 대화에서 고객이 직접 알려 준 판단 / 남은 양 (서버 기록, 추정 아님) */
  status?: RecipeStockStatus | null;
  status_label?: string | null;
  /** 충분·부족 답변을 한 때의 인분, 지금 인분과 다르면 status_stale (새 필요량의 확인 결과가 아님) */
  status_servings?: string | null;
  status_stale?: boolean;
  /** 2026-12-12 ① 재료 행: 부족량 (서버 계산) — '100g' · 'enough' · 'unknown'(단위가 달라 비교 보류) · null(모름) */
  gap?: string | null;
  /** 대화에서 뺀 재료 (준비 재료 기록과 같은 기록) */
  excluded?: boolean;
  stock?: string | null;
  /** 2027-01-01 장보기 체크리스트 (chat/recipe_shop.py): 파는 자리(null = 사지 않는 물) · 집에 있을 만한 양념 · 고를 때 볼 것 · 쓰는 순서 번호 */
  aisle?: string | null;
  pantry?: boolean;
  pick?: string | null;
  used?: number[];
}
export type RecipeStockStatus = "short" | "absent" | "enough" | "have";
export interface RecipeHero {
  src: string;
  /** source = 원문 사진, ai = AI 생성 예시 이미지 */
  kind: "source" | "ai";
  label: string | null;
}
/** 쉽게 보기 — AI가 원문을 다듬은 것 (원문 변형). 서버가 원문과 대조해 통과한 것만 내려온다 */
/** 완료 신호: source = 원문 구절(quote)에서 확인, general = 원문에 없는 일반 조리 제안 */
export interface RecipeDoneSignal { text: string; basis: "source" | "general"; quote: string | null }
/** 필요한 단계에만 붙는 보충 (항상 일반 조리 제안) */
export interface RecipeStepNote { kind: "caution" | "fix"; label: string; text: string }
export interface RecipeEasyStep {
  no: number; title: string; text: string; from: number[]; image?: string | null;
  done?: RecipeDoneSignal | null; notes?: RecipeStepNote[];
}
export interface RecipeEasyView {
  summary: string;
  /** easy-v2: feature = 요리 특징, flow = 전체 진행 한 줄 */
  overview?: { feature: string; flow: string };
  steps: RecipeEasyStep[];
  tips: RecipeTip[];
  prompt_version: string;
}
export interface RecipeTip { title: string; text: string }
export interface RecipeGeneralTips {
  /** ai = AI 제안, curated = 자체 정리한 일반 팁. 둘 다 원문 아님 */
  kind: "ai" | "curated";
  label: string;
  items: RecipeTip[];
}
export type RecipeEasyStatus = "ready" | "pending" | "unavailable";
export interface RecipeCardBlock {
  type: "recipe_card";
  data: {
    /** 2026-11-23: "shopping" = 장보기 질문 — 재료가 먼저, 만드는 순서는 접어 둠 */
    layout?: "recipe" | "shopping";
    /** 2026-12-15: 손님이 장보기·상품을 말했나 — 재료를 다 정했을 때 상품을 자동으로 찾을지 */
    shop_intent?: boolean;
    recipe_id: string;
    title: string;
    summary: string;
    image: string | null;
    source: { level: RecipeSourceLevel; label: string; name: string; ref: string; provider?: string };
    meta: string[];
    /** 인분·시간·난이도·열량의 근거. source = 원문 표기 그대로 (추정값 없음) */
    meta_basis?: "source";
    /** 원문 기준 인분 (예: "2인분"), 표기가 없으면 null */
    servings?: string | null;
    /** 원문 기준 인분, 인분을 바꿨는지 ("1인분으로 바꿔 줘") */
    servings_source?: string | null;
    servings_scaled?: boolean;
    ingredients: RecipeCardIngredient[];
    /** 재료가 있는 자리 이름, 보여 줄 순서대로 */
    aisles?: string[];
    extra_ingredients: { id: string; name: string; note: string; short?: string; status?: RecipeStockStatus | null; gauge?: string | null }[];
    steps: { no: number; text: string; image: string | null }[];
    tips: string[];
    notes: string[];
    basis: { cup_ml: string | null; chosen?: boolean };
    easy?: RecipeEasyView | null;
    easy_status?: RecipeEasyStatus;
    easy_key?: string;
    general_tips?: RecipeGeneralTips | null;
    hero?: RecipeHero | null;
    hero_status?: RecipeEasyStatus;
    /** 원문에 요리의 핵심 단계가 없을 때 (예: "원문에 굽는 단계가 없어요.") */
    source_gap?: string | null;
    /** AI 제안 레시피: 무엇을 언제 어떤 모델로 만들었는지 (원문 아님) */
    generated?: { at?: string | null; model?: string | null; servings?: string | null; ingredients: number; steps: number;
      what?: string | null;
      /** 2026-11-12: 작성 모델과 다른 회사 모델(GPT)의 교차 검토 — notes 는 고쳐 쓴 뒤에도 남은 의견 */
      review?: { by?: string | null; status: 'ok' | 'notes' | 'failed'; notes: string[] } | null } | null;
    /** AI가 보충한 단계 — 원문 아님, 검증 통과분만 */
    supplement?: RecipeSupplement | null;
    supplement_status?: RecipeEasyStatus;
    /** 고객이 부족·없음이라고 알려 준 재료 */
    shortage?: { id: string; name: string; status: RecipeStockStatus }[];
  };
}

export interface RecipeSupplement {
  needed: boolean;
  action: string;
  label: string;
  steps: { title: string; text: string }[];
}

/** GET /api/recipe/easy — 쉽게 보기 준비 상태 (읽기 전용) */
export interface RecipeEasyPoll {
  status: RecipeEasyStatus | "stale" | "unknown";
  hero_status?: RecipeEasyStatus;
  hero?: RecipeHero | null;
  easy?: RecipeEasyView;
  general_tips?: RecipeGeneralTips | null;
  supplement?: RecipeSupplement | null;
  supplement_status?: RecipeEasyStatus;
}

/** 추천 상품 비교 (2026-11-06 p35) — 방금 보여 준 후보를 같은 기준으로 한 표에 (서버가 계산, 화면은 그리기만) */
export interface ProductCompareRow {
  key: string | null;
  rank: number | null;
  title: string;
  image?: string | null;
  mall?: string | null;
  /** 판매처 이동 경로 (/go/…). 쇼핑커넥트 발급 링크(direct)는 url 그대로 */
  go?: string | null;
  url?: string | null;
  direct?: boolean;
  affiliate: boolean;
  affiliate_program?: string | null;
  total: number | null;
  shipping_included: boolean;
  free_shipping?: boolean | null;
  shipping_status?: ShippingStatus | null;   // 2026-11-13
  shipping_fee?: number | null;
  /** 제목에 적힌 포장 용량 ('1kg', '1kg×2 (총 2kg)') — 없으면 null */
  pack: string | null;
  per100g: number | null;
  /** 2026-12-08: 표시 단위 ('1kg'이면 per100g 칸에 1kg당 값을 담아 보여 준다 — 화면 안에서만) */
  per100g_unit?: "100g" | "1kg" | "100ml" | null;
  /** 2026-11-11: 포장 용량 대신 — 중량 옵션이 있어요 · 증정분이 있어요 */
  weight_note?: WeightNote | null;
  variety_mix?: VarietyMix | null;
  fit?: "fits" | "partial" | "unknown" | "bulk" | null;
  fit_text?: string | null;
  /** 손질 상태 표기 (굴: 깐굴 표기 · 껍질째 표기 · 손질 상태 미표기) */
  prep?: string | null;
  seller_claims: string[];
  /** 2026-12-07: 고기 상품 — 제품 형태(원육·시즈닝·양념육·가공 제품)·부위·원산지·등급 (상품명 표기만) */
  meat?: { form: string; cut?: string | null; origin?: string | null; grade?: string | null } | null;
}
export interface ProductCompareBlock {
  type: "product_compare";
  data: {
    title: string;
    need?: { display?: string; basis?: string } | null;
    seen_at?: string | null;
    rows: ProductCompareRow[];
    best_total?: string | null;
    best_per100g?: string | null;
    /** 2026-12-08: 3kg 이상끼리면 "1kg" — 표시만 바꾸고 값은 per100g×10 */
    per_unit?: "100g" | "1kg" | "100ml";
    notes: string[];
    extra_groups?: string[];
  };
}

/** 상품 목록 끝 비교 카드 (2026-11-09 A안) — 누르면 data.send 를 메시지로 보낸다 */
export interface CompareCtaBlock { type: "compare_cta"; data: { label: string; sub?: string; send: string; thumbs?: string[] } }

/** 2026-11-21 대화 답 피드백 — 결정 신호(판매처 이동·♡·마무리 말) 뒤 대화당 한 번 */
export interface AnswerFeedbackBlock {
  type: "answer_feedback";
  data: { question: string; ratings: Record<string, string>; reasons: Record<string, string>; note: string };
}

/** 2026-12-29 문의 도우미 카드 — 산 곳 고르기(choices) 또는 안내(md)와 이동 단추(actions). 제휴 링크는 오지 않는다 */
export interface HelpCardBlock {
  type: "help_card";
  data: { ask?: string; choices?: ChipItem[]; md?: string; actions?: { label: string; href: string; primary?: boolean }[] };
}

/** 2026-12-30 여러 요리의 장보기 체크리스트 (app/services/chat/shop_list.py) — 산 표시는 이 브라우저에만 남긴다 */
export interface ShopListItem { name: string; amount: string; /** 이 재료를 쓰는 요리 */ use: string[]; /** 전날이나 당일에 사면 좋은 것 */ fresh: boolean;
  /** 손님이 집에 있다고 말한 것 */ have: boolean; /** 상품을 찾을 때 쓸 이름 */ find: string; /** 이번에 넣은 것 */ fresh_in?: boolean }
export interface ShopListBlock { type: "shop_list"; data: { title: string; people: number; dishes: string[]; sections: { name: string; items: ShopListItem[] }[] } }

export type Block =
  | ShopListBlock
  | HelpCardBlock
  | TextBlock | NoticeBlock | SeasonBlock | VerdictBlock | ChipsBlock | ClarifyFormBlock
  | ComparisonPairBlock | ProductListBlock | ShippingOptionsBlock
  | CandidateCompareBlock | SponsoredListBlock | RecipeCardBlock | SearchLinksBlock | DirectBuyBlock | ProductCompareBlock
  | TrendListBlock | CompareCtaBlock | TrendPostBlock | AnswerFeedbackBlock | DishImageBlock | ConditionsBlock
  | PrepCardBlock | PrepPickBlock | IngredientActionsBlock | CookStatusBlock | FoodPhotosBlock | MediaLinksBlock;

/** 2026-12-10 요리에 곁들일 재료 — 재료별 행동 (버튼은 그 말을 대화로 보냄 · 상태는 손님이 말한 것만) */
export interface IngredientRow { name: string; state: "open" | "have" | "exclude" | "none" | "enough" | "short"; label: string; optional?: boolean;
  /** 2026-12-13 기준 배합 필요량 (있을 때만) */
  need?: string | null;
  actions: IngredientAct[] }
/** record: 말풍선 없이 기록만 하고 카드를 그 자리에서 고친다 · input: [양 입력] 칸 (send 의 {양} 자리에 넣음) · before: 먼저 거둘 기록 */
export interface IngredientAct { label: string; send: string; primary?: boolean; more?: boolean; record?: boolean;
  before?: string | null; input?: { example: string; unit?: string | null; options: string[] } }
export interface IngredientActionsBlock { type: "ingredient_actions"; data: { dish: string; mode?: "full" | "compact"; title: string; lead?: string | null;
  basis?: string | null;
  changed?: string | null; rows: IngredientRow[]; summary?: string | null; status: { label: string; items: string[] }[];
  /** 2026-12-16 뺀 재료 — [다시 넣기] 는 접지 않는다 */
  excluded?: { name: string; send: string }[];
  alts?: { title: string; items: string[]; note: string } | null; parked?: string | null; tip?: string | null } }

/** 2026-12-09 요리 준비 목록 5단계: 준비 카드 — 요리·기준량·재료 줄 (읽기 전용, 바꾸려면 말로) */
export interface PrepCardItem { name: string; role?: string | null; status: string; must: string[]; prefer: string[];
  need?: string | null; chosen?: string | null;
  /** [선택한 상품 담기] — 고른 상품 key·바구니에 넣을 카드 */
  chosen_key?: string | null; chosen_card?: ApiCard | null }
/** 상품 카드 안 [이 상품으로] — send/cancel 은 대화로 보내는 말 */
export interface PlanPick { ingredient: string; no: number; send: string; cancel: string; check?: string | null;
  reason?: string | null; selected?: boolean }
export interface PrepCardBlock { type: "prep_card"; data: { dish: string; basis?: string | null; items: PrepCardItem[]; hint?: string } }
/** 5단계: 보여 준 상품의 조건 판정과 [이 상품으로] — 준비 목록 표시일 뿐 주문 아님 */
export interface PrepPickRow { no: number; title: string; check?: string | null; reason?: string | null; send: string }
export interface PrepPickBlock { type: "prep_pick"; data: { ingredient: string; rows: PrepPickRow[]; note?: string | null } }

/** 2026-12-08: 대화가 기억하는 조건 — '지금 조건' 한 줄 (절임배추 10kg · 전라도식 · 마늘·액젓 있음) */
export interface ConditionsBlock {
  type: "conditions";
  data: { items: string[]; hint?: string | null };
}

/** 2026-11-28: 요리 사진 한 장 — source = 공공 레시피 사진(출처 캡션), ai = AI 생성 예시(표시) */
export interface DishImageBlock {
  type: "dish_image";
  data: { src: string; alt: string; kind: "source" | "ai"; caption?: string | null };
}

/** 2026-12-25 답에 나온 식품의 사진 — photo 는 assets/food/cheese 의 파일 이름(버섯은 "mushroom/enoki"처럼 폴더까지), 찍은 사람과 사용 조건을 함께 보여 준다 */
/** ai: 사용자가 준 AI 그림 — 찍은 사람 대신 'AI로 만든 그림'이라고 적는다 (2026-12-26) */
export interface FoodPhoto { photo: string; name: string; by?: string; license?: string; url?: string; license_url?: string | null; ai?: boolean }
export interface FoodPhotosBlock {
  type: "food_photos";
  data: { items: FoodPhoto[] };
}

/** 지금 검색이 늘어난 식품 (2026-11-06, '요즘 뜨는 식품') — 서버 급상승 리포트의 고객용 항목 */
export interface TrendEntry {
  keyword: string; status: "surging" | "new"; times: number | null; spark: number[]; cause: string | null; cause_url?: string | null; guess?: string | null; ask: string;
  /** 2026-12-24 읽기 쉬운 이름 · 무엇인지 한 줄(확인한 것만) · 같은 상품을 부르는 다른 검색어 · 행사 날짜 · 두 번째 버튼 */
  display?: string; what?: string | null; aliases?: string[]; event?: string | null; more?: { label: string; ask: string } | null;
  /** 2026-12-26 검색어에 붙은 중량('4kg') · 식품이 아닌 갈래(판매자·건강 성분·묶음·조미료·확인 중) · 놓는 자리 · 상표 이름이 가리키는 식품 */
  size?: string | null; kind?: string | null; section?: "food" | "aside"; food?: string | null;
}
export interface TrendListBlock {
  type: "trend_list";
  data: { title: string; data_until: string | null; items: TrendEntry[]; note?: string };
}

/** 트렌드 글 원문 보기 카드 (2026-11-16, 2단계 Q&A) — 게시(승인)된 글만 서버가 보낸다 */
export interface TrendPostRef {
  id: string; title: string; summary: string;
  /** 공개 페이지 주소 (/trends/…) — 옆 패널에 그대로 띄운다 */
  url: string; published: string;
  /** 제휴 상품이 있어 [광고]·대가성 문구가 붙은 글 */
  has_ad: boolean;
}
export interface TrendPostBlock { type: "trend_post"; data: TrendPostRef }

export interface ChatResponse {
  session_id: string;
  stage?: string;
  slots?: Record<string, unknown>;
  blocks: Block[];
  /** 2026-11-16: 이 답은 '부족한 재료 장보기' 칸에 담는다 (새 메시지로 붙이지 않음) */
  panel?: { ingredient: string; word?: string; mode: "short" | "absent" } | null;
  /** 2026-12-16 재료 카드의 기록 버튼을 누른 뒤의 최신 카드 — 화면의 같은 요리 카드를 그 자리에서 고친다 */
  ingredient_card?: IngredientActionsBlock["data"] | null;
  /** 2026-12-12 ① 재료 행: 열린 레시피 카드의 재료별 최신 기록 (카드가 이 답에 없을 때만) */
  recipe_rows?: { recipe_id: string | null; rows: Record<string, RecipeRowLive> } | null;
}
export interface RecipeRowLive { status: RecipeStockStatus | null; stock: string | null; gap: string | null; excluded: boolean }

/** 2027-01-01 생활 패턴 기억 (app/services/chat/habit.py) */
export type HabitKind = "meal" | "body";
export interface HabitRow { axis: "끼니" | "습관" | "준비" | "몸" | "주량"; value: string; days: number; last: string }
export interface HabitView { ok?: boolean; error?: string; enabled: boolean; version: string; kinds: HabitKind[]; rows: HabitRow[] }

export interface ChatRequest {
  session_id: string | null;
  /** 관심 상품 보관함 id (브라우저별) */
  owner?: string | null;
  message?: string;
  answers?: Record<string, string>;
  chip?: string;
  /** 2026-11-12: 화면에 지난 메시지가 없을 때(첫 화면) — 서버가 이전 레시피·되묻기 맥락을 닫는다 (보유량 기록은 유지) */
  fresh?: boolean;
  /** 2026-12-10: 보낼 때마다 만드는 요청 번호 — [다시 시도]는 같은 번호라 서버가 두 번 처리하지 않는다 (app/api/request_once.py) */
  message_id?: string;
  /** 2026-12-12: 조리 질문 버튼에서 보낸 답이면 그 질문 표지 */
  ask_ref?: { qid: string; dish: string; round: string | null };
  /** 2026-12-15: 재료 행 버튼 — 기록만, 상품을 찾지 않는다 */
  record_only?: boolean;
  /** 2026-12-17: 카드의 [이 상품 질문]으로 고른 상품 key */
  about?: string;
  /** 2026-12-21: '지금 뜨는 식품' 화면에서 물었을 때 보이던 식품 수 */
  seen_hot?: number;
  /** 2026-12-28: 첫 화면 카드를 눌러 보낸 질문 — 카드별로 누른 수만 센다 (답에는 영향 없음) */
  card?: boolean;
}

/** 2026-11-11: 상품명에 중량이 여러 개(옵션 목록)이거나 증정분이 적힌 경우 — 100g당 가격은 계산하지 않는다 */
export interface WeightNote {
  kind: "options" | "bonus" | "yield";
  label: string;     // "중량 옵션이 있어요" · "증정분이 있어요"
  detail: string;    // "2kg · 5kg · 10kg" · "3kg + 1kg 증정" · "1+1 구성"
}

/** 2026-11-11: 여러 품종을 섞어 파는 상품 */
export interface VarietyMix {
  label: string;     // "여러 품종 구성"
  detail: string;    // "금실 · 킹스베리"
}

/* ───────── 화면용 뷰 모델 ───────── */

export interface Candidate {
  rank: number;
  no?: number;
  sliced?: boolean;
  key: string;
  title: string;
  image?: string | null;
  source: string;          // 판매처 표시명
  mall?: string;
  price: number;
  shippingFee: number | null;   // null = 미확인 (0원과 다름)
  total: number | null;         // null = 배송비 미확인으로 확정 불가
  shippingStatus?: ShippingStatus | null;  // 2026-11-13: 무료 '표시'는 0원 확정이 아님
  rocket?: boolean | null;                 // 로켓배송 표시 (판매처 검색 결과)
  weightLabel?: string | null;  // "1.2kg"
  per100g?: number | null;      // 100g당 가격
  per100ml?: number | null;     // 100ml당 가격 (액체, 2026-11-12)
  madeOf?: string | null;       // 케이크·키트: 상품명에 적힌 크기·구성 (2026-12-24)
  weightNote?: WeightNote | null; // 중량 옵션·증정분 안내 (2026-11-11)
  varietyMix?: VarietyMix | null; // 여러 품종 구성 (2026-11-11)
  unitLabel?: string | null;    // "개당 약 4,635원"
  delivery?: { label: string; verified: boolean } | null;
  reasons: string[];            // 선택 이유
  evidence: string[];           // 확인된 근거
  unverified: string[];         // 확인되지 않은 조건
  badges: string[];
  observed?: string;
  stale?: boolean;
  url?: string | null;
  isSample?: boolean;
  isSponsored?: boolean;
  affiliate?: boolean;
  affiliateProgram?: string | null;
  direct?: boolean;            // 발급 링크로 바로 이동 (쇼핑커넥트)
  checkAtMall?: boolean;
  deliveryHint?: string | null;
  followUp?: ChipItem[];
  detail?: ProductDetail;
  /* 2026-11-01 */
  cardKey?: string | null;     // 서버 카드 키 (관심 상품)
  goPath?: string | null;      // 서버가 정한 판매처 이동 경로
  pid?: string | null;         // 2026-12-09 판매처 상품 번호 (쿠팡이면 최근 본 상품의 상세 파트너스 링크에 씀)
  pageItems?: PageItem[];      // 2026-12-08 같은 상품 페이지의 판매 항목 (접힌 목록)
  role?: ApiCard["role"];
  roleLabel?: string | null;
  why?: WhyLine[];
  sellerClaims?: string[];
  /** 상품명에 적힌 함량·인분 그대로 (나란히 보기에서만, 2026-12-22) */
  labelMarks?: string[];
  saved?: boolean;
  seenAt?: string | null;
  planPick?: PlanPick | null;
}

/** ④ 상품 판단 — 판매자 표기와 리뷰 근거를 분리 */
export interface SourceRef { label: string; url?: string | null }

export interface SellerFact {
  label: string;        // "등급", "원산지", "중량", "배송"
  value: string;
  source?: SourceRef;   // 판매자 상세페이지 원문
}

export interface ReviewPoint {
  text: string;                   // "고기가 부드럽다는 후기가 많아요"
  tone: "positive" | "negative" | "mixed";
  mentions?: number;              // 언급 리뷰 수
  quotes?: { text: string; source?: SourceRef }[];
}

export interface ProductDetail {
  sellerFacts: SellerFact[];
  reviews?: {
    count?: number;
    rating?: number;
    analyzed?: number;            // 요약에 사용한 리뷰 수
    points: ReviewPoint[];
    source?: SourceRef;
  } | null;
  options?: { id: string; label: string; price: number; weightLabel?: string }[];
  notes?: string[];
}

/** GET/POST /api/chat/saved — 관심 상품 · 최근 본 상품 */
export interface SavedView {
  ok?: boolean;
  error?: string;
  saved: ApiCard[];
  recent: { query: string; at: string; budget?: string | null; cards: ApiCard[]; session_id?: string }[];
  /** 2026-11-23 창 4 ③: 자동 접수된 문의 (식품 안전 신고·개인정보 요청 등) */
  tickets?: ShelfTicket[];
}

export interface ShelfTicket {
  id: string;
  label: string;
  status: "open" | "answered" | "closed";
  created_at: string;
  due_at: string;
  summary: string;
  messages: { at: string; kind: "auto" | "auto_reply" | "reply"; text: string }[];
  /** 자동 답으로 안 풀릴 때 사람에게 넘기는 단추의 말 */
  more?: string | null;
}
