"""남은 팥죽·새알심 상담 — 보관 · 굳은 것 보완 · 다음 반죽 (2026-12-14 사용자 요청 · GPT 검토).

같은 보관 글을 통째로 내보내지 않고, 조리 대화 구조(① 읽기 → ② 기억 → ③ 필요한 정보 → ④ 지식 카드 → ⑤ 계획
→ ⑥ 문장 → ⑦ 최종 검사)대로 지금 상태에 맞는 카드 하나를 고른다.

근거 (사용자가 준 자료 3건 · 2026-12-14 확인):
- 식약처 안전조리 요령(블로그 인용): 조리한 음식은 가급적 2시간 이내, 냉장 5℃ 이하, 냉동 영하 18℃ 이하.
- 보관 요령(보조 자료 공통): 얕은 용기에 나눠 빨리 식히기 · 한 번 먹을 만큼 소분 · 날짜 적기 · 새알심은 따로 두면
  덜 퍼짐 · 데울 때 물을 조금씩 넣고 저어 가며 가운데까지 끓이기 · 한 번 데운 것은 다시 보관하지 않기 ·
  시큼한 냄새·거품·끈적한 실·곰팡이는 버리기. 냉장 며칠·냉동 몇 달 같은 **팥죽 공식 기간은 확인되지 않았다**(자료가 밝힘).
- 식품안전나라 팥죽 조리법: 찹쌀가루를 끓는 물로 익반죽해 1.5cm 정도로 빚는다 — **물 양은 없다** → 비율을 지어내지 않는다.
하지 않는 것: 기름 코팅을 필수 단계로 · 물 '종이컵 반 컵' 같은 고정량 · '2~3분이면 처음처럼' 같은 복구 보장 ·
근거 없는 익반죽 비율 · 재가열 온도 숫자(자료마다 달라 쓰지 않음).
"""

from __future__ import annotations

import re
from typing import Any

DISH_RX = re.compile(r"(?:동지\s*)?(?:단)?팥죽|새알심|옹심이|새알")

