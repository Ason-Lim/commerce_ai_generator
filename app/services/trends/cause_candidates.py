"""급상승 '이유 후보' 찾기 (2026-12-24 사용자: 로봇이 검색해서 왜 뜨는지 찾게).

계기: 소문난할아버지김 — 블로그 최신 글은 모두 급증 뒤에 쓴 글이라 AI 추정이 2023년 이야기를 이유로 적었다.
그래서 ① 검색이 실제로 뛴 날을 찾고 ② 그 앞뒤 며칠의 뉴스·유튜브·인스타그램만 모아 ③ 관리자 화면에 '후보'로 보여 준다.

원칙
  * 후보일 뿐이다 — 손님 화면에는 나가지 않는다. 사람이 열어 보고 '확인된 원인 출처'(keyword_events)로 적은 것만 나간다.
  * 제목·날짜·주소·매체만 남긴다. 기사 요약은 이름이 들어 있는지 볼 때만 쓰고 저장하지 않는다. 인스타그램은 글 내용을 읽지 않는다.
  * 날짜가 맞는다는 것이 원인이라는 뜻은 아니다. 식품 이름이 없는 기사는 match='clue'(간접 단서)로 나눈다.
  * 검색이 실패한 것과 '찾아봤지만 없음'을 나눈다 (status failed / none).
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import statistics
from collections import Counter
from collections.abc import Callable, Iterable
from itertools import combinations

log = logging.getLogger(__name__)

LOOKBACK = 21  # 이 날 수 안에서 뛴 날을 찾는다
JUMP, RISE = 1.6, 0.15  # 앞 3일 중앙값의 배수 · 기간 최고값 대비 오른 폭
MAX_SPIKES = 3
BEFORE, AFTER = 3, 1  # 뛴 날의 며칠 전 ~ 며칠 뒤까지를 '맞는 날짜'로 보는가
MAX_ROWS, MAX_BODY_ROWS, MAX_CLUE_ROWS = 6, 2, 2  # 본문 요약에만 이름이 있는 기사는 2개까지
YT_ENOUGH = 2  # 이름이 든 기사가 이만큼 있으면 유튜브 검색(하루 한도가 작다)은 하지 않는다
IG_WEEK, IG_RESERVE = 30, 6  # 메타: 7일에 서로 다른 해시태그 30개 — 레시피 쪽 몫을 남긴다

_PARTICLE = r"(?:이|가|은|는|을|를|의|도|와|과|로|으로|에|만)?"
# 원인이 아니라 후기·판매 글에 늘 나오는 말
_STOP = set(
    """추천 후기 리뷰 가격 구매 구매처 구매방법 방법 주문 매장 파는곳 파는 맛집 레시피 만들기 만드는법 만드는 보관 보관법 사용법 활용
