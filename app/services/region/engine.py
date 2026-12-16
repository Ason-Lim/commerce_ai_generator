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
CODES_PATH = PATH.with_name("regions_codes.yaml")


@lru_cache(maxsize=1)
def _codes() -> dict:
    import yaml

    try:
        return yaml.safe_load(CODES_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def code_of(p: "Place") -> str | None:
    """법정동코드 앞자리 — 광역 2자리(세종은 5자리) · 시군구 5자리 (국토교통부_법정동코드, 지금 '존재'하는 것)."""
    c = _codes()
    if p.level == "광역":
        return c.get(p.name)
    if p.level in ("시", "군"):
        return c.get(f"{p.province} {p.name}")
    return None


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
    for name, row in (d.get("north") or {}).items():
        p = Place(name, name, "북한", row.get("area") or "", row.get("area") or "", "이북")
        for w in [name, *(row.get("aliases") or [])]:
            add(w, p)
    return idx, frozenset(d.get("common_words") or [])


# 흔한 말과 겹치는 북한 지명('개성 있는'·'해주세요'·'정주행'·인천 '신포시장') — 특산·식·대표 품목이 바로 뒤에 올 때만
_NORTH_COMMON = {"개성", "해주", "정주", "신포"}
_NORTH_AFTER = re.compile(r"^\s*(?:특산|식(?:으로|\s|$|이|은|은요)|지역|쪽|에서\s*(?:나|난)|은\s*어디|는\s*어디|인삼|고려인삼|사과|약밤|"
                          r"왕밤|밤|명란|복숭아|감자|냉면|만두|약과|배(?![가-힣]))")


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
            if w in _NORTH_COMMON and not _NORTH_AFTER.match(t[e:]):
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
    d = data()
    rows = list((d.get("relations") or {}).get(short) or [])
    for r in [*((d.get("gi_2021") or {}).get(short) or []), *(public_specialties().get(short) or []),
              *((d.get("gpt_anchor") or {}).get(short) or []), *((d.get("north_relations") or {}).get(short) or [])]:
        if not any(r["food"] in x["food"] or x["food"] in r["food"] for x in rows):
            rows.append(r)
    return rows


def is_public(r: dict) -> bool:
    """공공 표(공공데이터포털·지리적 표시 등록 현황)에서 온 관계."""
    return str(r.get("source", "")).startswith("공공데이터포털") or r.get("source") == "mafra_gi_2021"


def _src_short(r: dict) -> str:
    if r.get("source") == "mafra_gi_2021":
        return "농식품부 지리적 표시 등록 현황(2021.11)"
    return str(r.get("source", "")).replace("공공데이터포털 ", "공공데이터포털 ")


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
# 2026-12-10 3단계(GPT 검토): '경상도 마늘 산지 알려줘' · '횡성에서 파는 한우면 횡성한우야?' · '평양냉면이면 북한에서 만든 거야?'
_FOOD_PLACES = re.compile(r"(?P<food>[가-힣]{1,6}?)\s*(?:의\s*)?(?:주산지|산지|생산지|(?:많이\s*)?나는\s*(?:곳|지역|데)|"
                          r"어디(?:서|에서)\s*(?:많이\s*)?(?:나|생산))")
_SELLER = re.compile(r"에서\s*(?:파는|판매하는|판매한|팔던|사\s*온|구매한|구입한)\s*(?P<food>[가-힣]{1,6}?)\s*(?:이면|면|은|는|도|이|가)?\s*"
                     r"(?P<brand>[가-힣]{2,8})?\s*(?:이야|야|예요|인가요|맞아|맞나요|이에요|돼|되나요|거야)\s*\??\s*$")
_DISH_Q = re.compile(r"북한에서|현지에서|거기서|그\s*지역에서|원산지|산이야|산인가|재료(?:도|는)?\s*(?:거기|북한|그\s*지역)|만든\s*거")


def _local_dish(text: str) -> str | None:
    flat = re.sub(r"\s+", "", text or "")
    return next((x for x in sorted(data().get("local_dishes") or [], key=len, reverse=True) if x in flat), None)


def _is_brand(dish: str | None) -> bool:
    return bool(dish) and dish in (data().get("local_brands") or [])


def role(text: str) -> str | None:
    t = text or ""
    if _DINING.search(t):
        return "dining"
    if _SELLER.search(t):
        return "seller"
    if (dish := _local_dish(t)) and not _is_brand(dish) and _DISH_Q.search(t):
        return "dish_style"
    if _KIMCHI_INFO.search(t):
        return "kimchi_info"
    if _FOOD_PLACES.search(t):
        return "food_places"
    if _SPECIALTY.search(t):
        return "specialty"
    if _MEMBER.search(t) and len(t) <= 30 and (re.search(r"어디|어느|무슨|소속|속해", t) or len(find(t)) >= 2):
        return "membership"
    ms = find(t)
    if any(p.level == "북한" for m in ms for p in m.places) and not re.search(r"식\s*(?:으로|이|은|$)", t) \
            and not (_local_dish(t) and not _is_brand(_local_dish(t))):
        return "north"                 # '대홍단 감자' · '개성 인삼 추천해 줘' — 문헌상 특산물이지 지금 살 수 있는 상품이 아님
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


def _ga(w: str) -> str:
    c = ord(w[-1]) - 0xAC00
    return w + ("이" if 0 <= c < 11172 and c % 28 else "가")


def _where(p: Place) -> str:
    if p.level == "권역":
        return f"**{p.name}**는 행정구역이 아니라 음식 문화 권역이에요"
    if p.level == "광역":
        return f"**{p.name}**" + (f" — 음식 문화로는 {p.food_region} 권역이에요" if p.food_region else "")
    if p.level == "북한":
        now = ((data().get("north") or {}).get(p.name) or {}).get("now")
        return (f"**{p.name}**{_eun(p.name)[len(p.name):]} 전통적으로 {p.province} 지역이에요" + (f" (지금 북한 행정구역으로는 {now})" if now else "")
                + " — 음식 문화로는 이북 권역이에요")
    return f"**{p.name}**{'은' if p.name[-1] in '군' else '는'} {p.province}에 속하고, 음식 문화로는 {p.food_region} 권역이에요"


def _ask_which(mm: Mention) -> dict:
    opts = [p.name if p.level == "광역" else f"{p.province_short} {p.name}" for p in mm.places]
    return {"md": f"**{mm.word}**{'은' if _eun(mm.word).endswith('은') else '는'} 여러 곳이에요 — " + " · ".join(opts)
            + ". 어느 곳을 말씀하시나요?", "chips": [f"{o} 특산물 알려줘" for o in opts], "shop": None, "kind": "ask"}


_AMBIG_HINT = {"송도": [(r"인천|연수|신도시|국제도시|센트럴파크", "인천"), (r"개성|고려|옛\s*지명|옛날|북한", "개성")],
               "북한산": [(r"등산|산행|둘레길|국립공원|봉우리|등반|코스|백운대|우이동", "산"),
                         (r"원산지|산지|북한에서|수입|표기|북한\s*산", "북한")]}


def _ambiguity(text: str) -> tuple[str | None, dict | None]:
    """'송도'·'북한산' — 문맥으로 풀리면 (바꾼 문장, None), 아니면 (None, 질문)."""
    for word, opts in (data().get("ambiguous_words") or {}).items():
        if word not in text:
            continue
        for pat, resolved in _AMBIG_HINT.get(word, []):
            if re.search(pat, text.replace(word, "")):
                if resolved == "산":
                    return None, None                 # 산 이름 — 지역·식품 질문이 아니다
                if resolved == "북한":
                    return None, {"md": "**북한산(북한에서 난) 원산지** 상품은 찾지 않아요. " + _NORTH_NOTE.split(" — ")[0]
                                  + " — 국내 판매 상품의 원산지는 상품 표시로 확인해 주세요. 국내산 상품을 원하시면 품목을 알려 주세요.",
                                  "chips": [], "shop": None, "kind": "north"}
                return text.replace(word, resolved), None
        after = text.split(word, 1)[1]
        if not (_SHOP_ANY.search(text) or _SPECIALTY.search(text) or _MEMBER.search(text) or _FOOD_AFTER.match(after)):
            return text, None                 # 지역·식품 질문이 아니면 묻지 않는다 ('송도에 살아요')
        return None, {"md": f"**{word}**{_eun(word)[len(word):]} 두 가지로 읽혀요 — " + " · ".join(opts) + ". 어느 쪽을 말씀하시나요?",
                      "chips": (["인천 송도 특산물 알려줘", "개성 특산물 알려줘"] if word == "송도"
                                else ["북한산 원산지 상품을 말한 거예요", "북한산 등산 이야기예요"]), "shop": None, "kind": "ask"}
    return text, None


def _units(scope: Place | None) -> list[Place]:
    """그 권역·광역 안의 시·군 (scope 가 없으면 전국) — 이북 권역이면 북한·옛 지명."""
    idx, _ = _index()
    seen, out = set(), []
    for ps in idx.values():
        for q in ps:
            if q.level not in ("시", "군", "북한") or (q.name, q.province) in seen:
                continue
            if scope is None and q.level == "북한":
                pass
            elif scope is not None:
                if scope.level == "권역" and q.food_region != scope.name:
                    continue
                if scope.level == "광역" and q.province != scope.name:
                    continue
            seen.add((q.name, q.province))
            out.append(q)
    return out


_TAG = {"verified": "공공·연구 자료", "reported": "언론 보도"}


def _rel_label(r: dict) -> str:
    if r.get("rel") == "literature":
        return "문헌·과거 자료상 특산물"
    if r.get("rel") == "production_record":
        return "생산 기록(참고)"
    if r.get("rel") == "geographical_indication":
        return "지리적 표시 등록"
    if r.get("status") == "reference":
        return "참고(재확인 전)"
    return _TAG.get(r.get("status"), "참고")


_NORTH_NOTE = ("북한 지역 특산물은 문헌·과거 자료에 기록된 것이에요 — 지금 그곳에서 생산되고 있다거나 국내에서 살 수 있다는 뜻은 "
               "아니라서, 상품으로 찾지는 않아요.")


def _north_answer(p: Place, text: str) -> dict:
    rel = relations(p.short)
    lines = [_where(p) + "."]
    for r in rel:
        lines.append(f"- {r['food']} — {_rel_label(r)} ({source_name(r.get('source'))})")
    if not rel:
        lines.append("정리된 특산물 자료가 아직 없어요.")
    lines.append(_NORTH_NOTE)
    foods = [r["food"].split("(")[0].split("·")[0] for r in rel][:2]
    return {"md": "\n".join(lines), "chips": [f"국내산 {f} 추천해 줘" for f in foods],
            "shop": None, "kind": "north"}


def _group_specialties(scope: Place) -> dict:
    """'충청도 특산물' · '경북 특산물' — 광역별로 근거 있는 시·군만 묶어서."""
    provs: dict[str, list[str]] = {}
    for q in _units(scope):
        rel = relations(q.short)
        strong = [r for r in rel if (r.get("status") in ("verified", "reported") or r.get("rel") == "literature")
                  and not re.search(r"['\"‘’“”]|식품$|^고향$", r["food"])]           # 공공 표의 업체·상표 이름은 빼고
        strong.sort(key=lambda r: (r.get("rel") != "geographical_indication", is_public(r)))
        if not strong:
            continue
        foods = list(dict.fromkeys(r["food"].split("(")[0] for r in strong))[:3]
        key = q.province if q.level != "북한" else f"{q.province}(옛 지역)"
        provs.setdefault(key, []).append(f"{q.short}({'·'.join(foods)})")
    lines = [_where(scope) + "."]
    if not provs:
        lines.append("아직 정리된 특산물 자료가 없어요.")
    for prov, rows in provs.items():
        lines.append(f"- **{prov}**: " + " · ".join(rows[:10]) + (f" 외 {len(rows) - 10}곳" if len(rows) > 10 else ""))
    lines.append("시·군별 근거(지리적 표시·지자체 특산물 자료 등)는 시·군 이름으로 물어봐 주세요 (예: '보은 특산물 알려줘').")
    if scope.name == "이북":
        lines.append(_NORTH_NOTE)
    first = [r.split("(")[0] for rows in provs.values() for r in rows][:3]
    return {"md": "\n".join(lines), "chips": [f"{x} 특산물 알려줘" for x in first], "shop": None, "kind": "specialty_group"}


def _food_places(scope: Place | None, food: str) -> dict | None:
    rows = []
    for q in _units(scope):
        if (r := has(q.short, food)):
            rows.append((q, r))
    if not rows:
        where = f"{scope.name} 안에서 " if scope else ""
        return {"md": f"{where}**{food}** 산지로 근거가 정리된 곳을 아직 찾지 못했어요. 시·군 이름을 알려 주시면 그 지역 자료를 "
                      "확인해 드릴게요.", "chips": [], "shop": None, "kind": "food_places"}
    order = {"geographical_indication": 0, "variety_region": 1, "specialty": 2, "production": 3}
    rows.sort(key=lambda x: (x[0].level == "북한", order.get(x[1].get("rel"), 4), x[1].get("status") != "verified"))
    head = (f"**{scope.name}**에서 " if scope else "") + f"**{food}** 산지로 근거가 있는 곳이에요."
    lines = [head]
    for q, r in rows[:12]:
        where = q.province if q.level != "북한" else f"{q.province}, 옛 지역"
        lines.append(f"- {q.short}({where}) — {r['food']}: {_rel_label(r)} "
                     f"({_src_short(r) if is_public(r) else source_name(r.get('source'))})")
    if len(rows) > 12:
        lines.append(f"- 외 {len(rows) - 12}곳")
    lines.append("특산물로 소개된 곳이라는 뜻이지 그 지역 상품만 좋다는 뜻은 아니고, 상품 산지는 판매처 표시로 확인해 주세요.")
    if any(q.level == "북한" for q, _ in rows):
        lines.append(_NORTH_NOTE)
    south = [q for q, _ in rows if q.level != "북한"]
    return {"md": "\n".join(lines), "chips": [f"{q.short} {food} 추천해 줘" for q in south[:3]], "shop": None, "kind": "food_places"}


def answer(text: str) -> dict | None:
    """지역 질문이면 {md, chips, shop(검색어|None), shop_note, kind} — 아니면 None."""
    text, ask = _ambiguity(text or "")
    if ask:
        return ask
    if text is None:
        return None
    r = role(text)
    if r is None:
        return None
    ms = find(text)
    if r == "food_places":
        m = _FOOD_PLACES.search(text)
        food = m["food"]
        scope_m = next((x for x in ms if x.end <= m.start("food") + 1 or x.start < m.start("food")), None)
        food = re.sub(r"^(?:은|는|에서|의)", "", food)
        if scope_m and scope_m.ambiguous:
            return _ask_which(scope_m)
        scope = scope_m.place if scope_m else None
        if scope and scope.level in ("시", "군", "북한"):
            return None                     # '봉화 송이 산지' — 시·군을 이미 말했으면 산지 목록 질문이 아니다
        food = re.sub(r"(?:은|는|이|가)$", "", food) if len(food) > 2 else food
        if not food or food in ("특산물", "지역", "농산물"):
            return None
        if scope is None and ("어디" in m.group(0) or not any(has(q.short, food) for q in _units(None))):
            return None                     # '감홍은 어디서 나와?' — 품종 산지는 품종 표가 답한다
        return _food_places(scope, food)
    if r == "seller":
        m = _SELLER.search(text)
        sm = next((x for x in ms if x.start < m.start()), None)
        if not sm or not sm.place:
            return None
        p, food = sm.place, m["food"]
        lines = [f"**{p.short}에서 파는 {food}**{'와' if not _eun(food).endswith('은') else '과'} **{p.short}산 {food}**는 달라요. "
                 "판매처·매장이 있는 곳은 산지 조건이 아니에요 — 산지는 상품의 원산지 표시"
                 + ("·축산물 이력번호" if re.search(r"한우|소고기|쇠고기|돼지|한돈", food) else "") + "로 확인해야 해요."]
        if (rr := has(p.short, food)):
            lines.append(f"참고로 {_eun(p.short)} {rr['food']} 산지로 소개된 곳이에요 ({_rel_label(rr)}). 그래도 그곳에서 파는 것만으로 "
                         "그 지역산이라고 보지는 않아요.")
        lines.append(f"상품을 찾을 때 '{p.short}' 표기는 판매자 표기로 보고, 확인 근거와 함께 따로 보여 드려요.")
        return {"md": " ".join(lines), "chips": [f"{p.short} {food} 추천해 줘"], "shop": None, "kind": "seller"}
    if r == "dish_style":
        dish = _local_dish(text)
        dm = next((x for x in find(dish) if x.place), None)
        place = dm.place.short if dm else dish[:2]
        north = bool(dm and dm.place.level == "북한")
        md = (f"**{dish}**{_eun(dish)[len(dish):]} {place}에서 유래한 음식 **방식(스타일)** 이름이에요 — 상품 이름에 있어도 "
              + ("북한에서 만들었거나 북한산 재료를 썼다는 뜻이 아니에요." if north else f"{place}에서 만들었거나 {place}산 재료라는 뜻은 아니에요.")
              + " 제조지와 원재료 원산지는 상품의 원산지·제조원 표시로 따로 확인해 주세요.")
        return {"md": md, "chips": [f"{dish} 추천해 줘"], "shop": None, "kind": "dish_style"}
    if not ms:
        return None
    if r == "dining":
        p = ms[0].place
        return {"md": "지역 식당·맛집 안내는 하지 않아요. " + (f"{p.short} 특산물이나 지역 음식 상품은 찾아 드릴 수 있어요." if p else ""),
                "chips": [f"{p.short} 특산물 알려줘"] if p else [], "shop": None, "kind": "dining"}
    target = next((m for m in ms if any(p_.level in ("시", "군", "북한") for p_ in m.places)), ms[0])   # 가장 작은 단위를 대상으로
    if target.ambiguous:
        return _ask_which(target)
    p = target.place
    if r == "north":
        return _north_answer(p, text) if p.level == "북한" else None
    if r == "membership":
        smalls = []
        for m in ms:
            if m.place and m.place.level in ("시", "군", "북한") and m.place not in smalls:
                smalls.append(m.place)
        if len(smalls) >= 2 and re.search(r"어디|어느|무슨", text):      # '양양 송이랑 봉화 송이는 어디 거야?'
            lines = []
            for q in smalls:
                lines.append("- " + _where(q) + ".")
            return {"md": "\n".join(lines), "chips": [f"{q.short} 특산물 알려줘" for q in smalls[:3]], "shop": None,
                    "kind": "membership"}
        asked_m = next((m for m in ms if m is not target and m.start > target.start and m.place
                        and m.place.level in ("권역", "광역")), None)
        asked = asked_m.place if asked_m else None
        if re.search(r"어디|어느|무슨", text):
            asked = None                                   # '어디야?'는 예·아니요 질문이 아니다
        if asked and p.level in ("시", "군", "광역", "북한"):
            areas = data().get("north_areas") or {}
            area_of = {w: a for a, al in areas.items() for w in [a, *al]}
            if p.level == "북한" and asked_m.word in area_of:          # '북청 사과는 함경도야?' — 황해도·평안도·함경도는 따로
                ok = area_of[asked_m.word] == p.province
            else:
                ok = (asked.level == "권역" and asked.food_region == p.food_region) or \
                     (asked.level == "광역" and asked.name in (p.province, p.name))
            head = "네. " if ok else "아니요. "
            return {"md": head + _where(p) + ".", "chips": [f"{p.short} 특산물 알려줘"], "shop": None, "kind": "membership"}
        return {"md": _where(p) + ".", "chips": [f"{p.short} 특산물 알려줘"], "shop": None, "kind": "membership"}
    if r == "specialty":
        if p.level == "북한":
            return _north_answer(p, text)
        if p.level not in ("시", "군"):
            return _group_specialties(p)
        rel = relations(p.short)
        ref = [x for x in reference_specialties(p) if not any(x in r_["food"] or r_["food"] in x for r_ in rel)]
        lines = [_where(p) + "."]
        hand = [r_ for r_ in rel if not is_public(r_)]
        pub = [r_ for r_ in rel if is_public(r_)]
        if rel:
            lines.append("**근거가 있는 품목**")
            for r_ in hand:
                what = "품종 전문 생산단지" if r_["rel"] == "variety_region" else "대표 품목"
                lines.append(f"- {r_['food']} — {what} ({_rel_label(r_)}: {source_name(r_.get('source'))})")
            for kind, label in (("geographical_indication", "지리적 표시 등록"), ("specialty", "지자체·공공기관이 특산물로 소개"),
                                ("production", "재배 현황 상위 품목")):
                rows = [r_ for r_ in pub if r_["rel"] == kind]
                if rows:
                    srcs = sorted({_src_short(r_) for r_ in rows})
                    lines.append(f"- {label}: " + "·".join(r_["food"] + (f"({r_['gi_no']})" if r_.get("gi_no") else "")
                                                           for r_ in rows[:10])
                                 + (f" 외 {len(rows) - 10}개" if len(rows) > 10 else "")
                                 + f" ({', '.join(srcs)})")
        if ref:
            lines.append(("**소개 자료에 자주 나오는 품목** (공식 확인 전): " if rel else
                          "**소개 자료에 자주 나오는 품목** (공식 확인 전 — 근거 확인 중이에요): ") + "·".join(ref))
        if not rel and not ref:
            lines.append("아직 정리된 특산물 자료가 없어요.")
        lines.append("상품명에 지역 이름이 있어도 원산지·제조지를 확인한 건 아니라서, 상품을 볼 때는 판매처 표시를 함께 확인해 주세요.")
        items = [r_["food"].split("·")[0].split("(")[0] for r_ in hand + pub if len(r_["food"]) <= 8][:3] + ref[:1]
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

_ASK_ONLY = re.compile(r"^\s*(?:추천|찾아|보여|골라|주문|구매|상품|사고\s*싶|살래|살게)")
_COD = re.compile(r"^(?:살|탕|포|전|필렛|뽈|곤이|머리|토막|지리|매운탕|조림)")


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
    dish = _local_dish(t)
    style = dish and not _is_brand(dish)
    ms = [m for m in find(t) if m.places and all(x.level not in ("권역", "북한") for x in m.places)
          and not (style and m.word in dish)          # '평양냉면'·'춘천닭갈비' — 음식 방식 이름이지 산지 조건이 아니다
          and not re.match(r"\s*식(?![가-힣]*(?:품|당|빵|초))", t[m.end:])]   # '전라도식'·'순창식' — 방식
    if any(x.level == "북한" for m in find(t) for x in m.places):
        return None                                   # 북한 지명 — 산지 조건으로 검색하지 않는다 (답은 answer 가)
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
    # 2026-12-16 실제 서버: '국내산 대구 추천해 줘'를 대구(지역) 산지의 '추천해'로 읽었다 — 품목 말이 없거나 생선 대구면 지역이 아니다
    if _ASK_ONLY.match(rest) or (m.word == "대구" and _COD.match(rest)):
        return None
    if (mm := _ORIG.match(rest)) and _SHOP_ANY.search(t) and mm["food"] not in ("특산물", "특산품", "지역", "쪽", "식"):
        return {**base, "kind": "origin", "food": mm["food"], "query": None}
    return None


def _verified_origin(card: dict) -> str | None:
    """운영팀 확인 기록표(data/partners/verified_values.csv)의 산지 값 — 항목 'origin'."""
    if not (card.get("partner") and card.get("pid")):
        return None
    try:
        from app.services.partners import verification

        for r in verification.load():
            if r["업체"] == card["partner"] and r["대상"] == str(card["pid"]) and r["항목"] in ("origin", "산지", "원산지"):
                return r["값"]
    except Exception:  # noqa: BLE001
        return None
    return None


def check_card(title: str | None, cond: dict, card: dict | None = None) -> tuple[str, str]:
    """상품의 지역 조건 판정 — 근거가 강한 것부터:
    ('확인됨') 운영팀 확인 기록 · ('고시') 업체가 준 산지 칸 · ('표기') 상품명의 지역 표기(판매자 표기) ·
    ('불일치') 산지 칸이 다른 지역 · ('확인 필요') 근거 없음.
    쿠팡 상품은 상세 원산지 표시를 받지 못해 상품명만 본다 (상세 페이지를 긁지 않음)."""
    flat = re.sub(r"\s+", "", title or "")
    words = cond["words"]
    card = card or {}
    if cond["kind"] in ("origin", "ingredient_origin"):
        if (v := _verified_origin(card)):
            ok = any(w in v for w in words)
            return ("확인됨" if ok else "불일치"), f"운영팀이 확인한 산지: {v}"
        if (v := card.get("trace_region")):
            ok = any(w in v for w in words)
            return ("확인됨" if ok else "불일치"), f"축산물 이력 기록상 사육지: {v}"
        if (v := card.get("origin_declared")):
            ok = any(w in v for w in words)
            return ("고시" if ok else "불일치"), f"판매처가 적은 산지: {v} (판매자 고시)"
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
    lines = [f"{kind}{_eul(kind)} 찾으셨어요. 쿠팡 상품은 상세 원산지 표시를 받지 못해 **상품명의 지역 표기(판매자 표기)**로만 "
             "봤고, 업체 제공 상품은 판매처가 적은 산지 칸으로 봤어요 — 근거가 없는 상품은 '확인 필요'로 따로 두고 함께 견주지 "
             "않았어요. 원산지·제조지는 판매처 표시에서 꼭 확인해 주세요."]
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
