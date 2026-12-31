/** 예시 질문의 음식 사진 — 2026-12-22 Stitch 참고 이미지 10장 + 2026-12-23 Unsplash 사진 (출처: assets/food/CREDITS.md).
 *  상품 카드·랭킹에는 쓰지 않는다 (실제 상품과 다르게 보인다). 화면에는 늘 '참고 이미지'라고 적는다.
 *  이름이 맞는 사진 → 요리 이름으로 끝나는 말('대맛조개미역국') → 이름을 적은 칸(null) 순서로 고른다.
 *  늘리려면 assets/food 에 넣고 아래에 이름을 더한 뒤 CREDITS.md 에 출처를 적는다. */
const files = import.meta.glob<string>("../assets/food/*.jpg", { eager: true, import: "default" });

const NAMES: Record<string, string> = {
  랍스터: "lobster", 바닷가재: "lobster", 로브스터: "lobster", 랍스터테일: "lobster-tail",
  새알심: "saealsim", 찹쌀새알심: "saealsim",
  팥죽: "patjuk", 동지팥죽: "patjuk",
  명란젓찌개: "roe-stew", 명란찌개: "roe-stew",
  블루베리: "blueberry", 생블루베리: "blueberry",
  상추: "lettuce", 청상추: "lettuce", 쌈상추: "lettuce",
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
  견과류: "nuts", 하루견과: "nuts", 믹스넛: "nuts", 밤: "chestnut", 알밤: "chestnut", 생밤: "chestnut", 군밤: "roasted-chestnut",
  김: "gim", 구운김: "gim", 팥: "red-bean", 붉은팥: "red-bean", 적두: "red-bean", 오징어: "squid", 배추: "napa-cabbage", 절임배추: "napa-cabbage",
  계란: "egg", 달걀: "egg", 두부: "tofu", 빵: "bread", 녹차: "green-tea", 회: "sashimi", 모둠회: "sashimi",
  양송이: "button-mushroom", 양송이버섯: "button-mushroom", 과일바구니: "fruit-basket", 과일선물세트: "fruit-basket",
  산양삼: "ginseng", 인삼: "ginseng", 수삼: "ginseng", 비상식량: "canned-food", 통조림: "canned-food",
  한라봉: "hallabong", 레드향: "mandarin", 천혜향: "mandarin", 황금향: "mandarin", 대봉감: "persimmon", 대봉: "persimmon",
  오렌지: "orange", 레몬: "lemon", 망고: "mango", 애플망고: "mango", 바나나: "banana", 파인애플: "pineapple", 아보카도: "avocado",
  복숭아: "peach", 포도: "grape", 캠벨포도: "grape", 샤인머스캣: "green-grape", 샤인머스켓: "green-grape",
  전복: "abalone", 활전복: "abalone", 홍합: "mussel", 가리비: "scallop", 홍가리비: "scallop", 킹크랩: "king-crab", 꽃게: "blue-crab",
  장어: "eel", 민물장어: "eel", 멸치: "anchovy", 통영굴: "oyster", 삼배체굴: "oyster", 훈제연어: "smoked-salmon",
  참치회: "tuna-sashimi", 방어회: "sashimi", 대방어회: "sashimi", 광어회: "sashimi",
  양갈비: "lamb-chop", LA갈비: "galbi", 소갈비: "galbi", 등갈비: "pork-ribs", 닭고기: "chicken", 생닭: "chicken", 등심: "beef-cuts", 안심: "beef-cuts",
  찹쌀떡: "mochi", 모찌: "mochi", 호빵: "steamed-bun", 찐빵: "steamed-bun", 케이크: "cake", 땅콩버터: "peanut-butter", 그릭요거트: "yogurt", 요거트: "yogurt",
  아몬드: "almond", 호두: "walnut", 올리브오일: "olive-oil", 올리브유: "olive-oil",
  생강: "ginger", 표고버섯: "shiitake", 표고: "shiitake", 새송이버섯: "king-oyster", 새송이: "king-oyster",
  감자: "potato", 시금치: "spinach",
  참송이버섯: "chamsongi", 참송이: "chamsongi",   // 송이처럼 생긴 표고 종류 — 대가 보이는 표고 사진
  포춘쿠키: "fortune-cookie",
  쿠키: "cookie", 초코칩쿠키: "cookie", 초코쿠키: "cookie", 르뱅쿠키: "cookie", 수제쿠키: "cookie",   // 사진이 초코칩 쿠키라 다른 쿠키에는 쓰지 않는다
  떡국떡: "tteokguk", 떡국용떡: "tteokguk",
  // 2026-12-28: '매생이'에 생선 사진이 붙었다 — 카드에 자주 오르는데 사진이 없던 식품을 채웠다
  배: "korean-pear", 신고배: "korean-pear", 나주배: "korean-pear", 수박: "watermelon", 옥수수: "corn", 초당옥수수: "corn",
  단호박: "kabocha", 문어: "octopus", 자숙문어: "octopus", 현미: "brown-rice", 한과: "hangwa", 육포: "jerky", 소고기육포: "jerky",
  냉면: "naengmyeon", 물냉면: "naengmyeon", 평양냉면: "naengmyeon", 어묵: "fish-cake", 치즈: "cheese-platter", 한우선물세트: "beef",
  견과류선물세트: "nuts", 견과선물세트: "nuts", 미니단호박: "kabocha",
  마른오징어: "dried-squid", 건오징어: "dried-squid", 말린오징어: "dried-squid", 반건조오징어: "dried-squid",   // 생물 오징어(squid)와 모습이 다르다
  웨이파: "fried-rice", 오설록해리포터: "tea", 홍차: "tea", 티백: "tea",
};