# ── ① 읽기 ─────────────────────────────────────────────
_STORAGE = [
    (
        "room_long",
        re.compile(
            r"(?:밤새|하룻밤|밤새도록|아침까지|하루\s*종일|반나절)\s*.{0,8}(?:실온|밖|베란다|상온|식탁|냄비째|그냥)"
            r"|(?:실온|상온|베란다|밖)\S*\s*(?:에|에서)?\s*(?:밤새|하룻밤|하루|반나절|오래)"
        ),
    ),
    ("freezer", re.compile(r"냉동")),
    ("fridge", re.compile(r"냉장")),
    ("room", re.compile(r"실온|상온|식탁\s*위")),
]
_FIX_STORAGE = re.compile(r"(냉장|냉동|실온)\s*(?:이|가)?\s*아니(?:고|라)\s*(냉장|냉동|실온)")
_PROMPT = re.compile(r"바로\s*(?:소분|나눠|냉장|냉동|넣)|식혀서\s*바로|금방\s*(?:냉장|넣)|오래\s*안\s*두")
_MIXED = [
    (
        "mixed",
        re.compile(
            r"(?:이미|벌써|다)?\s*섞였|섞여\s*(?:있|버렸)|같이\s*(?:들어|넣어|있)|죽\s*(?:안|속)에\s*(?:있|들어)|섞인\s*채"
        ),
    ),
    ("apart", re.compile(r"따로\s*(?:건져|담|두|있|보관)|건져\s*(?:놨|뒀|두었)|분리(?:했|해\s*뒀)")),
]
_SYMPTOMS = [
    (
        "center_hard",
        re.compile(r"(?:가운데|속|중심|심)\S*\s*(?:만|은|이)?\s*(?:아직|여전히)?\s*(?:딱딱|단단|굳|안\s*풀)"),
    ),
    ("ball_hard", re.compile(r"새알\S*\s*(?:도|이|은|가)?\s*(?:딱딱|단단|굳|질겨)")),
    ("thick", re.compile(r"(?:죽|팥죽)\S*\s*(?:도|이|은)?\s*(?:뻑뻑|되직|굳었|굳어|떡\s*졌|걸쭉)|뻑뻑")),
    ("cracked", re.compile(r"갈라|금\s*이\s*가|부서")),
    ("mushy", re.compile(r"(?:새알\S*|옹심이)\s*(?:이|가)?\s*(?:퍼졌|풀어졌|흐물)")),
    ("ball_hard", re.compile(r"(?<!안\s)(?<!안)(?:딱딱|단단|굳었|굳어)(?!\S*지게)")),  # 무엇이 굳었는지 없이 '딱딱해'
]
_STORED = re.compile(r"냉장했|냉동했|얼렸|넣어\s*(?:뒀|놨|두었)")
_GOAL = [
    (
        "next_dough",
        re.compile(
            r"다음(?:에|번)\S*\s*.{0,12}(?:반죽|빚|만들)|반죽\s*(?:비율|요령|방법|법)|익반죽|덜\s*딱딱해지게\s*반죽"
        ),
    ),
    ("store", re.compile(r"보관|남았는데|남은\s*(?:팥죽|죽)|내일\s*먹|며칠|얼려\s*둘|냉동해\s*둘")),
    ("eat_now", re.compile(r"지금\s*(?:먹|데워)|데워\s*먹|어떻게\s*먹|먹으려|먹을래")),
]
_DONE = re.compile(r"(?:지금\s*것|이번\s*것|이건)\S*\s*(?:은|는)?\s*(?:해결|괜찮아졌|됐)")
_FLOUR = [
    ("wet", re.compile(r"습식|방앗간|물\s*불린|젖은|냉동\s*찹쌀가루")),
    ("dry", re.compile(r"건식|마른\s*찹쌀가루|마트에서\s*산|시판\s*찹쌀가루|봉지\s*찹쌀가루")),
]
_GRAMS = re.compile(r"(?:가루|찹쌀가루)\S*\s*(?:는|은|이)?\s*(\d{2,4})\s*(?:g|그램)|(\d{2,4})\s*(?:g|그램)")
_COND = [
    ("no_oil", re.compile(r"기름\S*\s*(?:은|는)?\s*(?:쓰기\s*싫|안\s*쓸|빼고|없이|싫)")),
    ("microwave_only", re.compile(r"전자\s*레인지(?:만|밖에)|레인지만")),
    ("pot", re.compile(r"냄비(?:에|로)\s*(?:데우|끓이)|냄비에서")),
    ("microwave", re.compile(r"전자\s*레인지(?:에|로)\s*(?:데우|돌리)|레인지(?:에|로)\s*(?:데우|돌리)")),
]
_TRIED = [
    ("water", re.compile(r"물\S*\s*(?:을|를|은|도)?\s*(?:더|조금|좀)?\s*(?:넣었|부었|넣어\s*봤)")),
    ("reheat", re.compile(r"(?:다시|한\s*번\s*더)\s*(?:데웠|끓였)|데워\s*봤")),
]


def is_topic(text: str | None, state: dict | None = None) -> bool:
    """이 상담이 맡는 말인가 — 문장에 팥죽·새알심이 있거나, 앞 차례가 이 상담일 때."""
    if DISH_RX.search(text or ""):
        return True
    note = (state or {}).get("cook_note") or {}
    return note.get("group") == "porridge"


def read(text: str | None) -> dict[str, Any]:
    t = " ".join((text or "").split())
    r: dict[str, Any] = {}
    if m := _FIX_STORAGE.search(t):
        r["storage"] = {"냉장": "fridge", "냉동": "freezer", "실온": "room"}[m.group(2)]
        r["correction"] = True
    elif st := next((k for k, rx in _STORAGE if rx.search(t)), None):
        r["storage"] = st
    if _PROMPT.search(t):
        r["prompt_chill"] = True
    if mx := next((k for k, rx in _MIXED if rx.search(t)), None):
        r["mixed"] = mx
    if sy := list(dict.fromkeys(k for k, rx in _SYMPTOMS if rx.search(t))):
        if "center_hard" in sy and "ball_hard" in sy:
            sy.remove("ball_hard")
        r["symptoms"] = sy
    if _STORED.search(t):
        r["stored"] = True  # 이미 보관했다 — 앞으로 보관할 일이 아니라 보관 뒤 상태
    if _DONE.search(t):
        r["resolved_now"] = True
    if g := next((k for k, rx in _GOAL if rx.search(t)), None):
        r["goal"] = g
    if fl := next((k for k, rx in _FLOUR if rx.search(t)), None):
        r["flour"] = fl
    if (m := _GRAMS.search(t)) and ("가루" in t or r.get("flour")):
        r["flour_g"] = int(m.group(1) or m.group(2))
    if cond := [k for k, rx in _COND if rx.search(t)]:
        r["cond"] = cond
    if tried := [k for k, rx in _TRIED if rx.search(t)]:
        r["tried"] = tried
    if re.search(r"내일|오늘\s*저녁|이따|모레", t):
        r["when"] = "soon"
    elif re.search(r"며칠|오래|일주일|한\s*달|두고\s*먹", t):
        r["when"] = "later"
    if re.search(r"비율|몇\s*(?:g|그램|ml|컵)|얼마나\s*넣", t):
        r["asks_ratio"] = True
    return r


