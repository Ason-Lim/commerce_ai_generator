/** 예시 질문의 음식 사진 (2026-12-22, Stitch 제안에서 고른 것) — AI가 만든 참고 이미지다.
 *  상품 카드·랭킹에는 쓰지 않는다 (실제 상품과 다르게 보인다). 화면에는 늘 '참고 이미지'라고 적는다.
 *  음식 이름이 정확히 맞을 때만 쓰고, 없으면 같은 자리에 종류 그림(CategoryBand)이 보인다. 늘리려면 assets/food 에 넣고 아래에 이름을 더한다. */
const files = import.meta.glob<string>("../assets/food/*.jpg", { eager: true, import: "default" });

const NAMES: Record<string, string> = {
  랍스터: "lobster", 바닷가재: "lobster",
  새알심: "saealsim", 찹쌀새알심: "saealsim",
  팥죽: "patjuk", 동지팥죽: "patjuk",
  명란젓찌개: "roe-stew", 명란찌개: "roe-stew",
  블루베리: "blueberry", 생블루베리: "blueberry",
  애호박: "zucchini", 양파: "onion", 알배기: "cabbage", 알배추: "cabbage", 알배기배추: "cabbage",
  청양고추: "green-chili", 풋고추: "green-chili", 오이: "cucumber", 백오이: "cucumber",
};

/** 같은 식품을 달리 적은 것만 맞춘다 — '냉동블루베리'·'블루베리1kg'. '랍스터탕'처럼 다른 음식은 맞추지 않는다 (2026-12-23) */
const bare = (k: string) => k.replace(/\s+/g, "").replace(/\d+(?:\.\d+)?(?:kg|g|개|팩|봉)$/i, "").replace(/^(?:냉동|국내산|국산|햇)/, "");

export function foodPhoto(keyword?: string | null): string | null {
  const name = NAMES[bare(keyword ?? "")];
  return name ? files[`../assets/food/${name}.jpg`] ?? null : null;
}