/** 앞에 무엇이 붙어도 같은 요리로 보이는 이름만 — '대맛조개미역국'·'떡만두'. 재료('…새우')는 넣지 않는다 (건새우처럼 달라 보인다) */
const DISHES: [string, string][] = [
  ["미역국", "seaweed-soup"], ["치킨", "fried-chicken"], ["김치찌개", "kimchi-stew"], ["떡볶이", "tteokbokki"],
  ["순대국밥", "sundaeguk"], ["순댓국밥", "sundaeguk"], ["순대국", "sundaeguk"], ["순댓국", "sundaeguk"], ["국밥", "gukbap"],   // 2026-12-28: '순대국' 카드에 장보기 채소 사진이 붙었다
  ["김치", "kimchi"], ["비빔밥", "bibimbap"], ["파스타", "pasta"], ["스테이크", "steak"], ["군만두", "fried-dumpling"], ["만두", "dumpling"],
  ["김밥", "kimbap"], ["라멘", "ramen"], ["슈톨렌", "stollen"], ["크리스마스케이크", "christmas-cake"],
  ["크리스마스과자세트", "christmas-cookies"], ["크리스마스과자선물세트", "christmas-cookies"], ["크리스마스과자", "christmas-cookies"], ["크리스마스쿠키", "christmas-cookies"], ["과자세트", "cookie"], ["쿠키세트", "cookie"], ["초콜릿", "chocolate"],
  ["피자", "pizza"], ["감바스", "gambas"], ["칼국수", "kalguksu"], ["밀푀유나베", "millefeuille-nabe"], ["밀푀유전골", "millefeuille-nabe"], ["샤브샤브", "hotpot"], ["장어덮밥", "eel-rice"],
  ["조개맑은국", "clam-soup"], ["조개탕", "clam-soup"], ["조개국", "clam-soup"], ["조갯국", "clam-soup"], ["바지락국", "clam-soup"], ["바지락탕", "clam-soup"],
  ["떡만둣국", "tteok-mandu-guk"], ["떡만두국", "tteok-mandu-guk"], ["떡국", "tteokguk"],
  ["맑은국", "clear-soup"], ["무국", "clear-soup"], ["찌개", "stew"],
  ["볶음밥", "fried-rice"], ["생크림", "whipped-cream"], ["홈파티세트", "party-table"], ["치즈플래터", "cheese-platter"], ["케이크시트", "sponge-cake"], ["어묵탕", "fish-cake"], ["꼬치어묵", "fish-cake"],
  ["단팥죽", "patjuk"], ["족발", "jokbal"], ["보쌈", "bossam"], ["삼계탕", "samgyetang"], ["우동", "udon"], ["콩국수", "kongguksu"],
  ["잔치국수", "janchi-guksu"], ["김치전", "kimchi-pancake"], ["간장게장", "soy-crab"], ["붕어빵", "bungeoppang"],
  ["곰탕", "gomtang"], ["설렁탕", "gomtang"], ["갈비탕", "galbitang"], ["감자탕", "gamjatang"], ["짬뽕", "jjamppong"], ["호떡", "hotteok"],   // 2026-12-31 사용자: '사골곰탕' 카드에 사진이 없었다
];

/** 요리 이름으로 끝나지만 다르게 생긴 음식 — 사진을 쓰지 않는다 (2026-12-26: '포춘쿠키' 카드에 초코칩 쿠키가 붙었다) */
const LOOKS_OTHER = ["함박스테이크", "함박스텍", "찹스테이크", "버터치킨", "두바이초콜릿", "불족발", "냉채족발", "볶음우동", "카레우동", "콩나물국밥", "굴국밥",
  "나주곰탕", "닭곰탕", "등갈비탕", "매운갈비탕", "백짬뽕", "하얀짬뽕", "크림짬뽕", "볶음짬뽕",   // 국물 색이 사진과 다르다
  "물김치", "백김치", "파김치", "갓김치", "열무김치", "총각김치", "알타리김치", "오이김치", "깻잎김치", "부추김치", "볶음김치"];   // '김치'는 배추김치 사진