# ── ② 기억 ─────────────────────────────────────────────
def merge(note: dict | None, r: dict) -> tuple[dict, list[str]]:
    """새 정보는 더하고 정정은 바꾼다 — (새 기록, 바뀐 칸들)."""
    n = dict(note or {})
    n.setdefault("dish", "팥죽")
    n["group"] = "porridge"
    changed = []
    for k in ("storage", "mixed", "goal", "flour", "flour_g", "when"):
        if r.get(k) is not None and n.get(k) != r[k]:
            n[f"prev_{k}"] = n.get(k)
            n[k] = r[k]
            changed.append(k)
    if r.get("prompt_chill"):
        n["prompt_chill"] = True
        changed.append("prompt_chill")
    if r.get("stored"):
        n["stored"] = True
    for k in ("symptoms", "cond", "tried"):
        if r.get(k):
            n[k] = list(dict.fromkeys([*(n.get(k) or []), *r[k]]))
            changed.append(k)
    if "center_hard" in (r.get("symptoms") or []):
        n["symptoms"] = [s for s in n["symptoms"] if s != "ball_hard"]  # 새알심 전체 → 가운데만으로 좁힘
    if r.get("resolved_now"):
        n["resolved_now"] = True
        n["goal"] = r.get("goal") or "next_dough"
        changed.append("goal")
    if r.get("storage") == "freezer" and n.get("prev_storage") == "fridge" or r.get("correction"):
        changed.append("storage_fix")
    return n, changed


# ── ③④⑤ 계획 ───────────────────────────────────────────
def plan(n: dict, r: dict) -> dict[str, Any]:
    """카드 하나와 물을 칸 하나(또는 없음). 안전이 먼저, 그다음 지금 목적."""
    asked = set(n.get("asked_all") or [])
    if n.get("storage") == "room_long":
        return {"card": "safety", "ask": None}
    goal = n.get("goal")
    if goal == "next_dough" or r.get("asks_ratio"):
        if not n.get("flour") and "flour" not in asked:
            return {"card": "dough", "ask": "flour"}
        return {"card": "dough", "ask": None}
    hard = set(n.get("symptoms") or []) & {"ball_hard", "center_hard", "thick", "cracked"}
    if hard and goal == "store" and not n.get("stored"):
        hard = set()  # '안 딱딱해지게 보관' — 앞으로의 보관
    if hard or goal == "eat_now":
        if not n.get("prompt_chill") and n.get("storage") != "freezer" and "prompt_chill" not in asked:
            return {"card": "recover", "ask": "prompt_chill"}
        if "center_hard" in hard and "water" in (n.get("tried") or []) and not _method(n) and "method" not in asked:
            return {"card": "center", "ask": "method"}
        return {
            "card": "center" if "center_hard" in hard and "water" in (n.get("tried") or []) else "recover",
            "ask": None,
        }
    if not n.get("mixed") and "mixed" not in asked:
        return {"card": "store", "ask": "mixed"}
    return {"card": "store", "ask": None}


def _method(n: dict) -> str | None:
    c = set(n.get("cond") or [])
    return "microwave" if c & {"microwave", "microwave_only"} else "pot" if "pot" in c else None


