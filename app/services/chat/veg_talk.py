"""야채에 대해 묻는 말 — 쓰임별로 무엇을 넣나 · 손질 · 보관 · 차이 (2026-12-29 사용자가 준 야채 보고서).

'첨부한 보고서를 데이터에 저장하고 고객 질문에 답변에 활용해 주세요. 구글 AI 처럼 자세하게 정보를 제공하고 대화할 수 있게.'

나눈 일
- 사실은 DB 표 food_report(원본 data/food_reports/vegetable/)에만 있다. 야채·쓰임·요령을 더할 때 코드를 고치지 않는다.
- '샌드위치에 들어가는 야채는?'처럼 쓰임만 묻는 말은 자료를 묶음별로 바로 보인다 (AI 없음).
- 그 밖의 물음은 AI(food_talk)가 답하되 material() 이 고른 자료를 함께 받는다. 답의 숫자는 그 자료에 있는 것만 나간다.
- 사려는 말, 레시피, 상했는지, 얼리기, 건강 이야기는 받지 않는다 — 예전 길 그대로 간다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import mushroom_talk as _mt

TOPIC = "vegetable"
MOST = 60

_VEG = re.compile(r"야채|채소|푸성귀|(?<![가-힣])나물")
_SHOP = re.compile(
    r"찾아|구매|구입|주문|최저가|가격|시세|얼마|파는|상품|배송|장바구니|살까|살만|사고\s*싶|사\s*(?:줘|야|려)|싼|\d\s*원|만\s*원|할인"
    r"|브랜드|리뷰|후기|선물|저렴|비싸|비싼|유행|요즘|뜨는|떴|세트|밀키트|키트|믹스"
)
_PICK = re.compile(r"추천|골라|보여")  # '쌈 채소 추천해줘'는 상품, '샌드위치에 넣을 야채 추천해줘'는 물음
_PUT = re.compile(r"넣|들어가|들어갈|곁들|어울|쓰는|쓸|싸\s*먹")
_NOT = re.compile(
    r"레시피|만드는\s*(?:법|방법)|만들어|인분|먹어도|상했|상한|곰팡|싹|진물|얼려|얼리|냉동|해동|며칠|언제까지|유통기한"
    r"|키우|재배|텃밭|모종|씨앗|칩|주스|즙|착즙|튀김|버섯"
)
_WHICH = re.compile(
    r"뭐|뭘|무엇|무언|뭔|어떤|무슨|종류|추천|골라|알려|소개|있[나을어]|들어가\s*[?는요]*$|(?:야채|채소)(?:는|은|들은|요)?\s*[?]*$"
)
_NARROW = re.compile(
    r"빨간|노란|하얀|흰|보라|색|빼고|말고|없이|대신|싫|못\s*먹|아이|어린|손질|씻|세척|보관|데치|썰|순서|차이|왜|어떻게|방법|법(?![가-힣])"
)
_HOW = re.compile(
    r"보관|손질|씻|세척|헹|데치|데쳐|갈변|변색|눅눅|시들|시든|숨\s*이?\s*죽|썰|써는|다듬|물기|(?:매운|쓴|아린)\s*맛|비린내|풋내|차이|달라|다른\s*(?:점|거|건)"
    r"|(?:넣|쌓|올리|고르|먹|절이|굽|볶)는\s*(?:법|방법|순서|요령)|어떻게\s*(?:넣|쌓|고르|먹|써|쓰)|부위"
)


_GREEN = re.compile(r"파란\s*색?|파랑|초록\s*색?|푸른\s*색?|녹색")  # 초록을 파랗다고 하는 말도 그대로 알아듣는다
_MEAT = re.compile(
    r"고기|삼겹살|목살|갈비|스테이크|생선|연어|참치|새우|햄|베이컨|계란|달걀"
)  # 함께 먹을 것 (with_food)


def facts() -> dict:
    return food_report.get(TOPIC)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def names_in(text: str | None) -> list[str]:
    """문장에 적힌 야채 — 적힌 순서대로."""
    t = _t(text)
    found = [(m.start(), n) for n, v in facts()["items"].items() if (m := re.search(v["say"], t))]
    return [n for _a, n in sorted(found)]


def _lists() -> dict[str, dict]:
    return {n: v for n, v in facts()["topics"].items() if v.get("kind") == "list"}


def use_in(text: str | None) -> str | None:
    """어디에 쓰는 이야기인가 — 샌드위치·샐러드·김밥…"""
    t = _t(text)
    return next((n for n, v in _lists().items() if re.search(v["say"], t)), None)


def read(text: str | None) -> dict | None:
    """{'kind': 'list', 'use'} — 쓰임별 목록, {'kind': 'ask'} — 자료를 보고 AI 가 답할 물음, None — 맡지 않는 말."""
    t = _t(text)
    if not 4 <= len(t) <= MOST or _NOT.search(t) or _SHOP.search(t) or _mt._HEALTH.search(t) or _mt._REPORT.search(t):
        return None
    names, use = names_in(t), use_in(t)
    if use and _VEG.search(t) and _WHICH.search(t) and (not _PICK.search(t) or _PUT.search(t)):
        v = _lists()[use]
        if use != "샌드위치" and _MEAT.search(t):
            return None
        plain = not _NARROW.search(_GREEN.sub(" ", t)) and not names and not dish_in(t)
        if v.get("match"):  # '나물'·'김치'는 그것만으로 야채 이야기가 아니다
            if re.search(v["match"], t):
                return {"kind": "list" if plain else "ask", "use": use, "green": bool(_GREEN.search(t))}
        else:
            return {"kind": "list" if plain else "ask", "use": use, "green": bool(_GREEN.search(t))}
    if (names or _VEG.search(t)) and _HOW.search(t) and not re.search(r"김치", t):
        return {"kind": "ask", "use": use}
    return None


def dish_in(text: str | None, use: str | None = "샌드위치") -> dict | None:
    t = _t(text)
    return next((d for d in facts()["dishes"] if d.get("use", "샌드위치") == use and re.search(d["say"], t)), None)


def _row(name: str, use: str) -> str:
    v = facts()["items"][name]
    return f"{v['what'].split('. ')[0].rstrip('.')}. {(v.get('use') or {}).get(use) or v.get('prep') or ''}".strip()


def list_answer(use: str, outs: list[str] | None = None, green: bool = False) -> dict:
    """food_talk 의 답과 같은 꼴 — 빼 달라고 한 야채는 적지 않는다."""
    v, outs = _lists()[use], [o for o in outs or [] if o]

    def ok(text: str) -> bool:
        return not any(o in text for o in outs)

    groups = []
    for g in v["groups"]:
        rows = [
            {"name": n, "text": _row(n, use)}
            for n in g["rows"]
            if ok(n) and (not green or facts()["items"][n].get("green"))
        ]
        if rows := [r for r in rows if ok(r["text"])]:
            groups.append({"name": g["name"], "items": rows})
    lead = v["lead"] if ok(v["lead"]) else f"{use}에 어울리는 야채를 쓰임별로 나눠 봤어요."
    if green:
        first = [r["name"].split("·")[0] for n, g in enumerate(groups) for r in g["items"][: 1 if n else 2]]
        if not first:
            return list_answer(use, outs)
        lead = f"{use}에 넣는 초록 야채로는 **{', '.join(first[:5])}**{_mt._jong(first[:5][-1]) and '을' or '를'} 많이 써요. 식감과 향이 달라서 두세 가지를 섞으면 맛이 단조롭지 않아요."
    ask = {"q": v["ask"]["q"], "choices": [c for c in v["ask"]["choices"] if ok(c)]}
    return {
        "topic": f"{use} 야채", "foods": [f for f in v.get("foods") or [] if ok(f) and (not green or facts()["items"].get(f, {}).get("green"))], "answer": lead, "groups": groups, "points": [], "steps": [],
        "tip": " ".join(x for x in v.get("tips") or [] if ok(x)), "next": [n for n in v.get("next") or [] if ok(n)][:3], "ask": ask,
    }  # fmt: skip


def dish_answer(text: str | None, outs: list[str] | None = None) -> dict | None:
    """'어떤 샌드위치를 만드세요?'에 고른 것 — AI 가 안 될 때 자료만으로 답한다."""
    d, outs = dish_in(text), [o for o in outs or [] if o]
    if d is None or any(o in d["veg"] + d["why"] for o in outs):
        return None
    return {
        "topic": f"{d['name']} 야채", "foods": [n for n in re.split(r"[, ]+", d["veg"]) if n in facts()["items"]][:4],
        "answer": f"**{d['name']}**에는 **{d['veg']}** 조합이 잘 어울려요. {d['why']}", "groups": [], "steps": [],
        "points": [{"name": "넣는 순서", "text": facts()["topics"]["쌓는 순서"]["facts"][0]}, {"name": "덜 눅눅하게", "text": facts()["topics"]["눅눅함"]["facts"][1]}],
        "tip": facts()["topics"]["쌓는 순서"]["facts"][3], "next": ["샌드위치 빵 눅눅하지 않게 하는 법", "샌드위치 야채 물기 빼는 법"], "ask": None,
    }  # fmt: skip


def material(text: str | None, topic: str | None = None, most: int = 1900) -> list[str]:
    """이 물음에 답할 때 볼 자료 문장들. 야채 이야기가 아니면 빈 목록.

    topic: 바로 앞 이야기 — '닭가슴살 샌드위치'처럼 되물음에 답한 짧은 말도 앞의 야채 이야기로 읽는다."""
    t, before = _t(text), _t(topic)
    names, use = names_in(t), use_in(t) or use_in(before)
    hows = [(n, v) for n, v in facts()["topics"].items() if v.get("kind") != "list" and re.search(v["say"], t)]
    about = _VEG.search(before) or use == "샌드위치"
    dish = dish_in(t, use) if about or _VEG.search(t) else None
    # '드레싱은 뭐가 어울려?'에 야채 자료를 주니 드레싱은 말하지 않고 야채 이야기만 했다 — 이 물음이 야채 이야기일 때만
    if not (names or _VEG.search(t) or dish or (hows and about)):
        return []
    rows: list[str] = []
    if dish:
        rows.append(f"{dish['name']}에 어울리는 야채: {dish['veg']}. {dish['why']}")
        if use == "샌드위치":
            hows += [(n, v) for n, v in facts()["topics"].items() if n == "쌓는 순서" and (n, v) not in hows]
    for p in facts()["pairs"]:
        if set(p["of"]) <= set(names):
            rows.append(f"{' 와 '.join(p['of'])}: {p['say']} {p['pick']}".replace("**", ""))
    for _n, v in hows[:3]:
        if not v.get("only") or use in v["only"]:
            # 양상추를 물었는데 '오이는 가장 찬 안쪽을 피해요'를 주니 AI 가 양상추 이야기로 읽었다 — 다른 야채만 말하는 문장은 뺀다
            rows += [x for x in v["facts"] if not names or not (has := names_in(x)) or set(has) & set(names)]
    for n in names[:4]:
        v = facts()["items"][n]
        uses = [f"{k}: {x}" for k, x in (v.get("use") or {}).items() if not use or k == use]
        rows.append(" ".join([f"{n}: {v['what']}", *uses[:4], *(v[k] for k in ("prep", "keep") if v.get(k))]))
    if use and not names:
        v = _lists()[use]
        rows += [f"{n}: {_row(n, use)}" for g in v["groups"] for n in g["rows"]]
        rows += [x.replace("**", "") for x in v.get("tips") or []]
    out, size = [], 0
    for r in dict.fromkeys(rows):
        if (size := size + len(r)) > most:
            break
        out.append(r)
    return out
