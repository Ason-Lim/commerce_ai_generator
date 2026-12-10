"""지역 엔진 (2026-12-10 사용자 요청 + GPT 설계 검토) — data/regions.yaml 하나로.

처리 순서: 지역 식별 → 동명 지역 확인 → 문장 속 역할 판정 → (답 / 대화 조건 갱신 / 상품 검색).
* 행정구역(순창군 → 전북특별자치도)과 음식 권역(전라도)을 따로 둔다 — 권역을 특정 도·군으로 좁히지 않는다.
* 지역과 식품의 '관계'는 근거 등급과 함께: 특산물이라고 레시피 재료로 넣지 않고('순창 김치에 고추장' 추론 금지),
  상품명의 지역 표기를 원산지·제조지 확인으로 보지 않는다.
* 흔한 말과 겹치는 지명('예산'·'장수'·'음성')은 '군·시'를 붙였거나 바로 뒤에 식품·'산'·'식'이 올 때만 지역으로 본다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "regions.yaml"

# 흔한 말과 겹치는 지명 뒤에 오면 지역으로 보는 말
_FOOD_AFTER = re.compile(r"^\s*(?:군|시|산|식|특산|지역|쪽|에서\s*(?:나|난|만든|생산)|사과|배|쌀|한우|딸기|고추|마늘|감|곶감|김치|"
                         r"포도|복숭아|수박|참외|대추|인삼|송이|굴|멸치|김|미역|젓갈|고춧가루|배추|양파|단감|매실|유자|녹차|"
                         r"꼬막|전복|멜론|감자|고구마|옥수수|한라봉|귤|감귤|자두|오미자|더덕|버섯)")


@dataclass(frozen=True)
class Place:
    name: str            # 순창군 · 전북특별자치도 · 전라도(권역)
    short: str           # 순창 · 전북 · 전라도
    level: str           # 시 · 군 · 광역 · 권역
    province: str        # 전북특별자치도 (광역·권역이면 자기 자신 / 권역은 '')
    province_short: str
    food_region: str     # 전라도 (권역)


@lru_cache(maxsize=1)
def data() -> dict:
    import yaml

    try:
        return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


SPEC_PATH = PATH.with_name("regions_specialties.yaml")


@lru_cache(maxsize=1)
def public_specialties() -> dict:
    """공공데이터포털 지자체 특산물 (scripts/build_specialties.py 가 만든 표)."""
    import yaml

    try:
        return yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, list[Place]], frozenset[str]]:
    """말 → 장소 후보들 (동명 지역은 여럿), 흔한 말 목록."""
    d = data()
    idx: dict[str, list[Place]] = {}

    def add(word: str, p: Place):
        if p not in idx.setdefault(word, []):
            idx[word].append(p)

    for name, row in (d.get("food_regions") or {}).items():
        p = Place(name, name, "권역", "", "", name)
        for w in [name, *(row.get("aliases") or [])]:
            add(w, p)
    for full, row in (d.get("provinces") or {}).items():
        short, food = row.get("short") or full, row.get("food") or ""
        prov = Place(full, short, "광역", full, short, food)
        for w in [full, short, *(row.get("aliases") or [])]:
            add(w, prov)
        for kind, names in (row.get("units") or {}).items():
            for n in names:
                p = Place(n + kind, n, kind, full, short, food)
                add(n + kind, p)
                add(n, p)
    return idx, frozenset(d.get("common_words") or [])


def place_names() -> set[str]:
    """지명 전체 (짧은 이름 포함) — 오타 고치기에서 지명을 품종 오타로 보지 않게."""
    return set(_index()[0])


@dataclass
class Mention:
    word: str
    start: int
    end: int
    places: list[Place]

    @property
    def ambiguous(self) -> bool:
        return len({p.name + p.province for p in self.places}) > 1

    @property
    def place(self) -> Place | None:
        return self.places[0] if len(self.places) == 1 else None


def find(text: str | None) -> list[Mention]:
    """문장 속 지역 — 긴 이름 먼저, 겹치지 않게. 같은 문장의 광역 이름으로 동명 지역을 좁힌다 ('경남 고성')."""
    t = text or ""
    idx, common = _index()
    words = sorted(idx, key=len, reverse=True)
    taken: list[tuple[int, int]] = []
    out: list[Mention] = []
    for w in words:
        for m in re.finditer(re.escape(w), t):
            s, e = m.span()
            if any(s < b and a < e for a, b in taken):
                continue
            if s > 0 and re.match(r"[가-힣]", t[s - 1]) and not any(t[:s].endswith(k) for k in idx):
                continue                     # 낱말 중간('공부산') — 앞이 다른 지명('충남예산')일 때만 붙어 있어도 본다
            if w in common and not _FOOD_AFTER.match(t[e:]):
                continue
            taken.append((s, e))
            out.append(Mention(w, s, e, list(idx[w])))
    out.sort(key=lambda x: x.start)
    for mm in out:
        # '제주' — 제주특별자치도와 그 안의 제주시: 같은 곳을 가리키니 시·군으로 (특산물 자료가 시·군 단위)
        inner = [p for p in mm.places if p.level in ("시", "군")]
        if inner and len(inner) == 1 and all(p.level != "광역" or p.name == inner[0].province for p in mm.places):
            mm.places = inner
    provs = {p.name for mm in out for p in mm.places if p.level == "광역"}
    for mm in out:
        if mm.ambiguous and provs:
            narrowed = [p for p in mm.places if p.province in provs and p.level != "광역"]
            if narrowed:
                mm.places = narrowed
    return out


def food_region_of(text: str | None) -> str | None:
    """문장의 음식 권역 — 동명 지역이 권역까지 다르면 None."""
    for mm in find(text):
        regions = {p.food_region for p in mm.places if p.food_region}
        if len(regions) == 1:
            return regions.pop()
    return None


def sub_place(text: str | None) -> Place | None:
    """시·군 단위로 말한 곳 ('순창식으로' → 순창군) — 권역·광역이면 None."""
    for mm in find(text):
        if (p := mm.place) and p.level in ("시", "군"):
            return p
    return None


def relations(short: str) -> list[dict]:
    """근거 있는 관계 — 손으로 정리한 표(regions.yaml) + 공공데이터 특산물 표."""
    rows = list((data().get("relations") or {}).get(short) or [])
    for r in public_specialties().get(short) or []:
        if not any(r["food"] in x["food"] or x["food"] in r["food"] for x in rows):
            rows.append(r)
    return rows


def has(short: str, food: str) -> dict | None:
    """그 지역과 식품의 근거 있는 관계 ('봉화'·'송이') — 없으면 None."""
    f = re.sub(r"\s+", "", food)
    return next((r for r in relations(short) if f in re.sub(r"\s+", "", r["food"]) or re.sub(r"\s+", "", r["food"]) in f), None)


def reference_specialties(p: Place) -> list[str]:
    ref = data().get("reference_specialties") or {}
    key = f"{p.short}({p.province_short})"
    return list(ref.get(key) or ref.get(p.short) or [])


def source_name(key: str | None) -> str:
    return (data().get("_sources") or {}).get(key or "", key or "")


def kimchi_of(region: str) -> dict | None:
    return ((data().get("food_regions") or {}).get(region) or {}).get("kimchi")


# ── 역할 판정 ─────────────────────────────────────────────────────────────────
_MEMBER = re.compile(r"(?:어느|어디|무슨)\s*(?:도|지역|쪽|권역|지방)|어디(?:야|예요|에\s*있|인가요)|"
                     r"(?:이야|야|예요|이에요|인가요|에요|맞아|맞나요|에\s*속|소속)\s*\??\s*$")
_SPECIALTY = re.compile(r"특산|명물|뭐가\s*유명|무엇이\s*유명|유명한\s*(?:게|거|것|음식|먹거리|농산물|식품)|대표\s*(?:음식|먹거리|농산물|식품)|"
                        r"(?:뭐|무엇|어떤\s*게)\s*(?:나|생산|많이\s*나)")
_KIMCHI_INFO = re.compile(r"김치\S*\s*(?:는|은|의)?\s*(?:소개|특징|어때|어떤|뭐야|뭐예요|있나요|있어|알려|차이|맛)")
_DINING = re.compile(r"(?:에서|가서)\s*(?:먹을|먹기|먹으면|가\s*볼)|맛집|식당")
_SHOP = re.compile(r"추천|상품|사고\s*싶|살\s*(?:만한|수)|구매|주문")


def role(text: str) -> str | None:
    t = text or ""
    if _DINING.search(t):
        return "dining"
    if _KIMCHI_INFO.search(t):
        return "kimchi_info"
    if _SPECIALTY.search(t):
        return "specialty"
    if _MEMBER.search(t) and len(t) <= 30 and (re.search(r"어디|어느|무슨|소속|속해", t) or len(find(t)) >= 2):
        return "membership"
    return None


# ── 답 ───────────────────────────────────────────────────────────────────────
def _eun(w: str) -> str:
    c = ord(w[-1]) - 0xAC00
    return w + ("은" if 0 <= c < 11172 and c % 28 else "는")


def _eul(w: str) -> str:
    c = ord(w[-1]) - 0xAC00
    return "을" if 0 <= c < 11172 and c % 28 else "를"


def _ro(w: str) -> str:
    c = ord(w[-1]) - 0xAC00
    return w + ("으로" if 0 <= c < 11172 and c % 28 and c % 28 != 8 else "로")


def _where(p: Place) -> str:
    if p.level == "권역":
        return f"**{p.name}**는 행정구역이 아니라 음식 문화 권역이에요"
    if p.level == "광역":
        return f"**{p.name}**" + (f" — 음식 문화로는 {p.food_region} 권역이에요" if p.food_region else "")
    return f"**{p.name}**{'은' if p.name[-1] in '군' else '는'} {p.province}에 속하고, 음식 문화로는 {p.food_region} 권역이에요"


def _ask_which(mm: Mention) -> dict:
    opts = [p.name if p.level == "광역" else f"{p.province_short} {p.name}" for p in mm.places]
    return {"md": f"**{mm.word}**{'은' if _eun(mm.word).endswith('은') else '는'} 여러 곳이에요 — " + " · ".join(opts)
            + ". 어느 곳을 말씀하시나요?", "chips": [f"{o} 특산물 알려줘" for o in opts], "shop": None, "kind": "ask"}


def answer(text: str) -> dict | None:
    """지역 질문이면 {md, chips, shop(검색어|None), shop_note, kind} — 아니면 None."""
    r = role(text)
    if r is None:
        return None
    ms = find(text)
    if not ms:
        return None
    if r == "dining":
        p = ms[0].place
        return {"md": "지역 식당·맛집 안내는 하지 않아요. " + (f"{p.short} 특산물이나 지역 음식 상품은 찾아 드릴 수 있어요." if p else ""),
                "chips": [f"{p.short} 특산물 알려줘"] if p else [], "shop": None, "kind": "dining"}
    target = next((m for m in ms if any(p_.level in ("시", "군") for p_ in m.places)), ms[0])   # 가장 작은 단위를 대상으로
    if target.ambiguous:
        return _ask_which(target)
    p = target.place
    if r == "membership":
        asked = next((m.place for m in ms if m is not target and m.start > target.start and m.place
                      and m.place.level in ("권역", "광역")), None)
        if re.search(r"어디|어느|무슨", text):
            asked = None                                   # '어디야?'는 예·아니요 질문이 아니다
        if asked and p.level in ("시", "군", "광역"):
            ok = (asked.level == "권역" and asked.food_region == p.food_region) or \
                 (asked.level == "광역" and asked.name in (p.province, p.name))
            head = "네. " if ok else "아니요. "
            return {"md": head + _where(p) + ".", "chips": [f"{p.short} 특산물 알려줘"], "shop": None, "kind": "membership"}
        return {"md": _where(p) + ".", "chips": [f"{p.short} 특산물 알려줘"], "shop": None, "kind": "membership"}
    if r == "specialty":
        if p.level not in ("시", "군"):
            return {"md": _where(p) + ". 특산물은 시·군 단위로 알려 주시면 근거와 함께 정리해 드릴게요 (예: '순창 특산물 알려줘').",
                    "chips": [], "shop": None, "kind": "specialty"}
        rel = relations(p.short)
        ref = [x for x in reference_specialties(p) if not any(x in r_["food"] or r_["food"] in x for r_ in rel)]
        lines = [_where(p) + "."]
        hand = [r_ for r_ in rel if not str(r_.get("source", "")).startswith("공공데이터포털")]
        pub = [r_ for r_ in rel if str(r_.get("source", "")).startswith("공공데이터포털")]
        if rel:
            lines.append("**근거가 있는 품목**")
            for r_ in hand:
                tag = {"verified": "공공·연구 자료", "reported": "언론 보도"}.get(r_["status"], "참고")
                what = "품종 전문 생산단지" if r_["rel"] == "variety_region" else "대표 품목"
                lines.append(f"- {r_['food']} — {what} ({tag}: {source_name(r_.get('source'))})")
            for kind, label in (("specialty", "지자체가 특산물로 소개"), ("production", "재배 현황 상위 품목")):
                rows = [r_ for r_ in pub if r_["rel"] == kind]
                if rows:
                    srcs = sorted({r_["source"].replace("공공데이터포털 ", "") for r_ in rows})
                    lines.append(f"- {label}: " + "·".join(r_["food"] for r_ in rows[:10])
                                 + (f" 외 {len(rows) - 10}개" if len(rows) > 10 else "")
                                 + f" (공공데이터포털 {', '.join(srcs)})")
        if ref:
            lines.append(("**소개 자료에 자주 나오는 품목** (공식 확인 전): " if rel else
                          "**소개 자료에 자주 나오는 품목** (공식 확인 전 — 근거 확인 중이에요): ") + "·".join(ref))
        if not rel and not ref:
            lines.append("아직 정리된 특산물 자료가 없어요.")
        lines.append("상품명에 지역 이름이 있어도 원산지·제조지를 확인한 건 아니라서, 상품을 볼 때는 판매처 표시를 함께 확인해 주세요.")
        items = [r_["food"].split("·")[0] for r_ in hand + pub if len(r_["food"]) <= 8][:3] + ref[:1]
        chips = [(x if x.startswith(p.short) else f"{p.short} {x}") + " 추천해 줘" for x in items[:3]]
        return {"md": "\n".join(lines), "chips": chips, "shop": None, "kind": "specialty"}
    if r == "kimchi_info":
        region = p.food_region
        k = kimchi_of(region) if region else None
        if not k:
            return None
        lines = []
        if p.level in ("시", "군"):
            lines.append(f"{_where(p)}. **{p.short}만의 김치 배합**을 확인한 공식 자료는 없어서, {region} 권역 김치의 일반적인 특징으로 "
                         "안내할게요.")
            if relations(p.short):
                lines.append(f"{p.short}{'이' if _eun(p.short).endswith('은') else '가'} "
                             f"{_ro(relations(p.short)[0]['food'].split('·')[0])} 알려져 있다고 해서 김치에 그 재료가 꼭 "
                             "들어간다고 볼 수는 없어요.")
        lines.append(f"**{region} 김치** — {k['trait']}. 대표 김치: {'·'.join(k['dishes'])} "
                     f"(출처: {source_name(k.get('source'))}).")
        lines.append("집마다·지역 안에서도 배합이 달라요.")
        shop = f"{region}식 김치" if _SHOP.search(text) else None
        note = (f"상품명에 '{p.short} 김치'로 표기된 상품은 드물고 표기만으로는 제조지를 알 수 없어, **{region}식 김치**로 찾았어요."
                if shop and p.level in ("시", "군") else None)
        return {"md": "\n\n".join(lines), "chips": ([] if shop else [f"{region}식 김치 추천해 줘"])
                + ([f"{p.short} 특산물 알려줘"] if p.level in ("시", "군") else []),
                "shop": shop, "shop_note": note, "kind": "kimchi_info"}
    return None


# ── 2단계: 상품의 지역 조건 (산지 · 원재료 산지 · 제조지) ─────────────────────────────────
_SHOP_ANY = re.compile(r"추천|찾아|사고|살래|살게|주문|구매|상품|골라|보여")
_MADE = re.compile(r"^\s*에서\s*(?:만든|만드는|제조한|제조된|담근|담그는)\s*(?P<prod>[가-힣]{1,10})")
_INGR = re.compile(r"^\s*(?:산|에서\s*(?:난|나는|생산한|생산된|재배한))\s*(?P<ing>[가-힣]{1,8}?)\s*(?:으로|로)\s*(?:만든|담근)\s*"
                   r"(?P<prod>[가-힣]{1,10})")
_ORIG = re.compile(r"^\s*(?:산\s*)?(?P<food>[가-힣]{1,10})")


def accept_words(p: Place, word: str) -> list[str]:
    """상품명에서 그 지역 표기로 볼 말 — 광역으로 말했으면('제주'·'경북') 그 안의 시·군 이름도."""
    d = data()
    words = {p.short, p.name, word}
    prov = (d.get("provinces") or {}).get(p.province) or {}
    said_province = word in [p.province, p.province_short, *(prov.get("aliases") or [])] or p.level == "광역"
    if p.short == p.province_short or said_province:
        words |= {p.province, p.province_short, *(prov.get("aliases") or [])}
        for kind, names in (prov.get("units") or {}).items():
            words |= set(names)
    return sorted((w for w in words if w and len(w) >= 2), key=len, reverse=True)


def product_condition(text: str | None) -> dict | None:
    """'봉화 송이 찾아줘'(산지) · '순창에서 만든 김치'(제조지) · '순창산 배추로 만든 김치'(원재료 산지) — 아니면 None.
    {'kind', 'place', 'words', 'food', 'ingredient', 'query'}"""
    t = text or ""
    ms = [m for m in find(t) if m.places and all(x.level != "권역" for x in m.places)]
    if not ms or ms[0].ambiguous or not ms[0].place:
        return None
    m, p = ms[0], ms[0].place
    rest = t[m.end:]
    base = {"place": p.short if p.level != "광역" else m.word, "words": accept_words(p, m.word)}
    if mm := _INGR.match(rest):
        return {**base, "kind": "ingredient_origin", "ingredient": mm["ing"], "food": mm["prod"],
                "query": f"{base['place']} {mm['prod']}"}
    if mm := _MADE.match(rest):
        return {**base, "kind": "made_in", "food": mm["prod"], "query": f"{base['place']} {mm['prod']}"}
    if (mm := _ORIG.match(rest)) and _SHOP_ANY.search(t) and mm["food"] not in ("특산물", "특산품", "지역", "쪽", "식"):
        return {**base, "kind": "origin", "food": mm["food"], "query": None}
    return None


def check_card(title: str | None, cond: dict) -> tuple[str, str]:
    """('표기', 이유) 상품명에 그 지역 표기가 있음(판매자 표기) · ('확인 필요', 이유)."""
    flat = re.sub(r"\s+", "", title or "")
    words = cond["words"]
    if cond["kind"] == "ingredient_origin":
        ing = re.sub(r"\s+", "", cond["ingredient"])
        if any(re.search(rf"{re.escape(w)}산?{re.escape(ing)}|{re.escape(ing)}\(?{re.escape(w)}", flat) for w in words):
            return "표기", f"상품명에 '{cond['place']}산 {cond['ingredient']}' 표기 (판매자 표기)"
        return "확인 필요", f"상품명으로 {cond['ingredient']} 산지를 확인할 수 없어요"
    if any(w in flat for w in words):
        what = "제조지인지 원산지인지는 상품명만으로 알 수 없어요" if cond["kind"] == "made_in" else "판매자 표기"
        return "표기", f"상품명에 '{cond['place']}' 표기 ({what})"
    return "확인 필요", f"상품명에 '{cond['place']}' 표기가 없어요"


def condition_note(cond: dict) -> str:
    place, food = cond["place"], cond.get("food") or ""
    kind = {"origin": f"**{place}** 산지 표기가 있는 {food}",
            "made_in": f"**{place}**에서 만든 {food}(제조지)",
            "ingredient_origin": f"**{place}산 {cond.get('ingredient')}**로 만든 {food}"}[cond["kind"]]
    lines = [f"{kind}{_eul(kind)} 찾으셨어요. 상품명의 지역 표기는 판매자 표기라 원산지·제조지는 판매처 표시에서 확인해 주세요 — "
             "상품명에 표기가 없는 상품은 '확인 필요'로 따로 두고 함께 견주지 않았어요."]
    if cond["kind"] == "ingredient_origin":
        ing = cond.get("ingredient") or ""
        lines.append(f"{place}에서 만들었다는 것만으로 {ing}{'이' if _eun(ing).endswith('은') else '가'} {place}산이라고 보지는 않아요.")
    if cond["kind"] == "made_in":
        lines.append(f"{place}에서 만들었어도 재료(배추·고춧가루 등)의 원산지는 따로 확인이 필요해요.")
    p = next((m.place for m in find(place) if m.place), None)
    if p and food and (r := has(p.short, food)):
        tag = {"verified": "공공 자료", "reported": "언론 보도"}.get(r.get("status"), "참고")
        lines.append(f"참고로 {_eun(place)} {r['food']}{'의 특산지로' if r['rel'] != 'production' else ' 재배 지역으로'} "
                     f"소개된 곳이에요 ({tag}).")
    return " ".join(lines)