ASK = {
    "mixed": ("새알심은 이미 죽에 섞여 있나요, 따로 남아 있나요?", ["이미 섞였어", "새알심은 따로 있어"]),
    "prompt_chill": (
        "끓인 뒤 오래 실온에 두지 않고 바로 냉장하셨나요?",
        ["응, 바로 소분해서 냉장했어", "밤새 실온에 뒀어"],
    ),
    "method": ("지금 냄비에서 데우고 계신가요, 전자레인지를 쓰고 계신가요?", ["냄비에서 데워", "전자레인지로 데워"]),
    "flour": (
        "마른(건식) 찹쌀가루인가요, 습식(방앗간) 찹쌀가루인가요?",
        ["마트에서 산 마른 찹쌀가루야", "방앗간 습식 찹쌀가루야"],
    ),
}


# ── ⑥ 문장 ─────────────────────────────────────────────
def compose(n: dict, r: dict, p: dict, changed: list[str]) -> tuple[str, list[str]]:
    """(답 문장, 버튼). 새로 말한 사실을 먼저 받고 → 지금 할 일 → 이유·한계 → 질문 0~1개."""
    lines: list[str] = []
    card = p["card"]
    ack = _ack(n, r, changed)
    if ack:
        lines.append(ack)
    if card == "safety":
        lines.append(
            "**밤새 실온에 둔 팥죽은 다시 끓여 드시는 것을 권하지 않아요.** 식약처 안전조리 요령은 조리한 음식을 "
            "가급적 2시간 안에 먹도록 안내하고, 큰 냄비째 두면 가운데가 늦게 식어 상하기 쉬워요. 다시 끓여도 "
            "식감보다 안전이 먼저라, 이번 것은 아깝더라도 버리시는 쪽이 안전해요."
        )
        lines.append(
            "다음에 남으면 먹을 몫을 덜고 나머지는 **얕은 용기 여러 개에 나눠** 김을 뺀 뒤 바로 냉장(5℃ 이하)이나 "
            "냉동(영하 18℃ 이하)해 주세요."
        )
        return "\n\n".join(lines), ["다음 보관 방법 알려줘"]
    if card == "store" and p.get("ask") == "mixed":
        lines.append(
            "남은 팥죽의 식감을 지키고 싶으신 거군요. 새알심이 죽에 섞여 있는지에 따라 보관 방법이 조금 달라져요."
        )
    elif card == "store":
        if n.get("mixed") == "mixed":
            lines.append(
                "이미 섞였다면 새알심을 일부러 건져 내려고 오래 손대기보다, **한 번 먹을 만큼 얕은 용기에 소분**해 "
                "김을 빼고 바로 냉장하는 쪽으로 볼게요."
            )
        elif n.get("mixed") == "apart":
            lines.append(
                "새알심이 따로 있으면 그대로 **따로 담아** 두세요. 죽 속에 오래 있으면 불어 퍼지기 쉬워요. "
                "죽은 얕은 용기에 소분해 김을 빼고 바로 냉장해 주세요."
            )
        else:
            lines.append(
                "남은 팥죽은 **먹을 몫을 먼저 덜고**, 나머지는 얕은 용기 여러 개에 나눠 김을 뺀 뒤 바로 냉장해 주세요. "
                "큰 냄비째 두면 가운데가 늦게 식어요."
            )
        if n.get("when") == "soon":
            lines.append(
                "내일 드실 거면 냉장(5℃ 이하)으로 충분해요. 데울 때 농도와 **새알심 가운데 상태**를 함께 봐 주세요."
            )
        else:
            lines.append(
                "며칠 안에 다 못 드실 양은 처음부터 **한 번 먹을 만큼 나눠 냉동**하고 날짜를 적어 두세요. 냉장은 5℃ 이하, "
                "냉동은 영하 18℃ 이하가 기준이에요. 팥죽만의 공식 보관 기간은 따로 확인되지 않아, 오래된 것부터 드세요."
            )
        lines.append(
            "새알심은 차가워지면 어느 정도 단단해져요 — 데울 때 **가운데까지** 충분히 데우면 한결 나아지지만, "
            "갓 만든 식감으로 완전히 돌아오지는 않을 수 있어요."
        )
    elif card == "recover":
        if n.get("storage") == "freezer" and p.get("ask") is None:
            lines.append("냉동한 것은 전날 냉장실로 옮겨 천천히 녹인 뒤 데우면 맛이 덜 변해요.")
        lines.append(
            "먹을 만큼만 덜어 **물을 조금씩 섞으며** 약불에서 저어 가며 데워 보세요. 양을 모르니 한 번에 많이 붓지 말고, "
            "농도를 보며 더해 주세요. 바닥이 눋지 않게 저어 주고, **새알심 가운데까지** 충분히 뜨거워졌는지 확인해 주세요."
            if n.get("prompt_chill") or n.get("storage") == "freezer" or p.get("ask") != "prompt_chill"
            else f"{_what_hard(n)} 굳었군요. **지금 드실 분량을 보완하는 방법**부터 볼게요."
        )
        if p.get("ask") is None:
            lines.append(
                "한 번 데운 팥죽은 다시 보관하지 말고 그때 드세요. 다시 데워도 처음 식감으로 완전히 돌아오지 않을 수 있어요."
            )
    elif card == "center":
        m = _method(n)
        lines.append(
            "죽의 농도는 조절됐지만 새알심 **가운데**는 아직 단단하군요. 물만 계속 더하기보다 가운데까지 데워졌는지가 먼저예요."
        )
        if m == "microwave":
            lines.append(
                "전자레인지라면 **덮개를 덮고**, 중간에 한 번 꺼내 저어 주거나 새알심 위치를 바꿔 다시 데워 주세요. "
                "큰 새알심은 반으로 잘라 데우면 가운데까지 고르게 데워져요."
            )
        elif m == "pot":
            lines.append(
                "냄비라면 약불에서 뚜껑을 덮고 저어 가며 조금 더 데워 주세요. 큰 새알심은 반으로 잘라 넣으면 "
                "가운데까지 빨리 데워져요."
            )
        if p.get("ask") is None:
            lines.append("그래도 가운데가 단단하면 처음 식감으로 되돌리기는 어려워요.")
    elif card == "dough" and changed == ["flour_g"] and n.get("card") == "dough":
        lines.append(
            f"가루 {n['flour_g']}g은 확인했어요. 다만 제품을 모르면 가루마다 수분이 달라 **물 양 하나로 성공을 "
            "보장하기는 어려워요.** 앞서 말씀드린 대로 끓는 물을 조금씩 넣어 귓불처럼 말랑하고 갈라지지 않을 때 "
            "멈추는 방법이 가장 안전해요. 포장 안내가 있으면 그 물 양을 먼저 따르세요."
        )
    elif card == "dough":
        lines.append(_dough(n, r))
    q = None
    if p.get("ask"):
        q, chips = ASK[p["ask"]]
        lines.append(f"**{q}**")
        return "\n\n".join(lines), chips
    return "\n\n".join(lines), ["지금 조건 정리해 줘"]


