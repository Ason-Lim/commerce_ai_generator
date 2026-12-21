"""구체 품명 + '먹는 법·보관·곁들일 음료' 질문 (2026-12-21 사용자 시험 PDF '요즘 뜨는 화과자, 맛있게 먹는 법 알려줘').

처음(오후)에는 '요즘 뜨는'이 문장 전체를 덮어 화과자는 사라지고 일반 트렌드 간식 상품 6개가 나왔다.
그래서 대상(화과자)을 지키고 선물 추천을 되묻게 했는데, 같은 날 저녁 사용자가 구글 답('화과자 맛있게 먹는 법')을
견주어 보냈다 — 묻는 말(먹는 법)에 답하지 않고 선물로 돌린 것이 빈틈이었다.

지금은 물은 것에 먼저 답한다 (사람이 확인한 일반 안내 · AI 호출 없음 · 상품 카드 없음):
- 먹는 법: 냉기 빼기 · 한입 크기 · 쌉싸름한 차/달지 않은 커피
- 보관: 포장 표시가 먼저 · 며칠 안이면 밀폐 냉장 · 오래 두려면 포장째 냉동
- 해동: 포장의 해동 방법이 먼저 · 냉장실에서 천천히
구글 답의 '냉장 20분~1시간'·'2~3시간 전 해동' 같은 시간 숫자는 블로그 경험담이라 옮기지 않는다
(제품·앙금마다 다르다 — 근거 없는 숫자 금지). 블로그·영상 이름, '가장 맛있다' 같은 단정도 옮기지 않는다.
선물 추천은 끝에 한 줄로만 묻는다 (화과자는 선물로 많이 찾는다 — 사용자 설명).
'요즘 뜨는'은 확인하지 않은 배경이라 단정하지 않는다.
"""

from __future__ import annotations

import re

ITEMS = {
    "화과자": {
        "what": "꽃·계절 모양으로 빚은 앙금 과자",
        "eat": (
            "냉장·냉동해 두었다면 먹기 전에 꺼내 **찬 기운을 빼고** 드세요. 너무 차가우면 앙금 맛과 부드러운 식감이 덜 느껴져요.",
            "앙금이 달아서 작은 포크나 칼로 **한입 크기로 나눠** 드시면 덜 물려요.",
        ),
        "drink": (
            "**녹차·말차·호지차**처럼 쌉싸름한 차가 단맛을 잡아 줘서 잘 어울려요.",
            "커피라면 **블랙커피·아메리카노**처럼 달지 않은 쪽이 좋아요.",
        ),
        "store": (
            "보관 방법과 기한은 제품·앙금마다 달라요. **포장에 적힌 보관 방법과 소비기한**을 먼저 따르세요.",
            "며칠 안에 드실 거면 포장한 채(또는 밀폐해서) 냉장, 오래 두실 거면 포장째 냉동하는 경우가 많아요.",
        ),
        "thaw": (
            "냉동으로 받으셨다면 **포장에 적힌 해동 방법**을 먼저 따르세요.",
            "따로 적혀 있지 않으면 냉장실에서 천천히 녹인 뒤 드시기 전에 잠시 실온에 두면 식감이 덜 무너져요.",
        ),
        "ask": "선물로 찾으시면 예쁜 화과자 세트도 골라 드릴게요.",
        "yes": "선물용 화과자 추천해 줘",
    },
}
TOPICS = ("eat", "drink", "store", "thaw")
STAGES = ("item_frame", "more_item")    # 이 차례들 바로 뒤에는 품명 없이 묻는 말도 화과자 이야기로 잇는다
HEAD = {"eat": "먹는 법", "drink": "어울리는 음료", "store": "보관", "thaw": "해동"}
CHIP = {"eat": "{n} 맛있게 먹는 법", "drink": "{n}랑 어울리는 음료", "store": "{n} 보관은 어떻게 해?", "thaw": "냉동 {n} 해동은?"}
NOTE = "일반적으로 알려진 방법이에요. 제품마다 다를 수 있으니 포장 표시를 함께 봐 주세요."

