"""조리 팁·문제 진단 — 짧은 질문은 짧게, 상품 검색·레시피 생성 없이 (2026-12-10 사용자 PDF · GPT 검토).

문제(PDF '파전을 과자처럼 빠삭하게 구울 수 있는 팁을 주세요'): 부침가루 추천 다음의 좁은 조리 질문에 답이 나오지 않고
'응답이 늦어지고 있어요'로 끝났다. 팁 질문에 레시피 작성·AI 검토·상품 검색 같은 무거운 처리가 걸린 것으로 보인다.
→ 전(부침개) 굽기 팁은 미리 정리한 내용으로 바로 답한다 (외부 호출 0회).

원칙 (GPT 검토 그대로)
- '과자처럼'은 식감을 말하는 표현 — 과자를 찾거나 튀김가루 구매를 붙이지 않는다.
- 묻지 않은 구매·재료 교체·전체 레시피 변경 없음. 확인되지 않은 배합 비율(가루:물, 튀김가루 섞는 비율)을 짓지 않는다.
- 원인을 단정하지 않고 쉬운 조정 하나 + 가장 쓸모 있는 질문 하나.
- 대화 상태에는 요리 이름과 손님이 말한 조리 조건(지금 가루 그대로·기름 적게·부침가루만)만 남긴다.

근거: 팬 예열·얇게 펴기·기름이 고르게 닿게·완성 뒤 철망에 올려 수증기 빼기 — 해물파전 조리 자료(새미네부엌 레시피 연구소
'해물파전')와 일반 조리 원리. 이 밖의 줄은 일반 조리 원리로 쓰고, 시간·온도·비율 숫자는 넣지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat import blocks as B

SOURCE = (
    "팬 예열·얇게 펴기·기름 고르게·철망에서 수증기 빼기는 해물파전 조리 자료(새미네부엌 레시피 연구소)에도 나와요. "
    "숫자(온도·시간·배합 비율)는 가루 제품과 반죽 상태에 따라 달라 정하지 않았어요."
)

_DISH = re.compile(
    r"(해물\s*파전|김치\s*전|부추\s*전|감자\s*전|호박\s*전|녹두\s*전|빈대떡|파전|부침개|지짐이|장떡|전(?=을|이|은|\s*부치|\s*굽|\s*바삭))"
)
_CRISP = re.compile(r"바삭|빠삭|파삭|과자처럼|크리스피|눅눅(?:하지|해지지)\s*않|안\s*눅눅")
_TIP = re.compile(
    r"팁|요령|방법|하는\s*법|굽는\s*법|비법|노하우|어떻게|하려면|굽는\s*법|부치는\s*법|구울\s*수|부칠\s*수|알려|있을까|돼\?|되나"
)
_BUY = re.compile(r"추천|사고|살\s*(?:게|래|만한)|구매|주문|어디서\s*사|최저가|가격")

# 문제 진단 (증상 → 쉬운 조정 하나 + 질문 하나)
_SYMPTOMS: list[tuple[str, re.Pattern, str, str, list[str]]] = [
    (
        "soggy_center",
        re.compile(r"(가운데|속|안쪽|중간)\S*\s*(?:이|가)?\s*(?:축축|질척|덜\s*익|안\s*익|물컹|떡)"),
        "가운데 반죽이나 재료가 두껍게 몰리면 겉은 바삭해도 속이 축축하기 쉬워요.",
        "다음 장은 더 **작고 얇게** 펴 보세요. 재료가 한곳에 겹치지 않게 펼쳐 주세요.",
        ["해물을 많이 넣었어", "반죽이 묽은 것 같아"],
    ),
    (
        "soggy_after",
        re.compile(r"(접시|놓으면|두면|식으면|담으면|포개|쌓)\S*\s*.*(눅눅|축축|질겨|흐물)"),
        "구운 뒤 수증기가 빠지지 못하면 금방 눅눅해져요.",
        "완성한 전은 **포개지 말고** 철망 같은 데 잠깐 올려 김을 빼 주세요.",
        ["여러 장 미리 만들어야 해"],
    ),
    (
        "tear",
        re.compile(r"(뒤집|넘기)\S*\s*.*(찢어|부서|깨지|갈라|흩어)"),
        "전이 크고 얇은 데다 아랫면이 덜 굳었을 때 뒤집으면 찢어지기 쉬워요.",
        "우선 **작은 크기**로 부치고, 아랫면 가장자리가 굳어 팬에서 잘 움직일 때 뒤집어 보세요.",
        ["팬에 달라붙어", "프라이팬이 작아"],
    ),
    (
        "stick",
        re.compile(r"(팬|바닥)\S*\s*.*(달라붙|눌어|붙어)"),
        "팬이 덜 달궈졌거나 기름이 바닥 전체에 닿지 않으면 잘 달라붙어요.",
        "팬을 충분히 **예열**하고 기름을 바닥에 고르게 두른 뒤 반죽을 올려 보세요.",
        [],
    ),
    (
        "soggy_start",
        re.compile(r"(처음부터|구울\s*때부터|부칠\s*때부터|아예)\s*.*(눅눅|축축|안\s*바삭)"),
        "처음부터 눅눅하면 반죽이 두껍거나 팬·기름 온도가 낮았을 수 있어요.",
        "팬을 충분히 **예열**하고, 반죽을 **얇게** 펴서 기름이 전 아래에 고르게 닿게 해 보세요.",
        ["기름은 거의 안 쓰고 싶어"],
    ),
]
_SMALL_PAN = re.compile(r"(팬|프라이팬)\S*\s*(?:이|가)?\s*(작|좁)")
_MAKE_AHEAD = re.compile(r"(미리|여러\s*장|많이)\s*.*(만들|부쳐|구워)")
_LOW_OIL = re.compile(r"기름\S*\s*(?:은|을|는)?\s*(?:거의\s*)?(?:안|적게|조금만|줄이|빼고|없이)")
_MORE_OIL = re.compile(r"기름\S*\s*(?:은|을)?\s*(?:조금\s*)?(?:더|넉넉히)\s*(?:써|넣|둘러)\S*\s*(?:도\s*)?(?:돼|괜찮)")
_MIX_Q = re.compile(
    r"(튀김\s*가루|전분|감자\s*전분|얼음물|탄산수|찬물)\S*\s*.*(섞|넣|써)\S*\s*(?:도|면)?\s*(?:돼|될까|되나|괜찮|좋아)"
)
_KEEP_FLOUR = re.compile(
    r"(가루|부침가루)\S*\s*(?:는|은)?\s*(?:지금|집에)\s*(?:있는|있던)\s*(?:걸|거|것)|부침\s*가루\s*만\s*(?:으로|쓸|할)"
)
_MANY_SEAFOOD = re.compile(r"해물|오징어|새우|조개")


def _dish_of(text: str) -> str | None:
    if m := _DISH.search(text or ""):
        d = re.sub(r"\s+", "", m.group(1))
        return "전" if d == "전" else d
    return None


def detect(text: str | None, ctx: dict | None = None) -> dict | None:
    """{'kind': tip|symptom|mix|oil_less|oil_more|keep_flour|small_pan|make_ahead, 'dish', ...} 또는 None.
    ctx — 바로 앞 차례가 조리 팁이었으면 {'dish':…}: 요리 이름 없는 짧은 후속 말도 받는다."""
    t = (text or "").strip()
    if not t or len(t) > 80 or _BUY.search(t):
        return None
    dish = _dish_of(t)
    follow = bool(ctx and ctx.get("dish"))
    if not dish and not follow:
        return None
    dish = dish or ctx["dish"]
    for code, rx, cause, fix, chips in _SYMPTOMS:
        if rx.search(t):
            return {"kind": "symptom", "dish": dish, "code": code, "cause": cause, "fix": fix, "chips": chips}
    if _MIX_Q.search(t):
        return {"kind": "mix", "dish": dish, "what": _MIX_Q.search(t).group(1)}
    if _MORE_OIL.search(t) and follow:
        return {"kind": "oil_more", "dish": dish}
    if _LOW_OIL.search(t):
        return {"kind": "oil_less", "dish": dish}
    if _KEEP_FLOUR.search(t) and follow:
        return {"kind": "keep_flour", "dish": dish, "only": flour_only(t)}
    if _SMALL_PAN.search(t):
        return {"kind": "small_pan", "dish": dish}
    if _MAKE_AHEAD.search(t) and follow:
        return {"kind": "make_ahead", "dish": dish}
    if follow and _MANY_SEAFOOD.search(t) and re.search(r"많이|가득|듬뿍", t):
        return {
            "kind": "symptom",
            "dish": dish,
            "code": "much_filling",
            "cause": "해물이 한곳에 겹치면 그 부분에서 물이 나와 눅눅해지기 쉬워요.",
            "fix": "해물을 **한곳에 몰지 말고 나누어** 펼쳐 주세요. 반죽에 가루를 무작정 더 넣는 방법은 권하지 않아요.",
            "chips": [],
        }
    if _CRISP.search(t) and (_TIP.search(t) or follow):
        return {"kind": "tip", "dish": dish, "phrase": (m.group(0) if (m := re.search(r"과자처럼\s*\S*", t)) else None)}
    return None


def answer(d: dict, cond: dict | None = None) -> tuple[list[dict], dict]:
    """(블록, 바뀐 조리 조건). 조건은 손님이 말한 것만: keep_flour · low_oil · flour_only."""
    cond = dict(cond or {})
    dish = d["dish"]
    k = d["kind"]
    tail = B.notice("조리 팁만 드렸어요 — 상품을 새로 찾거나 재료를 바꾸지 않았어요.")
    if k == "tip":
        lead = f"과자처럼 바삭한 {dish}을 원하시면" if d.get("phrase") else f"{dish}을 바삭하게 하려면"
        md = (
            f"{lead}, 가루를 바꾸기 전에 **얇게 펴기 · 팬 예열 · 수증기 빼기**부터 해 보세요.\n\n"
            "- 반죽과 재료를 한꺼번에 두껍게 올리지 말고 **얇게** 펴세요. 큰 한 장보다 작은 여러 장이 다루기 쉬워요.\n"
            "- 팬을 충분히 **예열**하고 기름을 두른 뒤, 굽는 동안 기름이 전 아래에 **고르게** 닿게 하세요.\n"
            "- 완성한 전은 **포개지 말고** 철망 같은 데 잠깐 올려 김을 빼 주세요.\n\n"
            + ("해물은 속까지 충분히 익히면서 바삭함을 맞춰야 해요. " if "해물" in dish else "")
            + "지금은 **처음부터 눅눅한가요, 구운 뒤 금방 눅눅해지나요?**"
        )
        blocks = [
            B.text(md),
            B.notice(SOURCE),
            B.chips(
                [
                    "처음부터 눅눅해",
                    "접시에 놓으면 눅눅해",
                    "겉은 바삭한데 가운데가 축축해",
                    "가루는 지금 있는 걸 쓸 거야",
                ]
            ),
        ]
        return blocks, cond
    if k == "symptom":
        md = f"{d['cause']} {d['fix']}"
        if d["code"] == "soggy_center":
            md += (
                "\n\n원인을 하나로 단정할 수는 없어요 — 해물을 많이 넣었는지, 반죽이 묽은지 알려 주시면 더 좁혀 볼게요."
            )
        out = [B.text(md)]
        if d.get("chips"):
            out.append(B.chips(d["chips"]))
        return out + [tail], cond
    if k == "mix":
        what = re.sub(r"\s+", "", d["what"])
        if cond.get("flour_only"):
            md = f"지금은 **부침가루만** 쓰시기로 해서 {what}은 넣지 않는 쪽으로 볼게요. 굽는 방법(얇게·예열·수증기 빼기)으로 맞춰 보세요."
        else:
            md = (
                f"{what}을 섞는 방법도 있지만, 지금 쓰시는 가루 제품과 반죽 상태를 모른 채 **비율을 정하지는 않을게요.** "
                "재료를 바꾼 것으로 처리하지도 않았어요. 제품 포장의 조리법에 섞는 방법이 적혀 있으면 그것을 따르는 게 가장 안전해요."
            )
        return [B.text(md), B.chips(["아니, 부침가루만으로 할래"]), tail], cond
    if k == "oil_less":
        cond["low_oil"] = True
        md = (
            "기름을 줄이는 조건과 아주 바삭한 표면은 서로 부딪힐 수 있어요. 우선 **작고 얇게** 부치고 팬을 충분히 예열해 보세요 — "
            "다만 기름을 넉넉히 쓸 때와 같은 바삭함을 약속드리지는 못해요."
        )
        return [B.text(md), B.chips(["기름 조금 더 써도 돼"]), tail], cond
    if k == "oil_more":
        cond.pop("low_oil", None)
        md = "기름 최소화 조건은 풀게요 — 기름을 전 아래에 고르게 닿을 만큼 둘러 보세요. 다른 조건은 그대로예요."
        return [B.text(md), tail], cond
    if k == "keep_flour":
        cond["keep_flour"] = True
        if d.get("only"):
            cond["flour_only"] = True
            md = "**부침가루만** 쓰는 조건으로 둘게요. 섞는 가루 없이 굽는 방법(얇게 · 팬 예열 · 수증기 빼기)으로 맞춰 보세요."
            return [B.text(md), tail], cond
        md = "새 가루를 사지 않고, **지금 가루 그대로** 굽는 방법만 맞춰 볼게요. 얇게 펴기 · 팬 예열 · 수증기 빼기부터 해 보세요."
        return [B.text(md), tail], cond
    if k == "small_pan":
        md = "팬보다 크게 만들기보다는 **작은 전 여러 장**으로 나누는 편이 뒤집기도 쉽고 가운데까지 고르게 익어요."
        return [B.text(md), B.chips(["뒤집을 때 자꾸 찢어져"]), tail], cond
    if k == "make_ahead":
        md = (
            "여러 장을 미리 만들 때는 **한 장씩 놓을 자리**부터 마련해 포개지 않게 두세요. "
            "보관·다시 데우는 시간은 확인된 자료가 없어 지금 정해 드리지 않을게요."
        )
        return [B.text(md), tail], cond
    return [B.text("어떤 점이 궁금하신지 조금만 더 알려 주세요.")], cond


def flour_only(text: str) -> bool:
    return bool(re.search(r"부침\s*가루\s*만\s*(?:으로|쓸|할)", text or ""))