def _what_hard(n: dict) -> str:
    sy = set(n.get("symptoms") or [])
    if "thick" in sy and sy & {"ball_hard", "center_hard"}:
        return "죽과 새알심이 함께"
    return "죽이" if "thick" in sy else "새알심이"


def _ack(n: dict, r: dict, changed: list[str]) -> str:
    if "storage_fix" in changed and n.get("storage") == "freezer":
        return "냉장이 아니라 **냉동**이었군요. 그럼 데우기 전에 녹이는 것부터 볼게요."
    if r.get("resolved_now"):
        return "지금 것은 해결됐군요. 그럼 **다음 반죽**으로 넘어갈게요."
    if r.get("prompt_chill"):
        return "바로 소분해서 냉장하셨군요."
    if "center_hard" in (r.get("symptoms") or []) and "water" in (r.get("tried") or []):
        return ""
    if r.get("mixed") == "mixed" and r.get("goal") == "store":
        return ""
    if "no_oil" in (r.get("cond") or []):
        return "기름은 쓰지 않을게요."
    return ""


def _dough(n: dict, r: dict) -> str:
    fl, g = n.get("flour"), n.get("flour_g")
    if not fl:
        lead = (
            "이번 것은 데워 드시고, 다음 반죽은 따로 맞추면 돼요. "
            if n.get("symptoms") and not n.get("resolved_now")
            else ""
        )
        return lead + "익반죽 물 양은 **가루가 마른 것인지 젖은 것인지**에 따라 크게 달라져요."
    base = (
        "새알심은 찹쌀가루를 **끓는 물로 익반죽**해 빚어요. 저희가 검토한 배합에는 물 양이 정해져 있지 않아, "
        "숫자 하나로 맞추지 않을게요."
    )
    if fl == "wet":
        how = (
            "습식(방앗간) 가루는 이미 물기를 머금고 있어서 마른 가루보다 물이 **훨씬 적게** 들어가요. 마른 가루용 비율을 "
            "그대로 쓰면 질어질 수 있어요. 끓는 물을 아주 조금씩 넣으며 뭉쳐지는 정도를 보세요."
        )
    else:
        how = (
            "마른(건식) 가루라면 **포장에 적힌 익반죽 물 양**을 먼저 따르세요. 안내가 없으면 끓는 물을 조금씩 넣어 "
            "주걱으로 섞고, 손으로 치대어 **귓불처럼 말랑하고 갈라지지 않을 때** 멈추면 돼요. 갈라지면 물을 조금, "
            "질면 가루를 조금 더해 주세요."
        )
    amt = f" 가루 {g}g은 확인했어요 — 물 양은 위처럼 조금씩 맞춰 주세요." if g else ""
    return f"{base}\n\n{how}{amt}\n\n크기를 작게(1.5cm 안팎) 빚으면 가운데까지 고르게 익고, 어르신께 드리기도 안전해요."