요리 효능 효과 칼로리 정리 총정리 비교 종류 차이 진짜 솔직 내돈내산 먹는법 오늘 아침 점심 저녁 겨울 가을 여름 봄 선물 세트 선물세트 할인 특가
핫딜 쿠팡 네이버 스토어 스마트스토어 온라인 택배 배송 무료 최저가 정보 소개 이유 어디 어디서 살까 언제 얼마 지금 요즘 바로 그냥 이렇게 있는 없는 하는
좋은 맛있는 맛있게 간단 간단한 초간단 집에서 우리 정말 역시 드디어 직접 함께 그리고 먹어본 먹고 가능 확인 재입고 품절 대란 화제 유명한 유명해진
시간 주소 예약 반한 극찬 언급 언급한 소개한 찾는 인생 별미 밀키트 대박 최고 도착 개봉기 언박싱 카페 케이크 디저트 음식 조미료 일본 메뉴 특식 아이와 영상 쇼츠 shorts vlog 브이로그 일상 크리스마스 연말 파티 금요일 토요일 일요일 월요일 화요일 수요일 목요일 알려드립니다""".split()
)


def _why(exc: Exception) -> str:
    """기록용 — 우리 검색 오류는 HTTP 번호까지, 나머지는 종류만 (주소에 든 열쇠가 기록에 남지 않게)."""
    return str(exc) if type(exc).__name__ == "SearchError" else type(exc).__name__


def _day(text: str | None) -> dt.date | None:
    try:
        return dt.date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def flat(text: str) -> str:
    return re.sub(r"[\s·\-_/()\[\]]+", "", (text or "").lower())


# ── ① 뛴 날 ──────────────────────────────────────────────────────────────────
def spike_days(series: list[dict], limit: int = MAX_SPIKES) -> list[str]:
    """앞 3일보다 뚜렷하게 뛴 날 — 많이 뛴 순으로 limit 개를 골라 날짜순으로. 서서히 오르기만 했으면 []."""
    pts = [(p["date"], float(p.get("value") or 0)) for p in series or [] if p.get("date")]
    if len(pts) < 4:
        return []
    first = max(3, len(pts) - LOOKBACK)
    top = max(v for _d, v in pts[first:])
    if top <= 0:
        return []
    found = []
    for i in range(first, len(pts)):
        before = statistics.median(v for _d, v in pts[i - 3 : i])
        rise = pts[i][1] - before
        if pts[i][1] > pts[i - 1][1] and rise >= RISE * top and pts[i][1] >= JUMP * max(before, 0.01 * top):
            found.append((rise, pts[i][0]))
    return sorted(d for _r, d in sorted(found, reverse=True)[:limit])


def fit(day: str | None, spikes: list[str]) -> tuple[str, int] | None:
    """(맞는 뛴 날, 며칠 차이). 음수 = 뛰기 전. 맞는 날이 없으면 None."""
    d = _day(day)
    if d is None:
        return None
    lags = [(s, (d - dt.date.fromisoformat(s)).days) for s in spikes]
    lags = [x for x in lags if -BEFORE <= x[1] <= AFTER]
    return min(lags, key=lambda x: (abs(x[1]), x[1])) if lags else None


# ── ② 이름 맞추기 ─────────────────────────────────────────────────────────────
def spaced(keyword: str, titles: Iterable[str]) -> str:
    """붙여 쓴 검색어의 띄어쓰기를 실제 글 제목에서 배운다 ('오설록해리포터' → '오설록 해리포터'). 없으면 그대로."""
    name = re.sub(r"\s+", "", keyword or "")
    if len(name) < 4 or " " in (keyword or "").strip():
        return (keyword or "").strip()
    rx = re.compile(r"(?<![가-힣A-Za-z0-9])" + r"\s*".join(map(re.escape, name)), re.I)
    seen = Counter(re.sub(r"\s+", " ", m.group(0)) for t in titles for m in rx.finditer(t or ""))
    split = [(n, s) for s, n in seen.items() if " " in s]
    return max(split)[1] if split else name


def matcher(keyword: str, form: str | None = None) -> Callable[[str], bool]:
    """글에 그 식품 이름이 있는가. '팥' 이 '팥죽' 에, '한효주 김' 이 '한효주 김고은' 에, '할아버지김' 이 '할아버지 김일성' 에
    붙지 않게 — 짧은 이름이나 띄어 쓴 한 글자 끝말은 그 뒤가 낱말의 끝이어야 한다."""
    words = (form or keyword or "").split()
    name = re.sub(r"\s+", "", keyword or "")
    if not name:
        return lambda _t: False
    gap, end = r"[\s'\"‘’“”·\-]*", _PARTICLE + r"(?![가-힣A-Za-z0-9])"
    if len(name) <= 2:
        body = r"(?<![가-힣A-Za-z0-9])" + gap.join(map(re.escape, name)) + end
    else:
        head, last = gap.join(map(re.escape, name[:-1])), re.escape(name[-1])
        tail_alone = len(words[-1]) == 1
        body = f"{head}(?:{last}{end if tail_alone else ''}|{gap}{last}{end})"
        if not tail_alone:  # '애슐리 홈파티 세트' 처럼 끝 낱말이 두 글자 이상이면 경계를 보지 않는다
            body += "|" + gap.join(map(re.escape, name[:-2])) + gap + re.escape(name[-2:])
    parts = [body]
    if len(words) == 2 and all(len(w) >= 2 for w in words):  # 가까이 떨어져 있어도 된다 ('오설록이 해리포터와')
        a, b = map(re.escape, words)
        parts.append(f"{a}.{{0,12}}{b}|{b}.{{0,12}}{a}")
    rx = re.compile("|".join(parts), re.I)
    return lambda text: bool(rx.search(text or ""))


def clue_words(keyword: str, titles: list[str], form: str | None = None, limit: int = 3) -> list[str]:
    """글 제목에 되풀이되는 사람·프로그램 이름 후보 (판매·후기 말과 식품 이름은 뺀다)."""
    name = flat(keyword)
    counts: Counter = Counter()
    for t in titles:
        counts.update({w for w in re.findall(r"[가-힣]{2,8}|[A-Za-z]{3,12}", (t or "").lower())})
    for w in list(counts):  # '한효주도'·'한효주가' → '한효주'
        stem = re.sub(r"(?:이|가|은|는|을|를|의|도|와|과|로|으로|에)$", "", w)
        if stem != w and (stem in counts and len(stem) >= 2 or len(stem) >= 3):
            counts[stem] += counts.pop(w)
    own = [flat(w) for w in (form or "").split() if len(w) >= 2 and flat(w) != name]
    need = max(3, round(len(titles) * 0.08))
    ranked = sorted(counts.items(), key=lambda x: (-x[1], -len(x[0]), x[0]))
    out = [w for w, n in ranked if n >= need and w not in _STOP and name not in w and w not in name]
    if len(out) == 1:  # 하나뿐이면 식품 이름의 낱말('한효주 김'의 '한효주')과 짝짓는다
        out += [w for w in own if w not in out][:1]
    return out[:limit]


# ── ③ 모으기 ─────────────────────────────────────────────────────────────────
def _row(kind: str, hit: dict, spike: tuple[str, int], match: str, in_title: bool) -> dict:
    return {
        "kind": kind,
        "title": (hit.get("title") or "")[:160],
        "url": hit.get("link"),
        "date": hit.get("date"),
        "source": hit.get("source"),
        "spike": spike[0],
        "lag": spike[1],
        "match": match,
        "in_title": in_title,
        "same": 1,
    }


def _merge(rows: list[dict]) -> list[dict]:
    """같은 주소는 하나로, 거의 같은 제목(받아쓴 기사)은 먼저 나온 것 하나에 건수만 더한다."""
    out: list[dict] = []
    urls: set[str] = set()
    for r in sorted(rows, key=lambda r: (r["match"] != "name", r["date"] or "")):
        if r["url"] in urls:
            continue
        urls.add(r["url"])
        words = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", r["title"]))
        twin = next(
            (
                o
                for o in out
                if o["kind"] == r["kind"] == "news"
                and words
                and len(words & o["_w"]) >= 2
                and len(words & o["_w"]) / min(len(words), len(o["_w"])) >= 0.5
            ),
            None,
        )
        if twin:
            twin["same"] += 1
            continue
        out.append({**r, "_w": words})
    return out


def _order(r: dict):
    return (r["match"] != "name", not r["in_title"], abs(r["lag"]), r["lag"] > 0, -r["same"], r["date"] or "")


QUIZ = re.compile(r"퀴즈|캐시워크|캐시닥|오퀴즈|돈버는")  # 정답 낱말일 뿐인 앱 퀴즈 기사 (12-24 '생크림'에 카카오뱅크 퀴즈가 섞임)


def find(
    item: dict,
    *,
    news: Callable[[str, str], list[dict]] | None = None,
    blog: Callable[[str], list[dict]] | None = None,
    video: Callable[[str, dt.date, dt.date], list[dict]] | None = None,
) -> dict:
    """한 키워드의 후보. news(검색어, 'sim'|'date') · video(검색어, 시작일, 끝날) → [{title, link, date, source, desc?}]."""
    kw = item.get("keyword") or ""
    spikes = spike_days(item.get("series") or [])
    out: dict = {"spikes": spikes, "rows": [], "checked": [], "failed": [], "clues": []}
    if not spikes:
        return {**out, "status": "gradual"}

    def ask(name: str, call: Callable, *args) -> list[dict]:
        try:
            got = call(*args) or []
        except Exception as exc:  # noqa: BLE001 — 한 곳이 안 돼도 나머지는 찾는다
            log.info("cause candidates %s failed: %s", name, _why(exc))
            if name not in out["failed"]:
                out["failed"].append(name)
            return []
        if name not in out["checked"]:
            out["checked"].append(name)
        return got

    blog_info = item.get("blog") or {}
    posts = ask("blog", blog, kw) if blog else []
    posts = posts or [*(blog_info.get("around_onset") or []), *(blog_info.get("latest") or [])]
    titles = [t for t in dict.fromkeys(p.get("title") or "" for p in posts) if t]
    form = spaced(kw, titles)
    named = matcher(kw, form)
    rows: list[dict] = []

    if news:
        for sort in ("sim", "date"):
            for h in ask("news", news, form, sort):
                when = fit(h.get("date"), spikes)
                if when and not QUIZ.search(h.get("title") or "") and named(f"{h.get('title')} {h.get('desc') or ''}"):
                    rows.append(_row("news", h, when, "name", named(h.get("title") or "")))
    direct = _merge(rows)
    if video and len(direct) < YT_ENOUGH:
        start = dt.date.fromisoformat(spikes[0]) - dt.timedelta(days=BEFORE)
        end = dt.date.fromisoformat(spikes[-1]) + dt.timedelta(days=AFTER)
        for h in ask("youtube", video, form, start, end):
            when = fit(h.get("date"), spikes)
            if when and named(h.get("title") or ""):
                rows.append(_row("youtube", h, when, "name", True))
    if news and len(direct) < YT_ENOUGH:  # 이름이 든 기사가 적을 때만 — 함께 나오는 사람·프로그램 이름으로 한 번 더
        yt = [t.get("title") or "" for t in (item.get("youtube") or {}).get("titles") or []]
        words = clue_words(kw, titles + yt, form)
        out["clues"] = words
        for a, b in combinations(words, 2):
            for h in ask("news", news, f"{a} {b}", "sim"):
                text = flat(h.get("title") or "")  # 요약까지 보면 무관한 기사가 섞인다 (12-24 실제 시험)
                when = fit(h.get("date"), spikes)
                if when and a in text and b in text:
                    rows.append(_row("news", h, when, "clue", False))
    merged = sorted(_merge(rows), key=_order)
    clue = [r for r in merged if r["match"] == "clue"][:MAX_CLUE_ROWS]
    titled = [r for r in merged if r["match"] == "name" and r["in_title"]][:MAX_ROWS]
    body = [r for r in merged if r["match"] == "name" and not r["in_title"]][:MAX_BODY_ROWS]
    keep = (titled + body)[:MAX_ROWS] + clue
    out["rows"] = [{k: v for k, v in r.items() if k != "_w"} for r in keep]
    tried = [x for x in out["checked"] if x != "blog"]
    out["status"] = "ok" if keep else "none" if tried else "failed" if out["failed"] else "unavailable"
    return out


def add_instagram(items: list[dict], social, new_tags: int = 3) -> None:
    """인기 게시물 주소와 날짜만 (글 내용은 읽지 않음). 새 해시태그는 하루 new_tags 개, 이번 주 한도에서 레시피 몫을 남긴다.
    이름이 든 기사가 없는 키워드부터 쓴다. 이번 주에 이미 본 해시태그는 한도에 들지 않아 다시 본다."""
    if social is None:
        return
    try:
        used = set(social.searched_tags())
    except Exception as exc:  # noqa: BLE001 — 남은 한도를 모르면 쓰지 않는다
        log.info("instagram budget unknown: %s", _why(exc))
        for it in items:
            (it.get("cause_candidates") or {}).setdefault("failed", []).append("instagram")
        return
    left = min(new_tags, max(0, IG_WEEK - IG_RESERVE - len(used)))

    def no_article(it: dict) -> bool:
        return not any(r["match"] == "name" for r in it["cause_candidates"]["rows"])

    for it in sorted(
        (i for i in items if (i.get("cause_candidates") or {}).get("spikes")), key=lambda i: not no_article(i)
    ):
        c = it["cause_candidates"]
        tag = re.sub(r"[^\w가-힣]", "", it["keyword"])
        if tag not in used:
            if left <= 0:
                continue
            left -= 1
            used.add(tag)
        try:
            posts = social.top(tag)
        except Exception as exc:  # noqa: BLE001
            log.info("instagram failed: %s", _why(exc))
            c["failed"].append("instagram")
            continue
        c["checked"].append("instagram")
        hits = [(p, when) for p in posts if (when := fit(p.get("date"), c["spikes"]))]
        hits.sort(key=lambda x: -(x[0].get("likes") or 0))
        for p, when in hits[:2]:
            c["rows"].append(
                {
                    **_row(
                        "instagram",
                        {**p, "title": f"인스타그램 #{tag} 인기 게시물", "source": "인스타그램"},
                        when,
                        "name",
                        False,
                    ),
                    "likes": p.get("likes"),
                }
            )
        if c["rows"]:
            c["status"] = "ok"
        elif c["status"] in ("failed", "unavailable"):
            c["status"] = "none"


def for_ai(found: dict | None) -> dict | None:
    """AI 추정에 함께 줄 것 — 이름이 든 후보의 날짜·제목만."""
    rows = [
        f"{r['date']} {r['title']}"
        for r in (found or {}).get("rows") or []
        if r["match"] == "name" and r["kind"] != "instagram"
    ][:6]
    return {"검색이 뛴 날": found["spikes"], "그 무렵 기사·영상": rows} if rows else None
