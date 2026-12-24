/** 예시 질문의 음식 사진 — 2026-12-22 Stitch 참고 이미지 10장 + 2026-12-23 Unsplash 사진 (출처: assets/food/CREDITS.md).
 *  상품 카드·랭킹에는 쓰지 않는다 (실제 상품과 다르게 보인다). 화면에는 늘 '참고 이미지'라고 적는다.
 *  이름이 맞는 사진 → 요리 이름으로 끝나는 말('대맛조개미역국') → 종류 사진 순서로 고른다.
 *  늘리려면 assets/food 에 넣고 아래에 이름을 더한 뒤 CREDITS.md 에 출처를 적는다. */
const files = import.meta.glob<string>("../assets/food/*.jpg", { eager: true, import: "default" });

const NAMES: Record<string, string> = {
  랍스터: "lobster", 바닷가재: "lobster", 로브스터: "lobster", 랍스터테일: "lobster-tail",
  새알심: "saealsim", 찹쌀새알심: "saealsim",
  팥죽: "patjuk", 동지팥죽: "patjuk",
  명란젓찌개: "roe-stew", 명란찌개: "roe-stew",
  블루베리: "blueberry", 생블루베리: "blueberry",
  애호박: "zucchini", 양파: "onion", 알배기: "cabbage", 알배추: "cabbage", 알배기배추: "cabbage",
  청양고추: "green-chili", 풋고추: "green-chili", 오이: "cucumber", 백오이: "cucumber",
  대게: "snow-crab", 홍게: "snow-crab", 유자: "yuzu",
  귤: "mandarin", 감귤: "mandarin", 밀감: "mandarin", 노지감귤: "mandarin", 조생귤: "mandarin", 타이벡감귤: "mandarin", 제주감귤: "mandarin",
  딸기: "strawberry", 설향: "strawberry", 설향딸기: "strawberry", 생딸기: "strawberry",
  바지락: "clam", 굴: "oyster", 생굴: "oyster", 석화: "oyster", 석화굴: "oyster",
  사과: "apple", 부사: "apple", 부사사과: "apple", 꿀사과: "apple",
  곶감: "dried-persimmon", 단감: "persimmon", 청포도: "green-grape", 키위: "kiwi", 그린키위: "kiwi", 참다래: "kiwi",
  고구마: "sweet-potato", 꿀고구마: "sweet-potato", 밤고구마: "sweet-potato", 호박고구마: "sweet-potato",
  토마토: "tomato", 완숙토마토: "tomato", 방울토마토: "cherry-tomato",
  새우: "shrimp", 생새우: "shrimp", 흰다리새우: "shrimp", 연어: "salmon", 생연어: "salmon", 고등어: "mackerel",
  소고기: "beef", 쇠고기: "beef", 한우: "beef", 삼겹살: "pork-belly", 대패삼겹살: "pork-belly",
  김치: "kimchi", 배추김치: "kimchi", 포기김치: "kimchi", 김장김치: "kimchi", 송편: "songpyeon", 떡: "rice-cake", 경단: "rice-cake",
  견과류: "nuts", 하루견과: "nuts", 믹스넛: "nuts", 밤: "chestnut", 알밤: "chestnut", 생밤: "chestnut",
  김: "gim", 구운김: "gim", 팥: "red-bean", 붉은팥: "red-bean", 적두: "red-bean", 오징어: "squid", 배추: "napa-cabbage", 절임배추: "napa-cabbage",
  계란: "egg", 달걀: "egg", 두부: "tofu", 빵: "bread", 녹차: "green-tea", 회: "sashimi", 모둠회: "sashimi",
  양송이: "button-mushroom", 양송이버섯: "button-mushroom", 과일바구니: "fruit-basket", 과일선물세트: "fruit-basket",
  산양삼: "ginseng", 인삼: "ginseng", 수삼: "ginseng", 비상식량: "canned-food", 통조림: "canned-food",
  웨이파: "fried-rice", 오설록해리포터: "tea", 홍차: "tea", 티백: "tea",
};

/** 앞에 무엇이 붙어도 같은 요리로 보이는 이름만 — '대맛조개미역국'·'떡만두'. 재료('…새우')는 넣지 않는다 (건새우처럼 달라 보인다) */
const DISHES: [string, string][] = [
  ["미역국", "seaweed-soup"], ["치킨", "fried-chicken"], ["김치찌개", "kimchi-stew"], ["떡볶이", "tteokbokki"], ["국밥", "gukbap"],
  ["비빔밥", "bibimbap"], ["파스타", "pasta"], ["스테이크", "steak"], ["군만두", "fried-dumpling"], ["만두", "dumpling"],
  ["김밥", "kimbap"], ["라멘", "ramen"], ["슈톨렌", "stollen"], ["크리스마스케이크", "christmas-cake"],
  ["크리스마스과자세트", "christmas-cookies"], ["크리스마스과자선물세트", "christmas-cookies"], ["크리스마스과자", "christmas-cookies"], ["크리스마스쿠키", "christmas-cookies"], ["과자세트", "cookie"], ["쿠키", "cookie"], ["초콜릿", "chocolate"],
  ["볶음밥", "fried-rice"], ["생크림", "whipped-cream"], ["홈파티세트", "party-table"], ["치즈플래터", "cheese-platter"], ["케이크시트", "sponge-cake"], ["어묵탕", "fish-cake"], ["꼬치어묵", "fish-cake"],
];