# ── ⑦ 최종 검사 ────────────────────────────────────────
def violations(md: str, n: dict, r: dict) -> list[str]:
    """답이 손님 조건·이미 한 시도·안전 원칙을 어기지 않는지 — 시험과 실행에서 같이 쓴다."""
    out = []
    if "no_oil" in (n.get("cond") or []) and re.search(r"기름\S*\s*(?:을|를)?\s*(?:바르|두르|코팅|묻)", md):
        out.append("기름 쓰지 않기 조건 위반")
    if n.get("storage") == "room_long" and re.search(r"다시\s*끓여\s*(?:드세요|먹으면)", md):
        out.append("실온 방치 음식에 재가열 권함")
    if n.get("mixed") == "mixed" and re.search(r"반드시\s*(?:분리|따로)|건져\s*따로\s*보관하세요", md):
        out.append("이미 섞인 것에 분리 강요")
    if re.search(r"종이컵|\d+\s*(?:ml|mL|컵)\s*(?:의\s*)?물", md):
        out.append("근거 없는 물 고정량")
    if (
        re.search(r"처음처럼\s*(?:돌아|복구)|완벽하게\s*(?:돌아|복구)", md)
        and "않을 수" not in md
        and "어려워" not in md
    ):
        out.append("복구 보장")
    if re.search(r"\d+\s*:\s*\d+|물\s*\d+\s*(?:g|ml)", md) and n.get("card") == "dough":
        out.append("검토되지 않은 익반죽 비율")
    if (
        "center_hard" in (n.get("symptoms") or [])
        and "water" in (n.get("tried") or [])
        and re.search(r"물을\s*조금씩\s*(?:섞|더|넣)", md)
    ):
        out.append("해 본 물 추가를 되풀이")
    return out


def answer(text: str, note: dict | None) -> tuple[str, list[str], dict, dict]:
    """한 차례 — (답, 버튼, 새 기록, 계획). 검사에 걸린 문장은 빼고, 남은 것이 없으면 한계를 말한다."""
    r = read(text)
    n, changed = merge(note, r)
    p = plan(n, r)
    md, chips = compose(n, r, p, changed)
    n = dict(n, card=p["card"])
    bad = violations(md, n, r)
    if bad:
        md = (
            "\n\n".join(x for x in md.split("\n\n") if not violations(x, n, r))
            or "말씀하신 조건 안에서 더 권할 만한 방법은 마땅치 않아요."
        )
    if p.get("ask"):
        n["asked_all"] = list(dict.fromkeys([*(n.get("asked_all") or []), p["ask"]]))
    n["asked"] = p.get("ask")
    return md, chips, n, dict(p, violations=bad)
