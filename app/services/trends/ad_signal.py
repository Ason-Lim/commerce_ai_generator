"""광고·쇼핑몰 노출로 오른 급상승일 수 있다는 표시 (2026-12-07 사용자 — '구운대구슬라이스').

'구운대구슬라이스'는 블로그 글·유튜브 영상은 0건인데 데이터랩 검색량이 3주 동안 꾸준히 오르고 식품 순위가 365→57위로 올랐다.
원인은 홍콩 광고주의 유튜브 동영상 광고였다 (Google 광고 투명성 센터에서 확인). 콘텐츠(글·영상)가 늘지 않았는데 검색만 꾸준히
오르면 광고나 쇼핑몰 노출이 원인일 수 있으니, 관리자 키워드 화면에 '광고 투명성 센터에서 확인해 보기'를 띄운다.

* 원인을 단정하지 않는다 — '…일 수 있어요'와 확인할 곳만. 고객 화면·글에는 쓰지 않는다 (관리자용).
* 확인된 원인 출처가 이미 있으면 띄우지 않는다.
"""

from __future__ import annotations

import datetime as dt
from urllib.parse import quote

MIN_RATIO = 5.0  # 평소의 이 배수 이상
MIN_DAYS = 7  # 추정 시작일부터 이만큼 이어져야 '꾸준히'
ADS_CENTER = "https://adstransparency.google.com/?region=KR"


def _days(a: str | None, b: str | None) -> int | None:
    try:
        return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
    except TypeError, ValueError:
        return None


def check(item: dict | None, *, has_cause: bool = False) -> dict | None:
    """급상승 리포트 한 줄 → {'reason', 'youtube_known', 'links': [...]} 또는 None."""
    if not isinstance(item, dict) or has_cause or item.get("status") != "surging":
        return None
    blog, yt, rk = item.get("blog") or {}, item.get("youtube"), item.get("rank_trend") or {}
    if blog.get("status") == "ok" and (blog.get("posts") or 0) > 0:
        return None
    if isinstance(yt, dict) and (yt.get("status") == "ok" or (yt.get("recent") or 0) > 0):
        return None
    if not rk.get("improved") or (item.get("ratio_recent") or 0) < MIN_RATIO:
        return None
    series = item.get("series") or []
    last = series[-1]["date"] if series else None
    span = _days(item.get("onset"), last)
    if span is None or span < MIN_DAYS:
        return None
    first, best = rk.get("first") or {}, rk.get("best") or {}
    rank = f"식품 순위({first['rank']}→{best['rank']}위)" if first.get("rank") and best.get("rank") else "식품 순위"
    kw = item.get("keyword") or ""
    return {
        "reason": (
            f"블로그 글{'·유튜브 영상' if isinstance(yt, dict) else ''}은 늘지 않았는데 검색량(평소의 {item.get('ratio_recent')}배)과 "
            f"{rank}가 {item.get('onset')}부터 {span}일 동안 함께 올랐어요. 광고나 쇼핑몰 노출로 오른 것일 수 있어요."
        ),
        "youtube_known": isinstance(yt, dict),
        "how": "광고 투명성 센터에서 상품을 파는 쇼핑몰 주소나 광고주 이름을 검색하고, 기간을 추정 시작일 전후로 맞춰 광고가 언제 시작됐는지 봐요. "
        "확인되면 아래 '확인된 원인 출처'에 종류 '광고'로 적어요 (링크가 없으면 '확인한 곳'만).",
        "links": [
            {"label": "Google 광고 투명성 센터", "url": ADS_CENTER},
            {"label": "쿠팡에서 찾아보기", "url": "https://www.coupang.com/np/search?q=" + quote(kw)},
        ],
    }
