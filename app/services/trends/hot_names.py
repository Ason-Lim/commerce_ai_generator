"""급상승 검색어를 손님이 읽기 쉽게 (2026-12-24 사용자 요청) — 표는 data/hot_names.csv.

* display: 띄어 쓴 화면 이름. 상품을 찾을 때는 늘 원래 검색어를 쓴다.
* what: 무엇인지 한 줄. 표에 있는 것만 보이고, 모르면 비운다 (짐작하지 않는다).
* aliases: 같은 상품을 부르는 다른 검색어. 한 카드로 묶되 배수는 더하거나 평균 내지 않는다.
* event: 행사 달력의 날짜 ('동지 12/22'). 검색이 늘어난 까닭이라고 말하지 않는다. 지난 날이면 '지남'을 붙이고 목록 뒤로 보낸다.
* size: 검색어에 붙은 중량('상추4kg' → 이름 '상추', size '4kg'). 찾을 때는 늘 원래 검색어 그대로다.
* kind·section: 식품이 아닌 이름(판매자·건강 성분·묶음)과 무엇인지 모르는 이름('확인 중')은 식품 뒤에 따로 보인다 (2026-12-26 사용자).
* more: 두 번째 버튼 '고르는 법'이 물을 말. 고르는 법을 답할 식품을 모르면 비운다 (모르는 상표를 AI가 지어내 설명하지 않게).
외부 호출 없음.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[3] / "data" / "hot_names.csv"
# 원료·제품 번호가 붙은 이름('코앤삼백초lhf618')은 식품 이름으로 읽히지 않는다 — '귤10kg'·'mct오일' 은 그대로 둔다
_CODE = re.compile(r"[a-z]{2,}-?\d{3,}", re.I)
_GIFT = re.compile(r"^(\S{2,}?)(선물세트)$")
_SIZE = re.compile(r"\s*\d+(?:\.\d+)?(?:kg|g|ml|l|개입|개|팩|봉|박스)$", re.I)
# 원료·성분 이름 — '유산균'·'비타민'처럼 음식 이름으로 볼 수 없는 것. '홍삼'·'블루베리즙'은 먹는 식품이라 두지 않는다
_INGREDIENT = re.compile(
    r"다당체|추출물|추출분말|콜라겐|비타민|유산균|효소|오메가3?|코엔자임|글루타치온|피크노제놀|보스웰리아|아세로라"
    r"|피세틴|루테인|프로바이오틱스|콘드로이친|글루코사민|베르베린|멜라토닌|엽산|마그네슘|칼슘|아연$|철분"
)
UNKNOWN = "확인 중"
ASIDE = ("판매자", "건강 성분", "묶음", UNKNOWN)        # 식품 목록 뒤 '따로 보기'에 놓는 갈래
# 이름에 음식 말이 들어 있으면 글이 없어도 식품이다 ('구운대구슬라이스'·'황새치뱃살'·'밀치회')
_FOODISH = re.compile(
    r"(?:회|살|구이|볶음|조림|무침|국|탕|죽|면|빵|떡|잼|즙|차|액|소스|오일|가루|분말|주스|음료|슬라이스|필렛|진미채|부각|튀김|꿀)$"
)
_SHOP = re.compile(r"(?:스토어|쇼핑몰)$")     # 이름이 스스로 가게라고 말하는 것만 — '유통'·'농산'은 상표일 수 있어 두지 않는다
_USE_ASK = re.compile(r"(?:어떤|무슨)\s*(?:요리|음식)에|어디에\s*(?:쓰|써|넣)|어떻게\s*(?:쓰|써|사용)|활용(?:법|하)|용도")
EVENT_BEFORE, EVENT_AFTER = 14, 3        # 행사 14일 전부터 3일 뒤까지만 날짜를 붙인다


def norm(keyword: str | None) -> str:
    return re.sub(r"\s+", "", keyword or "").lower()


@lru_cache(maxsize=4)
def _read(path: str, _mtime: float) -> dict[str, dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = csv.DictReader(line for line in fh if not line.startswith("#"))
        return {norm(r["keyword"]): {k: (v or "").strip() for k, v in r.items() if k} for r in rows}


def table() -> dict[str, dict]:
    try:
        return _read(str(DEFAULT), DEFAULT.stat().st_mtime)
    except OSError:
        return {}


def find(keyword: str | None) -> dict | None:
    return table().get(norm(keyword))


def bare(keyword: str | None) -> str:
    """중량을 뗀 이름 — '상추4kg' → '상추'. 이름이 남지 않으면 그대로."""
    return _SIZE.sub("", keyword or "").strip() or (keyword or "")


def size(keyword: str) -> str | None:
    name = bare(keyword)
    return keyword[len(name) :].strip() or None if keyword.startswith(name) else None


def _row(keyword: str) -> dict:
    """화면에 보일 말을 찾는 줄 — 중량이 붙은 검색어는 앞 이름의 줄을 쓴다."""
    return find(keyword) or find(bare(keyword)) or {}


def hidden(keyword: str) -> bool:
    return bool(_CODE.search(keyword or ""))


def group(keyword: str) -> str:
    return _row(keyword).get("group") or norm(bare(keyword))


def display(keyword: str) -> str:
    if row := find(keyword):
        return row["display"] or keyword
    if got := size(keyword):                # '상추4kg' → '상추 4kg'
        return f"{display(bare(keyword))} {got}"
    return _GIFT.sub(r"\1 \2", keyword)


def _more(keyword: str) -> dict | None:
    from app.services.ai import guides
    from app.services.trends import examples

    row, plain = _row(keyword), bare(keyword)
    if row.get("uses"):
        return {"label": "어떤 요리에 쓰나요", "ask": f"{display(plain)} 어떤 요리에 써?"}
    food = row.get("guide")
    # 표에 없으면 고르는 법 자료가 있거나 과일·수산·고기인 것이 분명한 이름만
    if not row and (guides.find(plain) or examples.known_art(plain) in ("fruit", "seafood", "meat")):
        food = plain
    return {"label": "고르는 법", "ask": f"{food} 고를 때 뭘 봐야 해?"} if food else None


def _events(day: str | None) -> list[dict]:
    from app.services.trends import tags

    try:
        today = dt.date.fromisoformat(day or "")
    except ValueError:
        return []
    out = []
    for e in tags.season_events(today - dt.timedelta(days=EVENT_AFTER)):
        ahead = (dt.date.fromisoformat(e["date"]) - today).days
        if e["date"] == e["end_date"] and ahead <= EVENT_BEFORE:       # 날짜가 하루로 정해진 행사만
            out.append(e)
    return out


def _event(keyword: str, events: list[dict], today: str | None) -> tuple[str | None, bool]:
    """(행사와 날짜, 지난 행사인가). 이름에 든 행사가 먼저, 그다음은 다가오는 행사, 지난 것뿐이면 가장 최근 것."""
    from app.services.trends import tags

    kw = norm(keyword)
    hits = [e for e in events if tags.season_match(kw, [e])]
    if not hits:
        return None, False

    def order(e: dict) -> tuple:
        past, n = bool(today) and e["date"] < today, dt.date.fromisoformat(e["date"]).toordinal()
        return not (e["stem"] and e["stem"] in kw), past, -n if past else n

    e = min(hits, key=order)
    past, day = bool(today) and e["date"] < today, dt.date.fromisoformat(e["date"])
    return f"{e['event']} {day.month}/{day.day}" + (" 지남" if past else ""), past


def kind(keyword: str, blog: dict | None = None, read: dict | None = None) -> str | None:
    """식품이 아닌 갈래. 표(사람이 확인) → 아침에 AI 가 블로그 제목으로 읽어 둔 것(name_kind) → 이름 규칙 순서.
    None 이면 식품. 아는 이름도 아니고 블로그 글도 없으면 '확인 중' — 뜻을 짐작하지 않는다."""
    if row := _row(keyword):
        return row.get("kind") or None
    if _INGREDIENT.search(keyword):
        return "건강 성분"
    if _SHOP.search(keyword):
        return "판매자"
    # 2026-12-27 '다정이네천연벌꿀': 앞의 가게 이름만 보고 판매자로 읽었다 — 음식 말로 끝나면 그 가게의 식품이다
    if (read or {}).get("kind") == "판매자" and _FOODISH.search(bare(keyword)):
        return None
    if (read or {}).get("kind"):
        return None if read["kind"] == "식품" else read["kind"]
    if (blog or {}).get("posts") == 0 and not _known(bare(keyword)):
        return UNKNOWN
    return None


def _known(name: str) -> bool:
    from app.services.ai import guides
    from app.services.trends import card_photo, examples

    return bool(_FOODISH.search(name) or guides.find(name) or examples.known_art(name) or card_photo.photo_of(name))


def labels(keyword: str, events: list[dict], *, today: str | None = None, blog: dict | None = None,
           read: dict | None = None) -> dict:
    row, name, what_kind = _row(keyword), bare(keyword), kind(keyword, blog, read)
    event, past = _event(keyword, events, today)
    food = (read or {}).get("food")
    return {"display": display(name), "size": size(keyword), "what": row.get("what") or None, "aliases": [],
            "event": event, "kind": what_kind, "section": "aside" if past or what_kind in ASIDE else "food",
            "food": food if what_kind not in ASIDE else None,       # 상표 이름('하모니과메기')이 가리키는 식품 — 사진 고를 때
            "more": None if what_kind in ASIDE and not row else _more(keyword)}


def events_for(day: str | None) -> list[dict]:
    try:
        return _events(day)
    except Exception:  # noqa: BLE001 — 날짜 표시는 덤: 달력을 못 읽어도 목록은 그대로
        return []


def brands() -> dict[str, str]:
    """{띄어쓰기 없는 이름: 검색어} — 이름만으로 알기 어려운 상표·별명·판매자 이름."""
    return {k: r["keyword"] for k, r in table().items() if r.get("brand")}


def product_names(query: str | None) -> dict | None:
    """상표·별명·판매자 이름으로 찾을 때 상품명에 있어야 하는 이름 — {'name', 'find': [...], 'other': 칸 이름 | None}.
    2026-12-24 사용자 PDF: '지리델피아'에 필라델피아 치즈케익을, '한효주 김'에 다른 상표 김을 먼저 권했다."""
    row = find(query)
    if not row or not row.get("brand"):
        return None
    return {"name": row["display"] or row["keyword"],
            "find": [n.strip() for n in (row.get("find") or row["display"] or row["keyword"]).split("|") if n.strip()],
            "other": row.get("other") or None}


def in_title(name: str, title: str | None) -> bool:
    """이름의 낱말이 모두 상품명에 있나 — 띄어쓰기는 보지 않는다 ('소문난 할머니김' ~ '소문난할머니김 수제 파래')."""
    flat = norm(title)
    return norm(name) in flat or all(w.lower() in flat for w in name.split())


def only_named(query: str | None, cards: list[dict]) -> list[dict]:
    """보던 후보를 다시 고르거나 더 찾을 때도 이름이 맞는 상품만. 표에 없는 검색어는 그대로."""
    row = product_names(query)
    return [c for c in cards if any(in_title(n, c.get("title")) for n in row["find"])] if row else cards


def about(query: str | None) -> dict | None:
    """상품을 찾은 말이 이름만으로 알기 어려운 뜨는 식품이면 {'line', 'more'} — 대화의 상품 화면에 붙인다."""
    row = find(query)
    if not row or not row.get("brand") or not row.get("what"):
        return None
    name = row["display"] or row["keyword"]
    from app.services.ai import guides

    return {"line": f"**{name}**{guides._eun(name)[len(name):]} {row['what']}", "more": _more(row["keyword"])}


def use_answer(text: str | None) -> dict | None:
    """'웨이파 어떤 요리에 써?' — 표에 쓰임을 적어 둔 조미료면 {'md', 'chips'} (2026-12-26: 카드 버튼을 눌렀는데 상품부터 나왔다)."""
    if not _USE_ASK.search(text or ""):
        return None
    flat = norm(text)
    row = next((r for k, r in table().items() if r.get("uses") and (k in flat or norm(r["display"]) in flat)), None)
    if row is None:
        return None
    from app.services.ai import guides

    name = row["display"] or row["keyword"]
    return {"md": f"**{name}**{guides._eun(name)[len(name):]} {row['what']}\n\n{row['uses']}", "chips": [f"{name} 추천해줘"]}
