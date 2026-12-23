"""집에 있는 재료로 해 먹는다는 말 — 가진 것·없는 것·사람·도구를 적고, 상품은 찾지 않는다 (2026-12-22 측정).

측정에서 '스테이크 둘이. 부채살 두 장 합쳐 450g 있고 버터는 없어'에 스테이크 상품을 내고, 이어지는 다섯 차례를 못 알아들었다.

- 말한 것만 적는다. '두 장 합쳐 450g'을 한 장 225g으로 나누지 않고, 두께를 짐작하지 않는다
- 사람마다 다른 익힘은 따로 적고, 말하지 않은 사람 것은 미정으로 둔다
- 겉색이나 속 색으로 안전하다고 하지 않는다. 굽는 시간을 지어내지 않는다
상태: state['own'] = {dish, people, have[], none[], tools[], notes[], unknown[], no_buy[]}. 검색·AI 호출 없음.
"""

from __future__ import annotations

import re

_NUM = {"한": 1, "혼자": 1, "하나": 1, "둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4, "다섯": 5}
_DISH = re.compile(
    r"스테이크|파스타|볶음밥|김치찌개|된장찌개|카레|비빔밥|잔치국수|비빔국수|떡볶이|전골|수육|불고기|오므라이스|샐러드"
)
_STUFF = (
    r"부채살|채끝살?|등심|안심|살치살|목살|삼겹살|소고기|돼지고기|닭고기|닭가슴살|고기|파스타면|스파게티면?|면|밥|버터|식용유|올리브유|기름|"
    r"간장|소금|후추|설탕|고추장|된장|우유|생크림|치즈|달걀|계란|양파|대파|마늘|감자|당근|버섯|김치|두부|토마토소스|소스|와인|밀가루"
)
_AMOUNT = r"(?:(?:한|두|세|네|\d+)\s*(?:장|개|모|봉|통|팩|덩이)\s*)?(?:합쳐서?\s*|총\s*)?(?:\d+(?:\.\d+)?\s*(?:g|kg|그램|ml|인분))?"
_HAVE = re.compile(rf"(?<![가-힣])(?P<n>{_STUFF})\s*(?P<q>{_AMOUNT})\s*(?:은|는|이|가|도|만)?\s*(?P<h>있|없)", re.I)
_TOOL = re.compile(
    r"(?P<n>팬|프라이팬|냄비|오븐|에어프라이어|전자레인지|버너)\s*(?:은|는|이|가)?\s*(?P<q>하나|한\s*개|두\s*개|둘|없)"
)
_PEOPLE = re.compile(
    r"(?<![가-힣])(?P<n>혼자|둘|셋|넷)(?:이?(?:서)?|으?로(?=\s*(?:바꾸|바꿔|늘|줄|하)))(?=[\s.,]|$)|(?P<n2>한|두|세|네|다섯|\d+)\s*(?:명|인분|사람)"
)
_NO_BUY = re.compile(rf"(?P<n>{_STUFF})\s*(?:은|는|을|를)?\s*(?:사지\s*(?:않|말)|안\s*사)")
_FIND = re.compile(r"추천|찾아|찾고|사려|살래|살게|비교|얼마|레시피|주문")
_SPLIT = re.compile(r"(?:공통|각\s*사람|사람마다|모르는\s*(?:거|것|걸)).{0,30}(?:정리|나눠|따로)|사실\S{0,2}\s*.{0,12}(?:가정|추정|짐작)\S{0,2}\s*.{0,6}(?:나눠|구분|정리)")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _people(t: str) -> int | None:
    m = _PEOPLE.search(re.sub(r"(?:한|두)\s*(?:명|사람)\s*만", " ", t))
    if not m:
        return None
    w = m["n"] or m["n2"]
    return _NUM.get(w) or (int(w) if w.isdigit() else None)


def facts(text: str | None) -> dict:
    """이번 말의 사실 — 있는 것만."""
    t, out = _t(text), {}
    for m in _HAVE.finditer(t):
        q = re.sub(r"\s+", " ", m["q"] or "").strip()
        if m["h"] == "있":
            out.setdefault("have", []).append(f"{m['n']} {q}".strip())
        else:
            out.setdefault("none", []).append(m["n"])
    if ts := [f"{m['n']} {'없음' if m['q'] == '없' else re.sub(r' +', ' ', m['q'])}" for m in _TOOL.finditer(t)]:
        out["tools"] = ts
    if n := _people(t):
        out["people"] = n
    if nb := [m["n"] for m in _NO_BUY.finditer(t)]:
        out["no_buy"] = nb
    notes, unknown = [], []
    if re.search(r"한\s*(?:명|사람|분)\S{0,2}\s*.{0,6}(?:붉은|핑크|덜\s*익|레어)\S*\s*.{0,6}(?:싫|안|못|빼)", t):
        notes.append("한 분은 속이 붉지 않게 더 익히기")
    if re.search(r"(?:내\s*(?:건|거|것)|나는|저는|제\s*(?:건|거))\S{0,2}\s*.{0,8}(?:안\s*정|미정|모르|못\s*정)", t):
        unknown.append("본인 고기의 익힘")
    if re.search(r"무게\S{0,2}\s*(?:가\s*)?같(?:단|다는)?\s*(?:뜻|말)?\S{0,2}\s*(?:아냐|아니)", t):
        unknown.append("한 장씩의 무게")
    if re.search(r"(?:각\s*장|한\s*장|장마다)\S{0,2}\s*(?:의\s*)?무게\S{0,2}\s*(?:는\s*)?(?:몰라|모르|안\s*재)", t):
        unknown.append("한 장씩의 무게")
    if re.search(r"두께\S{0,2}\s*(?:몰라|모르|안\s*재)", t):
        unknown.append("고기 두께")
    if notes:
        out["notes"] = notes
    if unknown:
        out["unknown"] = unknown
    return out


def begin(text: str | None) -> dict | None:
    """'스테이크 둘이. 부채살 두 장 합쳐 450g 있고 버터는 없어' — 요리 이름과 집에 있는 것을 함께 말한 첫 말."""
    t = _t(text)
    if not 8 <= len(t) <= 110 or _FIND.search(t) or "?" in t:
        return None
    d, got = _DISH.search(t), facts(t)
    if not d or not got.get("have") or not re.search(r"\d+\s*(?:g|kg|그램|ml)", t, re.I):
        return None
    return merge({"dish": d[0]}, got)


def merge(o: dict, got: dict) -> dict:
    n = dict(o)
    for k in ("have", "none", "tools", "notes", "unknown", "no_buy"):
        if got.get(k):
            n[k] = list(dict.fromkeys([*(n.get(k) or []), *got[k]]))
    for x in got.get("have") or []:  # 없다던 것이 생겼으면 옮긴다
        n["none"] = [w for w in n.get("none") or [] if w != x.split()[0]]
    for x in got.get("none") or []:
        n["have"] = [w for w in n.get("have") or [] if w.split()[0] != x]
    if got.get("people"):
        n["people"] = got["people"]
    return n


def follow(text: str | None, o: dict) -> dict | None:
    """이어지는 말 — {'o': 새 기억, 'acts': [...], 'got': 사실}. 받을 것이 없으면 None."""
    t = _t(text)
    if not 2 <= len(t) <= 110 or _FIND.search(t):
        return None
    got, acts = facts(t), []
    if _SPLIT.search(t):
        acts.append("facts" if re.search(r"사실", t) else "split")
    if re.search(r"소스", t) and re.search(r"만들|하고\s*싶|어떻게", t):
        acts.append("sauce")
    if re.search(r"곁들임|곁들일|사이드", t):
        acts.append("side")
    if re.search(r"시간\S{0,2}\s*.{0,10}(?:정하[지진]|말하[지진]|적[지진])", t):
        acts.append("no_time")
    if not got and not acts:
        return None
    return {"o": merge(o, got), "acts": acts, "got": got}


def rows(o: dict) -> list[str]:
    out = []
    if o.get("people"):
        out.append(f"{o['people']}명")
    for k, name in (("have", "있는 것"), ("none", "없는 것"), ("no_buy", "사지 않을 것"), ("tools", "도구")):
        if o.get(k):
            out.append(f"{name}: {', '.join(o[k])}")
    return out + list(o.get("notes") or [])


def _meat(o: dict) -> str | None:
    return next((x for x in o.get("have") or [] if re.search(r"살|심|고기", x)), None)


SAFE = "속까지 익었는지는 색으로 알 수 없으니 **조리용 온도계**로 확인해 주세요."


def sauce_md(o: dict) -> str:
    avoid = [*(o.get("none") or []), *(o.get("no_buy") or [])]
    md = "고기를 구운 팬에 **간장, 설탕 조금, 물**을 넣어 졸이고 후추를 뿌리는 소스가 간단해요. 양파나 마늘이 있으면 먼저 볶아 넣으세요."
    if avoid:
        md += f" **{'·'.join(avoid)}** 없이 되는 방법이에요."
    return md + " 간장·설탕이 집에 있는지는 아직 말씀하지 않으셔서 확인이 필요해요."


def answer(o: dict, got: dict, acts: list[str], first: bool = False) -> str:
    dish = o["dish"]
    if "facts" in acts:
        return facts_md(o)
    if "split" in acts:
        return split_md(o)
    md = (
        f"**{dish}**에 쓸 것을 이렇게 적었어요. 상품은 찾지 않았어요.\n" if first else "이렇게 고쳐 적었어요.\n"
    ) + "\n".join(f"- {x}" for x in rows(o))
    if o.get("unknown"):
        md += "\n- 아직 모름: " + ", ".join(o["unknown"])
    more = []
    if "sauce" in acts:
        more.append(sauce_md(o))
    if got.get("people") and not first and (m := _meat(o)):
        more.append(
            f"고기는 **{m} 그대로** 둘게요. {got['people']}명에게 넉넉한지는 드시는 양에 따라 달라 확정하지 않을게요."
        )
    if "side" in acts:
        more.append(
            "곁들임은 **구운 감자, 볶은 양파와 버섯, 밥** 가운데 집에 있는 것으로 채우면 돼요. 무엇이 있는지 알려 주세요."
        )
    if got.get("notes"):
        more.append(
            "한 팬에서 함께 굽다가 **덜 익히실 분 것을 먼저 꺼내고**, 붉은 속이 싫으신 분 것은 불을 낮춰 더 익히면 돼요. "
            + SAFE
        )
    if "no_time" in acts:
        more.append(
            "굽는 시간은 정하지 않을게요. 두께와 불 세기에 따라 달라서 **겉에 색이 나면 뒤집고 온도계로 속을 재는 것**을 기준으로 하세요."
        )
    if first:
        more.append(
            "버터 없이 **기름**으로 구워도 돼요. 기름과 소금·후추가 집에 있는지 알려 주세요."
            if dish == "스테이크" and "버터" in (o.get("none") or [])
            else "더 있는 재료를 알려 주시면 그것으로 맞춰 볼게요."
        )
    return md + ("\n\n" + "\n\n".join(more) if more else "")


def facts_md(o: dict) -> str:
    """말씀하신 사실과 우리가 짐작한 것을 가른다 — 한 장의 무게처럼 말하지 않은 숫자는 나눠 적지 않는다."""
    unknown, m = list(o.get("unknown") or []), _meat(o)
    if o.get("people") and m:
        unknown.append(f"{m}이 {o['people']}명에게 넉넉한지")
    return (
        "**말씀하신 사실**\n"
        + "\n".join(f"- {x}" for x in rows(o))
        + "\n\n**제가 짐작한 것** (사실이 아니에요)\n- 소금·후추가 집에 있다는 것\n- 곁들임으로 모자란 양을 채울 수 있다는 것"
        + "\n\n**아직 모르는 것**\n"
        + ("\n".join(f"- {x}" for x in unknown) or "- 없어요")
        + "\n\n합친 무게를 장 수로 나눠 한 장의 무게를 정하지 않았어요."
    )


def split_md(o: dict) -> str:
    steak = o["dish"] == "스테이크"
    pan = next((x for x in o.get("tools") or [] if x.startswith(("팬", "프라이팬"))), None)
    md = "**공통 준비**\n" + "\n".join(f"- {x}" for x in rows(o) if x not in (o.get("notes") or []))
    if steak:
        md += "\n- 고기 겉의 물기를 닦고 소금·후추 뿌리기"
        if pan:
            md += f"\n- {pan}라 고기를 먼저 굽고 그 팬에 소스 만들기"
    md += "\n\n**사람마다 다른 것**\n" + (
        "\n".join(f"- {x}" for x in o.get("notes") or []) or "- 아직 말씀하신 것이 없어요"
    )
    if steak:
        md += f"\n- 먼저 꺼낼 것과 더 익힐 것을 나누기. {SAFE}"
    unknown = list(o.get("unknown") or [])
    if o.get("people") and (m := _meat(o)):
        unknown.append(f"{m}이 {o['people']}명에게 넉넉한지")
    return md + "\n\n**아직 모르는 것**\n" + ("\n".join(f"- {x}" for x in unknown) or "- 없어요")


_ARRIVE = re.compile(
    r"(?:배송|도착)\S{0,2}\s*.{0,6}(?:오늘|내일|모레)|(?:오늘|내일|모레)\S{0,2}\s*(?:안에\s*)?(?:오는|도착|받을)"
)
ARRIVE_MD = (
    "**도착 날짜는 제가 확인하지 못해요.** 그래서 그날까지 온다고 확정해 골라 드리지 않을게요. "
    "살 재료를 정하신 뒤 판매처의 도착 예정일을 보고 주문하세요. 급하시면 가까운 마트에서 사시는 쪽이 확실해요."
)


def arrive(text: str | None) -> bool:
    """레시피를 보다가 '배송 내일까지 오는 걸로'."""
    t = _t(text)
    return len(t) <= 40 and bool(_ARRIVE.search(t))
