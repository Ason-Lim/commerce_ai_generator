/** 예시 질문의 음식 사진 (2026-12-22, Stitch 제안에서 고른 것) — AI가 만든 참고 이미지다.
 *  상품 카드·랭킹에는 쓰지 않는다 (실제 상품과 다르게 보인다). 화면에는 늘 '참고 이미지'라고 적는다.
 *  음식 이름이 정확히 맞을 때만 쓰고, 없으면 예전처럼 아이콘만 보인다. 늘리려면 assets/food 에 넣고 아래에 이름을 더한다. */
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

export function foodPhoto(keyword?: string | null): string | null {
  const name = NAMES[(keyword ?? "").replace(/\s+/g, "")];
  return name ? files[`../assets/food/${name}.jpg`] ?? null : null;
}
