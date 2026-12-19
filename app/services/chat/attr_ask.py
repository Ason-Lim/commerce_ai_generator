"""2026-12-19 시험 PDF '매운 정도는 단위가 있어' — 보여 준 상품의 맛·식감을 묻는 말을 새 검색으로 보내지 않는다.

- '형부 떡볶이는 매워?' → '형부 떡볶이 매워'로 검색해 다른 회사 떡볶이 분말 소스를 보여 줬다
- '매운 정도는 단위가 있어? 일반적인 떡볶이 맵기는 어느 정도야? 그것보다 매워?' → '알아듣지 못했어요'

받는 말
- attr: 이름 + 속성 ('형부 떡볶이는 매워?', '기본맛도 매워?', '슈톨렌은 짜?') — 보여 준 상품 가운데 그 이름이 적힌 것으로 답한다
- has: '세트에 매운맛도 들어 있어?' — 상품명에 적힌 구성으로 답한다
- know: 맵기 단위·보통 맵기·'그것보다 매워?' — 일반 설명은 먼저 하고, 근거 없는 비교는 할 수 없다고 말한다

답의 근거는 상품명 표기뿐. '기본맛'을 순한맛으로, '매운맛 표기 없음'을 안 매움으로 바꾸지 않는다.
세트 안의 여러 맛을 하나의 맵기로 묶지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat import blocks as B, heat_label
from app.services.chat.ref_intent import circled

ATTRS: dict[str, dict] = {
    "spicy": {
        "name": "매운 정도",
        "ask": r"매워|매운가|매운\s*(?:편|거야|건가|지)|맵(?:나|니|냐|지|진|다고|기는|기가|기\s*어때)|매콤해|얼얼해",
        "check": "판매처 상세의 맵기 표시와 원재료명(고춧가루·고추·고추장)",
    },
    "salty": {
        "name": "짠 정도",
        "ask": r"짜(?:요|나|니|냐|지|진)?\s*(?:[?？]|$)|짜(?:나|니|냐)|짠\s*(?:편|가|거야)|짭짤해",
        "mark": r"저염|저나트륨|나트륨\s*\d",
        "check": "판매처 상세의 영양정보(나트륨)",
    },
    "sweet": {
        "name": "단맛",
        "ask": r"달아|달(?:나|니|냐|지|진)\s*(?:[?？]|$)|단\s*(?:편|가|거야)|달달해|많이\s*달",
        "mark": r"\d+(?:\.\d+)?\s*(?:brix|브릭스)|당도\s*\d+|저당|무가당|무설탕|설탕\s*무첨가|제로",
        "check": "판매처 상세의 영양정보(당류)",
    },
    "texture": {
        "name": "식감",
        "ask": r"질겨|쫄깃해|딱딱해|부드러워|바삭해|퍽퍽해|눅눅해",
        "mark": r"쫄깃|부드러운|바삭|말랑|촉촉",
        "check": "판매처 상세 설명",
    },
}
_FIND = re.compile(r"추천|찾아|보여\s*줘|보여\s*주세요|골라|사\s*줘|살래|살게")
_JOSA = re.compile(r"(?:은|는|도|이|가|이랑|랑|만|의)$")
_FILLER = re.compile(r"^(?:그럼|근데|그런데|혹시|아까|위에|앞에|그|이|저)\s+")
_POINTING = re.compile(r"^(?:이거|그거|저거|이것|그것|저것|이\s*상품|그\s*상품|세트|이\s*세트|그\s*세트)$")
_FLAVOR = re.compile(r"([가-힣]{1,5}맛)\s*\d*")
_HAS = re.compile(
    r"(?:세트|구성|이거|그거)?\S*\s*([가-힣]{1,5}맛)\S*\s*(?:도\s*)?(?:들어\s*(?:있|가|간)|포함|있어|있나|있니|든\s*거)"
)

# 일반 질문 — 상품 정보가 없어도 답할 수 있다
_SCALE = re.compile(
    r"(?:매운|맵기|매움|매운맛)\S*\s*(?:정도\S*\s*)?(?:는\s*)?(?:단위|척도|수치|지수|재는|측정)|스코빌|SHU", re.I
)
_BASE = re.compile(r"(?:일반|보통|평범|평균|흔한)\S*\s*([가-힣]{2,6}?)(?:의|은|는)?\s*(?:맵기|매운\s*정도)")
_CMP = re.compile(r"(?:그것|그거|보통\s*\S*|일반\S*\s*\S*|평소\s*\S*|그\s*정도)\s*보다\s*(?:더\s*)?(?:매워|맵|매운)")
STAGE = {"attr": "attr_answer", "has": "attr_answer", "know": "attr_know"}


def _sentences(t: str) -> list[str]:
    return [s.strip() for s in re.split(r"[?？.!]\s*|\n", t) if s.strip()]


def _groups(state: dict):
    for g in reversed((state or {}).get("seen") or []):
        if g.get("cards"):
            yield g


def _num(c: dict, i: int) -> str:
    return circled(int(c.get("rank") or i))


def _flat(s: str) -> str:
    return re.sub(r"[\s\[\]()+·,/_-]", "", s or "")


def _find(name: str, state: dict) -> tuple[list, str, bool] | None:
    """보여 준 상품 중 그 이름이 적힌 것 — [(번호, 카드)], 이름, 묶음 전체인지."""
    key = _flat(name)
    if len(key) < 2:
        return None
    for g in _groups(state):
        rows = [(_num(c, i), c) for i, c in enumerate(g["cards"], 1) if key in _flat(c.get("title") or "")]
        if rows:
            return rows, name, len(rows) == len(g["cards"])
    return None


def ga(name: str) -> str:
    """받침에 맞춘 '이/가'."""
    ch = (name or " ")[-1]
    return name + ("이" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "가")


def focus(state: dict) -> dict | None:
    """바로 앞 차례에 맛을 물은 상품 — '기본맛도 매워?'·'그것보다 매워?'의 대상."""
    last = ((state.get("turns") or [{}])[-1] or {}).get("stage") or ""
    f = state.get("attr_focus")
    return f if f and last.startswith("attr_") else None


def _subject(sentence: str, ask: str) -> str:
    m = re.search(ask, sentence)
    head = sentence[: m.start()].strip() if m else ""
    head = _FILLER.sub("", head)
    head = re.sub(r"\s*(?:정말|진짜|많이|좀|너무|엄청|얼마나|어느\s*정도|더)$", "", head).strip()
    return _JOSA.sub("", head).strip()


def detect(text: str, state: dict) -> dict | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 90 or _FIND.search(t):
        return None
    parts = _sentences(t)
    know = []
    if _SCALE.search(t):
        know.append("scale")
    if m := _BASE.search(t):
        know.append(("base", m[1]))
    if _CMP.search(t):
        know.append("cmp")
    foc = focus(state)
    if know:
        return {"kind": "know", "parts": know, "focus": foc}
    if foc and (m := _HAS.search(t)) and "매워" not in t:
        return {"kind": "has", "flavor": m[1], "focus": foc}
    if len(parts) != 1:
        return None
    s = parts[0]
    for key, a in ATTRS.items():
        if not re.search(a["ask"], s):
            continue
        subj = _subject(s, a["ask"])
        if subj and _FLAVOR.fullmatch(subj) and foc:
            return {"kind": "attr", "attr": key, "flavor": subj, "focus": foc}
        if (not subj or _POINTING.match(subj)) and foc:
            return {"kind": "attr", "attr": key, "focus": foc}
        if subj and (hit := _find(subj, state)):
            rows, name, whole = hit
            if key == "sweet" and whole:
                return None  # '사과는 달아?' — 보여 준 묶음 전체: 당도 표기 카드 질문이 받는다
            fl = m[1] if (m := re.search(r"([가-힣]{1,5}맛)$", subj)) else None
            return {"kind": "attr", "attr": key, "name": name, "rows": rows, "flavor": fl}
        return None
    return None


def _rows(got: dict, state: dict) -> tuple[list, str]:
    if got.get("rows"):
        return got["rows"], got["name"]
    f = got["focus"]
    keys = set(f.get("keys") or [])
    for g in _groups(state):
        rows = [(_num(c, i), c) for i, c in enumerate(g["cards"], 1) if c.get("key") in keys]
        if rows:
            return rows, f["name"]
    return [], f["name"]


def flavors(title: str) -> list[str]:
    out = []
    for m in _FLAVOR.finditer(title or ""):
        if m[1] not in out:
            out.append(m[1])
    return out


def attr_md(got: dict, state: dict) -> tuple[str, dict, list]:
    rows, name = _rows(got, state)
    a = ATTRS[got["attr"]]
    fl = got.get("flavor")
    if fl:
        rows = [(n, c) for n, c in rows if fl in (c.get("title") or "")] or rows
    lines = [f"앞서 보여 드린 **{name}** 상품 {len(rows)}개를 **상품명 표기로만** 봤어요. 새로 찾지는 않았어요."]
    chips: list[str] = []
    if got["attr"] == "spicy":
        all_fl: list[str] = []
        heat_on, heat_off = [], []
        for n, c in rows:
            f = flavors(c.get("title") or "")
            all_fl += [x for x in f if x not in all_fl]
            what = f"**{'·'.join(f)}**이 함께 든 구성" if len(f) > 1 else f"**{f[0]}**" if f else "맛 이름 표기 없음"
            h = heat_label.say(heat_label.read(c.get("title")))
            (heat_on if h else heat_off).append(n)
            lines.append(f"- {n} {c.get('title') or ''} — {what}" + (f" · 판매자 맵기 표기: {h}" if h else ""))
        target = ga(fl) if fl else ("이 상품들이" if not heat_on else f"{'·'.join(heat_off)}")
        if heat_on:
            lines.append(
                f"\n{'·'.join(heat_on)}: 상품명에 적힌 **판매자 맵기 표기**를 옮겼어요 (저희가 확인한 값은 아니에요)."
                + (f" {heat_label.NO_CROSS}" if len(heat_on) > 1 else "")
            )
        if heat_off:
            lines.append(
                (
                    f"\n**{target} 얼마나 매운지는 모르겠어요.**"
                    if not heat_on
                    else f"**{target}: 얼마나 매운지는 모르겠어요.**"
                )
                + " 맵기 단계나 수치가 상품명에 없어요."
                + (
                    " '기본맛'이라는 이름만으로 순하다고 단정하지 않을게요."
                    if "기본맛" in (fl or "".join(all_fl))
                    else ""
                )
                + (
                    " 세트 안의 맛마다 맵기가 다를 수 있어 하나로 묶어 말하지 않을게요."
                    if not fl and any(len(flavors(c.get('title') or '')) > 1 for _n, c in rows)
                    else ""
                )
            )
        if not fl and "기본맛" in all_fl and len(rows) > 1:
            chips.append("기본맛만 보여 줘")
        chips.append("매운 정도는 단위가 있어?")
    else:
        marked = [(n, c, m[0]) for n, c in rows if (m := re.search(a["mark"], c.get("title") or ""))]
        for n, c, mk in marked:
            lines.append(f"- {n} {c.get('title') or ''} — 상품명에 **{mk}** 표기")
        rest = [n for n, c in rows if not any(n == x for x, _c, _m in marked)]
        if rest:
            lines.append(
                f"\n{'·'.join(rest)}는 상품명에 {a['name']}를 알 수 있는 표기가 없어 **모르겠어요.** 이름만 보고 짐작하지 않을게요."
            )
    lines.append(f"\n{a['check']}에서 확인해 주세요.")
    foc = {"name": name, "keys": [c.get("key") for _n, c in rows if c.get("key")]}
    return "\n".join(lines), foc, chips


def has_md(got: dict, state: dict) -> str:
    rows, name = _rows(got, state)
    fl = got["flavor"]
    yes = [(n, c) for n, c in rows if fl in (c.get("title") or "")]
    no = [n for n, c in rows if fl not in (c.get("title") or "")]
    if not rows:
        return f"앞서 보신 **{name}** 상품을 다시 찾지 못했어요. 몇 번 상품인지 알려 주세요."
    lines = [f"앞서 보여 드린 **{name}** 상품의 **상품명에 적힌 구성**으로 답할게요."]
    for n, c in yes:
        lines.append(f"- {n} {c.get('title') or ''} — **{fl}** 들어 있어요 (상품명 표기)")
    if no:
        lines.append(f"- {' '.join(no)} — 상품명에 **{fl}** 표기가 없어요")
    lines.append("\n세트 구성을 바꿀 수 있는지(맛 선택 옵션)는 판매처 상세의 옵션에서 확인해 주세요.")
    return "\n".join(lines)


SCALE_MD = (
    "**매운 정도를 나타내는 단위로 스코빌 지수(SHU)가 있어요.** 고추의 캡사이신 계열 성분이 얼마나 들었는지를 나타내는 값이에요. "
    "다만 떡볶이·라면 같은 가공식품에 이 수치가 적히는 경우는 드물고, 제품마다 붙이는 '1단계·2단계'나 '순한맛·매운맛'은 "
    "회사마다 기준이 달라 서로 견줄 수 없어요.\n\n"
    "**고추장에는 따로 GHU(고추장 매운맛 단위)가 있어요.** 캡사이신 함량으로 재고, KS 기준 5단계(순한맛·덜매운맛·보통매운맛·"
    "매운맛·매우매운맛)로 나눠요. 스코빌과는 다른 척도이고, 표시는 의무가 아니라 적힌 제품만 알 수 있어요. "
    "식품 표시의 의무 항목과 영양정보에는 맵기나 캡사이신 함량이 없어요."
)


def base_md(food: str) -> str:
    return (
        f"**'보통 {food}'의 맵기는 하나의 숫자로 정해져 있지 않아요.** 가게·제품마다 고추장·고춧가루 양이 달라 "
        "공통 기준으로 삼을 값이 없어요."
    )


def cmp_md(foc: dict | None) -> str:
    if not foc:
        return "견줄 상품이 무엇인지 알려 주시면, 그 상품의 맵기 표시가 확인되는지부터 봐 드릴게요."
    n = foc["name"]
    return (
        f"그래서 **{ga(n)} 보통 떡볶이보다 더 맵다고는 말씀드리기 어려워요.** 지금 가진 자료(상품명·가격·중량·배송 표시)에 "
        f"{n}의 맵기 단계나 수치가 없어요. 수치가 없다는 것이 안 맵다는 뜻은 아니에요.\n\n"
        "판매처 상세에 맵기 단계가 적혀 있으면 평소 드시는 제품의 표시와 나란히 보실 수 있어요. "
        "다만 회사마다 단계 기준이 달라, 같은 '2단계'라도 맵기가 같다고 볼 수는 없어요."
    )


def know_md(got: dict) -> str:
    out = []
    for p in got["parts"]:
        if p == "scale":
            out.append(SCALE_MD)
        elif p == "cmp":
            out.append(cmp_md(got.get("focus")))
        else:
            out.append(base_md(p[1] if p[1] not in ("떡볶", "음식") else "떡볶이"))
    return "\n\n".join(out)


def answer(got: dict, state: dict) -> tuple[list, dict | None]:
    """(blocks, 새 attr_focus)."""
    if got["kind"] == "attr":
        md, foc, chips = attr_md(got, state)
        return [B.text(md), *([B.chips(chips)] if chips else [])], foc
    if got["kind"] == "has":
        return [B.text(has_md(got, state))], got["focus"]
    return [B.text(know_md(got))], got.get("focus")
