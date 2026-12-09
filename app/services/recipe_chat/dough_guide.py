"""반죽만 묻는 말 ('수제비 반죽 만드는 법') — 2026-12-09 사용자 PDF·GPT 검토.

좁은 질문(반죽)에 감자수제비 전체 레시피·장보기 카드를 다시 만들었다 — 반죽 재료·물 조절·휴지·성형만 답한다.
* 앞서 연 레시피에 반죽 배합(중력분 g · 물 mL)이 있으면 그 배합을 '앞서 안내한 제안 배합'으로 쓴다.
* 없으면 예시 배합(일반 조리 정보) — 물 양은 밀가루·원하는 식감에 따라 달라 고정 비율로 말하지 않는다.
* 수제비와 칼국수의 차이는 성형(손으로 뜯기 vs 밀어 썰기) — 같은 반죽으로 둘 다 만들 수 있다 (만개의레시피 조리 안내).
  어원 풀이('손으로 접어 뜬다')·'국물이 맑다/걸쭉하다' 단정·음식별 물 비율 고정은 쓰지 않는다 (GPT 검토: 근거보다 강한 단정).
"""

from __future__ import annotations

import re

ASK = re.compile(r"(?P<dish>수제비|칼국수|칼제비|손칼국수)\s*(?:의\s*)?반죽\s*(?:을|은|는)?\s*"
                 r"(?:만드는\s*(?:법|방법)|만들기|어떻게|하는\s*(?:법|방법)|비율|레시피|만들어|알려)")
DIFF = re.compile(r"수제비\s*(?:와|랑|하고|이랑|과)?\s*칼국수\s*(?:의\s*)?(?:반죽\s*)?(?:차이|다른\s*점|뭐가\s*달라)|"
                  r"칼국수\s*(?:와|랑|하고|이랑|과)?\s*수제비\s*(?:의\s*)?(?:반죽\s*)?(?:차이|다른\s*점|뭐가\s*달라)")

EXAMPLE = {"flour": 200, "water": 100}     # 예시 배합 (일반 조리 정보 · 2인분 안팎)

SHAPE = {
    "수제비": ["손에 물을 살짝 묻혀 반죽을 얇게 늘린 뒤, 끓는 국물에 뚝뚝 뜯어 넣으세요. 얇을수록 속까지 고르게 익어요."],
    "칼국수": ["도마와 반죽에 덧가루를 붙지 않을 만큼 뿌리고 밀대로 1~2mm 두께로 밀어 주세요.",
               "덧가루를 뿌려 가며 접은 뒤 2~4mm 폭으로 썰고, 면을 털어 펼쳐 두세요.",
               "끓이기 전에 여분의 덧가루를 털어 내면 국물이 덜 걸쭉해져요."],
}
SHAPE["손칼국수"] = SHAPE["칼국수"]
SHAPE["칼제비"] = ["반죽을 나눠 절반은 칼국수처럼 밀어 썰고, 절반은 손에 물을 묻혀 수제비처럼 뜯어 넣으세요."]


def asks(text: str | None) -> str | None:
    """반죽만 묻는 말이면 그 음식 이름."""
    m = ASK.search(text or "")
    return m.group("dish") if m else None


def asks_difference(text: str | None) -> bool:
    return bool(DIFF.search(text or ""))


def _from_recipe(entry) -> tuple[int, int] | None:
    """앞서 연 레시피의 반죽 단계에서 (밀가루 g, 물 mL)."""
    if entry is None:
        return None
    for s in entry.step_texts():
        if not re.search(r"반죽|치대", s):
            continue
        f = re.search(r"(?:중력분|밀가루)\s*(\d{2,4})\s*g", s)
        w = re.search(r"물\s*(\d{2,4})\s*(?:mL|ml|㎖)", s)
        if f and w:
            return int(f.group(1)), int(w.group(1))
    names = {re.sub(r"\s+", "", i.get("name") or ""): i.get("amount") or "" for i in entry.ingredients}
    flour = next((a for n, a in names.items() if re.search(r"중력분|밀가루", n)), "")
    water = next((a for n, a in names.items() if n in ("물", "반죽용물")), "")
    fg, wm = re.search(r"(\d{2,4})\s*g", flour), re.search(r"(\d{2,4})\s*(?:mL|ml)", water)
    if fg and wm and int(wm.group(1)) <= int(fg.group(1)):          # 국물 물(1.2L)은 반죽 물이 아니다
        return int(fg.group(1)), int(wm.group(1))
    return None


