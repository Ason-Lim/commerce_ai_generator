"""HACCP 제품별 인증 기록 (2026-12-23 사용자 요청 · 한국식품안전관리인증원 CertPrdListService, 공공데이터포털 15033303).

'HACCP 맞아?'에 상품명 표기만 짚던 것에 인증 기록을 더한다.
- 잇는 법은 원재료와 같다: 상품명 → 영양 자료(이름이 빠짐없이 맞을 때만) → **품목제조보고번호** → 인증 기록. 이름으로 찾지 않는다.
- 기록이 없다고 '인증이 없다'고 하지 않는다 (번호가 바뀌었거나 아직 올라오지 않았을 수 있다).
- 하루 동안 다시 쓴다. 키가 없거나 실패하면 예전처럼 상품명 표기만 말한다.
"""

from __future__ import annotations

import os
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

URL = "https://apis.data.go.kr/B553748/CertPrdListService/getCertPrdListService"
KEY_ENVS = (
    "DATA_GO_KR_SERVICE_KEY",
    "KAT_REALTIME_API_KEY",
    "MFDS_NUTRITION_API_KEY",
)  # 공공데이터포털 키는 계정에 하나
API = "haccp"
_TTL = 24 * 3600
# 2026-12-23 맥 실제 호출: 답이 오면 0.5초 안, 가끔 아예 안 온다 → 오래 기다리지 않고 한 번 더 묻는다
TIMEOUT = 2
TRIES = 2
_CACHE: dict[str, tuple[float, dict | None]] = {}


class Unavailable(Exception):
    """조회할 수 없음 (키 없음·미승인·연결 실패·하루 한도)."""


def service_key() -> str:
    got = next((v for k in KEY_ENVS if (v := (os.environ.get(k) or "").strip().strip("'\""))), "")
    return urllib.parse.unquote(got)


def _dicts(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _dicts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _dicts(v)


def parse(data: object, report: str) -> dict | None:
    """응답에서 이 품목보고번호의 기록 하나. 정상 응답이 아니면 Unavailable."""
    all_ = list(_dicts(data))
    code = next((str(d["resultCode"]) for d in all_ if "resultCode" in d), "")
    if code not in ("OK", "00", "0"):
        raise Unavailable(code or "응답 형식")
    hit = next((d for d in all_ if str(d.get("prdlstReportNo") or "").strip() == report and d.get("appointno")), None)
    return (
        {"no": str(hit["appointno"]), "name": hit.get("prdlstNm") or "", "company": hit.get("company") or ""}
        if hit
        else None
    )


def by_report(report: str, *, http=None) -> dict | None:
    """품목제조보고번호 → {'no','name','company'} · 기록이 없으면 None · 못 물으면 Unavailable."""
    from app.services import public_usage

    if (hit := _CACHE.get(report)) and time.time() - hit[0] < _TTL:
        public_usage.record(API, "cache_hit")
        return hit[1]
    key = service_key()
    if not key:
        raise Unavailable("인증키 없음")
    if public_usage.over_limit(API):
        raise Unavailable("하루 한도")
    if http is None:
        import requests as http
    got = why = None
    for _ in range(TRIES):
        public_usage.record(API, "call")
        try:
            r = http.get(
                URL,
                params={
                    "ServiceKey": key,
                    "prdlstReportNo": report,
                    "returnType": "json",
                    "numOfRows": 10,
                    "pageNo": 1,
                },
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                raise Unavailable(f"HTTP {r.status_code}")
            got, why = parse(r.json(), report), None
            break
        except Exception as e:  # noqa: BLE001 — 주소(키 포함)를 남기지 않는다
            why = str(e) if isinstance(e, Unavailable) else type(e).__name__
            public_usage.record(API, "failure")
    if why is not None:
        raise Unavailable(why)
    _CACHE[report] = (time.time(), got)
    return got


def for_cards(cards: list[dict], *, limit: int = 6, http=None) -> list[tuple[dict, dict]]:
    """[(카드, 인증 기록)] — 같은 제품으로 확인되고 기록도 있는 것만."""
    from app.services.commerce import nutrition

    want = [(c, r) for c in cards[:limit] if (r := (nutrition.find(c.get("title")) or {}).get("report"))]
    if not want or not service_key():
        return []

    def ask(pair):
        try:
            return by_report(pair[1], http=http)
        except Unavailable:
            return None

    with ThreadPoolExecutor(4) as ex:
        return [(c, got) for (c, _), got in zip(want, ex.map(ask, want), strict=True) if got]