/** 앞에 산지·품종이 붙은 이름 — '문경감홍사과'·'고흥유자'·'안흥찐빵'. 말리거나 가공한 것은 달라 보여 뺀다 (2026-12-24) */
const VARIETIES = ["사과", "유자", "딸기", "곶감", "한라봉", "레드향", "천혜향", "절임배추", "찐빵", "호빵", "찹쌀떡", "참송이버섯", "새송이버섯"];
const DRIED = /^(?:건|말린|건조|동결건조)/;

/** 같은 식품을 달리 적은 것만 맞춘다 — '냉동블루베리'·'블루베리1kg'. '랍스터탕'처럼 다른 음식은 맞추지 않는다 (2026-12-23) */
const bare = (k: string) => k.replace(/\s+/g, "").replace(/\d+(?:\.\d+)?(?:kg|g|개|팩|봉)$/i, "").replace(/^(?:냉동|국내산|국산|햇)/, "");
const url = (name: string): string | null => files[`../assets/food/${name}.jpg`] ?? null;

const dishOf = (word: string): string | undefined =>
  LOOKS_OTHER.some(name => word.endsWith(name)) ? undefined :
  DISHES.find(([dish]) => word.endsWith(dish))?.[1] ?? (/[^튀]김$/.test(word) ? "gim" : undefined);   // '한효주김'은 김, '오징어튀김'은 아님

/** 질문이 요리를 말하면(키워드 '대맛조개', 질문 '대맛조개미역국 레시피 알려줘') 재료보다 그 요리 사진이 맞다 */
export function foodPhoto(keyword?: string | null, question?: string): string | null {
  const k = bare(keyword ?? "");
  const recipe = question?.match(/(\S+) 레시피/)?.[1];
  const variety = DRIED.test(k) ? undefined : VARIETIES.find(v => k.endsWith(v));
  const name = (recipe && dishOf(recipe)) || NAMES[k] || dishOf(k) || (variety && NAMES[variety]);
  return name ? url(name) : null;
}

/** '지금 뜨는 식품'에서만 쓰는 사진 — 이용 조건이 저작자 표시(CC BY)라, 출처를 함께 적는 화면에서만 쓴다 (2026-12-26) */
const CREDITED: Record<string, string> = { 황가오리회: "skate-sashimi", 가오리회: "skate-sashimi", 홍어회: "skate-sashimi" };
const credited = (keyword?: string) => { const n = CREDITED[bare(keyword ?? "")]; return n ? url(n) : null; };
export interface PhotoCredit { text: string; href: string }
export function photoCredit(photo: string | null): PhotoCredit | null {
  return photo && photo === url("skate-sashimi")
    ? { text: "홍어회 사진: 한국교육방송공사(EBS), 공유마당, CC BY, 일부를 잘라 씀", href: "https://gongu.copyright.or.kr/gongu/wrt/wrt/view.do?wrtSn=13060275&menuNo=200018" }
    : null;
}

/** 사진이 그 식품 자체가 아닐 때 사진 위에 적는 말 — 조미료는 만든 요리 */
export function photoNote(photo: string | null, keyword: string): string | null {
  if (!photo) return null;
  if (["lobster-tail", "clear-soup", "clam-soup", "stew"].some(n => url(n) === photo)) return "요리 예시";
  if (photo === url("skate-sashimi") && !bare(keyword).endsWith("홍어회")) return "비슷한 홍어회";   // 황가오리회 공개 사진은 찾지 못했다
  if (photo === url("tteokguk") && !bare(keyword).endsWith("떡국")) return "요리 예시";   // 재료인 떡국떡
  return photo === url("fried-rice") && !bare(keyword).endsWith("볶음밥") ? "요리 예시" : null;
}

/** 카드 한 벌의 사진 — 이름이 맞는 사진만. 없거나 앞 카드와 같은 사진이면 null — 화면이 식품 이름을 글씨로 적는다.
 *  맞는 사진이 없을 때 종류 사진으로 채웠더니 '상추'에 바나나, '황가오리회'에 브로콜리(2026-12-26),
 *  '순대국'에 채소, '매생이'에 생선(2026-12-28)이 붙어 보였다. 그래서 첫 화면에서도 종류 사진을 쓰지 않는다.
 *  repeat('지금 뜨는 식품'): 이름이 맞으면 같은 사진을 또 쓴다 (김이 여러 상표로 오를 때) */
export function photosFor(rows: { keyword?: string; question?: string; food?: string | null }[], repeat = false): (string | null)[] {
  const used = new Set<string>();
  return rows.map(r => {
    const p = foodPhoto(r.keyword, r.question) ?? foodPhoto(r.food) ?? (repeat ? credited(r.keyword) : null);   // food: 상표 이름이 가리키는 식품 (서버가 읽은 것)
    if (!p || (!repeat && used.has(p))) return null;
    used.add(p);
    return p;
  });
}