def answer(dish: str, entry=None) -> str:
    got = _from_recipe(entry)
    if got:
        flour, water = got
        head = (f"앞서 안내한 **{dish} 반죽**은 **중력분 {flour}g에 물 {water}mL**를 쓰는 제안 배합이에요. "
                "반죽 부분만 자세히 정리할게요.")
    else:
        flour, water = EXAMPLE["flour"], EXAMPLE["water"]
        head = (f"**{dish} 반죽** 만드는 법이에요. 예시 배합은 **중력분 {flour}g · 물 약 {water}mL · 소금 약간**이에요 "
                "(2인분 안팎 · 일반 조리 정보). 물 양은 밀가루와 원하는 식감에 따라 달라요.")
    keep = max(10, round(water * 0.15 / 5) * 5)
    steps = [f"중력분에 소금을 섞고, 물은 {keep}mL쯤 남겨 두고 먼저 넣어 뭉쳐 주세요.",
             "마른 가루가 남으면 남겨 둔 물을 조금씩 더하며 표면이 매끈해질 때까지 치대세요.",
             "표면이 마르지 않게 덮어(랩·비닐) 약 30분 쉬게 하세요."] + SHAPE.get(dish, SHAPE["수제비"])
    lines = [head, ""] + [f"{i}. {s}" for i, s in enumerate(steps, 1)]
    lines += ["", "**잘 늘어나지 않으면 잠시 더 쉬게 하고, 지나치게 끈적하면 물 추가를 멈추세요.** "
                  "식용유는 넣지 않아도 되는 선택 재료예요(조금 넣으면 손에 덜 붙어요).",
              difference_line(dish)]
    return "\n".join(lines)


def difference_line(dish: str | None = None) -> str:
    if dish in ("칼국수", "손칼국수"):
        return "수제비는 같은 반죽을 손으로 뜯어 넣는다는 점이 달라요 — 같은 반죽으로 두 가지를 만들 수도 있어요(칼제비)."
    if dish == "칼제비":
        return "칼제비는 한 반죽으로 칼국수 면과 수제비를 함께 끓이는 방식이에요."
    return "칼국수는 반죽을 밀대로 밀어 썬다는 점이 달라요 — 같은 반죽으로 두 가지를 만들 수도 있어요(칼제비)."


def difference() -> str:
    return ("**수제비와 칼국수**의 가장 분명한 차이는 **반죽을 어떻게 넣느냐**예요 — 수제비는 손으로 얇게 늘려 뜯어 넣고, "
            "칼국수는 밀대로 밀어 칼로 썰어요.\n\n"
            "- 반죽: 둘 다 중력분·물·소금이 기본이고, 같은 반죽으로 두 가지를 만들 수도 있어요(칼제비). "
            "밀어 썰 칼국수는 조금 되게, 손으로 늘릴 수제비는 조금 말랑하게 맞추는 경우가 많지만 정해진 비율은 없어요 — "
            "밀가루와 원하는 식감에 따라 달라요.\n"
            "- 식감: 수제비는 두께가 고르지 않아 부분마다 식감이 다르고, 칼국수는 굵기가 비교적 고른 면이에요.\n"
            "- 국물: 칼국수는 면에 묻은 덧가루가 풀려 국물이 걸쭉해지기 쉬워요 — 끓이기 전에 여분의 덧가루를 털거나 "
            "면을 따로 삶으면 덜해요.\n\n"
            "(일반 조리 정보) 반죽 만드는 법이 필요하면 아래를 눌러 주세요.")
