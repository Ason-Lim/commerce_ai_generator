/**
 * 기다리는 동안 보일 안내 (2026-11-12) — "조건을 살펴보고 있어요…" 한 줄만 있어 레시피를 만드는 30초 남짓 동안
 * 멈춘 것처럼 보였다. 질문 종류에 따라 지금 무엇을 하는지 단계별로 바꿔 보이고, 기다릴 수 있는 시간도 종류별로 둔다.
 * 서버 진행 상황을 받아 오는 것이 아니라 보통 걸리는 시간에 맞춘 안내라, 문구는 "~하고 있어요" 수준으로만 쓴다.
 */
export type BusyKind = "recipe" | "menu" | "shopping" | "research";

export interface BusyStage { after: number; text: string }

const RECIPE_RE = /만드는\s*법|만드는\s*방법|레시피|만들기|만들어|요리\s*방법|요리법|조리법|조리\s*방법|끓이는\s*법|볶는\s*법/;
const QUICK_RECIPE_RE = /레시피\s*후보\s*비교|다른\s*레시피|공공\s*레시피\s*보기/;   // 저장된 결과만 보여 줘 빠르다
const MENU_RE = /메뉴|식단|한\s*상|뭐\s*(?:해|만들어)\s*먹|뭘\s*(?:해|만들)/;
// 2026-11-23: "가을 능이버섯으로 닭백숙 하려면 재료 뭐 사야 해?" — 장보기 말투지만 서버는 레시피를 새로 만든다(30초 넘게 걸림).
// 쇼핑(30초)으로 기다리다 '응답 시간이 초과됐어요'가 나왔다 → 요리 이름 + '하려면·만들려면…'은 레시피 기다리기로.
const DISH_SHOP_RE = /(?:하|만들|끓이|담그|볶|굽|부치|무치|쑤|삶|찌|해\s*먹으)려면/;

// 2026-12-08 사용자 PDF: '전라도식 김장 김치 속재료' — 지역식 김치는 블로그·유튜브 레시피 후보 조사 + AI 검토가 붙어
// 30초(쇼핑)를 넘겨 '응답 시간이 초과됐어요'가 나왔다 → 따로 기다리고, 무엇을 하는지 단계로 보인다.
const RESEARCH_RE = /(?:전라|전남|전북|남도|호남|경상|경남|경북|영남|충청|충남|충북|강원|제주|서울|경기|이북|평안|함경|황해)\S*\s*\S*(?:김치|김장)/;

// 2026-12-16 사용자 화면: '삶은 문어 무국' — 요리 이름만 말해도 서버는 레시피를 새로 만든다(52초). 쇼핑(30초)으로 보고 먼저 멈췄다.
const DISH_NAME_RE = /^(?!.*(?:추천|가격|최저가|시세|비교|주문|구매|사고|밀키트|간편식|상품|제품|세트|[0-9]\s*원))(?!.*(?:한국|중국|미국|영국|태국|외국|천국)$).{1,18}(?:국|탕|찌개|전골|조림|볶음|무침|찜|덮밥|비빔밥|볶음밥|국밥|죽|수제비|칼국수|잡채|겉절이|장아찌|파스타|리조또)$/;

export function busyKind(text: string | undefined | null): BusyKind {
  const t = (text ?? "").trim();
  if (RESEARCH_RE.test(t)) return "research";
  if (MENU_RE.test(t)) return "menu";
  if (RECIPE_RE.test(t) && !QUICK_RECIPE_RE.test(t)) return "recipe";
  if (DISH_SHOP_RE.test(t) || DISH_NAME_RE.test(t)) return "recipe";
  return "shopping";
}

export const BUSY_STAGES: Record<BusyKind, BusyStage[]> = {
  recipe: [
    { after: 0, text: "레시피를 만들고 있어요" },
    { after: 6, text: "다른 AI가 분량·익힘·순서를 검토하고 있어요" },
    { after: 16, text: "처음 찾는 요리는 새로 만들어서 30초쯤 걸릴 수 있어요" },
    { after: 45, text: "거의 다 됐어요. 조금만 기다려 주세요" },
  ],
  menu: [
    { after: 0, text: "메뉴를 짜고 있어요" },
    { after: 6, text: "요리마다 필요한 양을 계산하고 있어요" },
    { after: 14, text: "상품을 찾아 포장 용량과 견주고 있어요" },
  ],
  research: [
    { after: 0, text: "블로그·유튜브에서 레시피 후보를 찾고 있어요" },
    { after: 8, text: "출처에 적힌 재료와 분량을 확인하고 있어요" },
    { after: 18, text: "공공데이터 레시피를 AI가 검토하고 있어요" },
    { after: 30, text: "재료 상품을 찾고 있어요 — 처음 찾는 조합은 1분 가까이 걸릴 수 있어요" },
  ],
  shopping: [
    { after: 0, text: "조건을 살펴보고 있어요" },
    { after: 4, text: "상품을 찾고 있어요" },
    { after: 10, text: "가격과 용량을 견주고 있어요" },
    { after: 20, text: "평소보다 오래 걸리고 있어요 — 처음 찾는 요리라면 1분쯤 걸릴 수 있어요" },
  ],
};

/** 이 시간이 지나면 기다리기를 멈춘다 (레시피는 작성 + 다른 AI 검토 + 한 번 고쳐 쓰기까지).
 *  쇼핑도 90초: 레시피로 갈지는 서버가 정하므로 화면이 잘못 짐작해도 답이 오기 전에 멈추지 않게 (2026-12-16, 전 30초) */
export const BUSY_TIMEOUT_MS: Record<BusyKind, number> = { recipe: 120_000, menu: 90_000, shopping: 90_000, research: 120_000 };

export const TIMEOUT_MESSAGE: Record<BusyKind, string> = {
  recipe: "레시피를 만드는 데 시간이 오래 걸리고 있어요. 잠시 뒤 같은 질문을 다시 보내 주세요 — 다 만들어진 레시피는 저장돼 바로 보여 드려요.",
  menu: "메뉴를 짜는 데 시간이 오래 걸리고 있어요. 잠시 뒤 다시 보내 주세요.",
  shopping: "응답이 늦어지고 있어요.",
  research: "레시피 후보를 찾는 데 시간이 오래 걸리고 있어요. 잠시 뒤 같은 질문을 다시 보내 주세요 — 찾은 결과는 저장돼 더 빨리 보여 드려요.",
};

export function stageAt(kind: BusyKind, seconds: number): string {
  const stages = BUSY_STAGES[kind];
  return [...stages].reverse().find((s) => seconds >= s.after)?.text ?? stages[0].text;
}