_EAT = re.compile(r"먹는\s*(?:법|방법)|맛있게\s*(?:먹|즐)|어떻게\s*(?:먹|즐)|먹으면\s*좋|먹는\s*쪽")
_DRINK = re.compile(r"곁들|어울리는\s*(?:음료|차|커피)|(?:음료|차|커피)\S{0,3}\s*(?:뭐|어울|같이|랑|하고)|궁합")
_STORE = re.compile(r"보관")
_THAW = re.compile(r"해동|냉동\S{0,4}\s*(?:받|왔|샀|인데|이면|이라)|녹여|녹이")
_TREND = re.compile(r"요즘|유행|뜨는|인기|핫한|화제|많이\s*보이")
_NOT = re.compile(r"레시피|만드는|만들|사고\s*싶|가격|얼마|살래|살\s*거|살\s*만|제품|상품|추천|골라|찾아|보여|선물|파는")
# '사는 곳 말고 먹는 쪽으로' — 사지 않겠다는 말은 상품 요청이 아니다
_NOT_BUY = re.compile(r"(?:사는|살|파는)\s*(?:곳|데|거)\s*말고")


def _topics(t: str) -> list[str]:
    got = [k for k, rx in (("thaw", _THAW), ("store", _STORE), ("drink", _DRINK), ("eat", _EAT)) if rx.search(t)]
    return sorted(got, key=TOPICS.index)


def read(text: str) -> dict | None:
    """{'item', 'topics', 'trend'} — 품명과 먹는 법·보관·해동·음료 질문이 함께 있을 때만."""
    t = " ".join((text or "").split())
    if not t or len(t) > 80:
        return None
    asks = _topics(t)
    if not asks or _NOT.search(_NOT_BUY.sub(" ", t)):
        return None
    for name in ITEMS:
        if name in t:
            return {"item": name, "topics": asks, "trend": bool(_TREND.search(t))}
    return None


def follow(text: str, prev: dict | None) -> dict | None:
    """화과자 이야기 바로 뒤 — 품명 없이 '보관은?'·'냉동으로 받았어'·'차는 뭐가 어울려?'."""
    if not prev or prev.get("item") not in ITEMS:
        return None
    t = " ".join((text or "").split())
    if not t or len(t) > 50:
        return None
    if got := read(t):
        return got
    if _NOT.search(_NOT_BUY.sub(" ", t)):
        return None
    asks = _topics(t)
    return {"item": prev["item"], "topics": asks, "trend": False} if asks else None


def answer(got: dict) -> tuple[str, list[str]]:
    it = ITEMS[got["item"]]
    asks = list(got.get("topics") or ["eat"])
    if asks == ["eat"]:     # 먹는 법만 물으면 곁들일 음료까지 (구글 답과 같은 범위)
        asks = ["eat", "drink"]
    parts = []
    for k in asks:
        parts.append(f"**{HEAD[k]}**\n" + "\n".join(f"- {line}" for line in it[k]))
    md = f"**{got['item']}**({it['what']}) {'·'.join(HEAD[k] for k in asks)} 안내예요.\n\n" + "\n\n".join(parts) + f"\n\n{NOTE}"
    if got.get("trend"):
        md += "\n\n'요즘 뜨는지'는 지금 자료로 확인하지 못해서 그렇다고 말씀드리지 않았어요."
    md += f"\n\n{it['ask']}"
    rest = [CHIP[k].format(n=got["item"]) for k in TOPICS if k not in asks and k != "thaw"]
    return md, [it["yes"], *rest[:2]]


def told(prev: dict | None, got: dict) -> dict:
    """지금까지 말한 부분을 모은 기록 — '더 알려 줘'가 같은 말을 되풀이하지 않게."""
    said = list((prev or {}).get("topics") or []) if (prev or {}).get("item") == got["item"] else []
    asks = list(got.get("topics") or [])
    if asks == ["eat"]:
        asks.append("drink")
    return {"item": got["item"], "topics": [k for k in TOPICS if k in said or k in asks], "trend": False}


def more(prev: dict) -> tuple[str, list[str]] | None:
    """'더 알려 줄 거 있어?' — 아직 말하지 않은 부분을 잇는다. 다 말했으면 남은 것을 솔직히."""
    if not prev or prev.get("item") not in ITEMS:
        return None
    said = set(prev.get("topics") or [])
    if said == {"eat"}:
        said |= {"drink"}
    left = [k for k in TOPICS if k not in said]
    if left:
        return answer({"item": prev["item"], "topics": left})
    it = ITEMS[prev["item"]]
    md = (f"**{prev['item']}** 먹는 법·음료·보관·해동은 말씀드렸어요. 종류(만쥬·양갱 등)마다 다른 점은 확인된 자료가 없어 "
          f"따로 말씀드리지 않을게요. 갖고 계신 제품의 포장 표시를 알려 주시면 거기에 맞춰 볼게요. {it['ask']}")
    return md, [it["yes"]]