/** 맞는 음식 사진이 없는 날 쓰는 종류 사진 — 서버가 정한 그림 종류(art)로 고른다. 여러 장이라 한 화면에서 겹치지 않는다 */
const KINDS: Record<string, string[]> = {
  seafood: ["seafood-mix", "fish-mix"],
  fruit: ["fruit-mix", "fruit-basket"],
  meat: ["beef-cuts", "beef"],
  snack: ["cookie", "chocolate", "nuts"],
  cook: ["korean-table", "vegetable-mix", "korean-dishes"],
  health: ["supplement"],
  gift: ["gift-box", "fruit-basket"],
};

/** 같은 식품을 달리 적은 것만 맞춘다 — '냉동블루베리'·'블루베리1kg'. '랍스터탕'처럼 다른 음식은 맞추지 않는다 (2026-12-23) */
const bare = (k: string) => k.replace(/\s+/g, "").replace(/\d+(?:\.\d+)?(?:kg|g|개|팩|봉)$/i, "").replace(/^(?:냉동|국내산|국산|햇)/, "");
const url = (name: string): string | null => files[`../assets/food/${name}.jpg`] ?? null;

const dishOf = (word: string): string | undefined =>
  DISHES.find(([dish]) => word.endsWith(dish))?.[1] ?? (/[^튀]김$/.test(word) ? "gim" : undefined);   // '한효주김'은 김, '오징어튀김'은 아님

/** 질문이 요리를 말하면(키워드 '대맛조개', 질문 '대맛조개미역국 레시피 알려줘') 재료보다 그 요리 사진이 맞다 */
export function foodPhoto(keyword?: string | null, question?: string): string | null {
  const k = bare(keyword ?? "");
  const recipe = question?.match(/(\S+) 레시피/)?.[1];
  const name = (recipe && dishOf(recipe)) || NAMES[k] || dishOf(k);
  return name ? url(name) : null;
}

/** 어떤 식품인지 모를 때 쓰는 장보기 사진 — 특정 식품으로 보이지 않게 여러 가지가 담긴 것 (2026-12-24 사용자 요청: 빈 그림 자리를 사진으로) */
const GENERAL = ["grocery-bags", "grocery-table", "grocery-apples"];

/** 사진이 그 식품 자체가 아닐 때 사진 위에 적는 말 — 조미료는 만든 요리, 모르는 이름은 장보기 사진 */
export function photoNote(photo: string | null, keyword: string): string | null {
  if (!photo) return null;
  if (GENERAL.some(n => url(n) === photo)) return "참고 사진";
  if (photo === url("lobster-tail")) return "요리 예시";
  return photo === url("fried-rice") && !bare(keyword).endsWith("볶음밥") ? "요리 예시" : null;
}

/** 카드 한 벌의 사진 — 이름이 맞는 사진을 먼저 정하고, 남은 칸은 아직 안 쓴 종류 사진으로 채운다.
 *  repeat('지금 뜨는 식품'): 이름이 맞으면 같은 사진을 또 쓰고(김이 여러 상표로 오를 때), 종류 사진은 쓰지 않는다 —
 *  상표 이름이 많아 '서울우유생크림'에 비빔밥, '산양삼'에 알약이 붙었다 (2026-12-24).
 *  무엇인지 모르는 이름은 장보기 사진으로 채우고 photoNote 로 '참고 사진'이라고 적는다 */
export function photosFor(rows: { keyword?: string; question?: string; art?: string | null }[], repeat = false): (string | null)[] {
  const used = new Set<string>();
  const out = rows.map(r => {
    const p = foodPhoto(r.keyword, r.question);
    if (!p || (!repeat && used.has(p))) return null;
    used.add(p);
    return p;
  });
  if (repeat) {
    let n = 0;
    return out.map(p => p ?? url(GENERAL[n++ % GENERAL.length]));
  }
  return out.map((p, i) => {
    if (p) return p;
    const kind = rows[i].art;
    const next = (kind ? KINDS[kind] ?? [] : []).map(url).find(u => u && !used.has(u)) ?? null;
    if (next) used.add(next);
    return next;
  });
}
