"""'왜 떴어?'에 날짜·출처가 확인된 계기만 한 줄로 (2026-12-19 사용자 결정).

사용자: "출처 링크가 있는 계기(방송·기사)부터 연결"한다. 관리자 화면 '확인된 원인 출처'(data/keyword_events.csv)에
사람이 확인해 적은 줄 중 — 고객용 문장 검사를 통과했고(keyword_events.for_keyword) 링크가 있으며 종류가 보도·방송인 것만.

원칙
- 손님이 물은 **그 식품 하나**에만, 최대 두 줄. 검색량 흐름·원인 목록·AI 추정(블로그 제목 기준)은 B2B 화면에만 둔다.
- '때문에'라고 하지 않는다 — **같은 시기에 확인된 일**로 말하고, 원인으로 확인된 것은 아니라고 붙인다.
- 오래된 출처(기본 120일 넘음)는 지금 관심과 이어 말하지 않는다. 자료가 없으면 지금처럼 '확인하지 못했어요'.
"""

from __future__ import annotations

import datetime as dt
import re

# 처음에는 보도·방송만 (유튜브·SNS·광고는 나중에 넓힌다 — 2026-12-19)
KINDS = {"press": "보도", "broadcast": "방송"}
MAX_DAYS = 120
KST = dt.timezone(dt.timedelta(hours=9))


def sources(keyword: str, today: dt.date | None = None, path=None) -> list[dict]:
    from app.services.trend_posts import keyword_events

    today = today or dt.datetime.now(KST).date()
    out = []
    for r in keyword_events.for_keyword(keyword, path):
        if r.get("kind") not in KINDS or not r.get("url"):
            continue
        try:
            d = dt.date.fromisoformat(r.get("date") or "")
        except ValueError:
            continue  # 날짜를 모르면 '같은 시기'라고 말할 수 없다
        if not 0 <= (today - d).days <= MAX_DAYS:
            continue
        out.append(dict(r, day=d))
    return sorted(out, key=lambda r: r["day"], reverse=True)[:2]


def md(keyword: str, rows: list[dict]) -> str:
    if not rows:
        return ""

    def one(r: dict) -> str:
        label = r["label"]  # 고객용 문장이 따로 없던 줄은 '레이디경향 보도: …'처럼 종류가 이미 들어 있다
        kind = "" if re.match(rf"^\S*\s*{KINDS[r['kind']]}\s*:", label) else f" {KINDS[r['kind']]}:"
        return f"- {r['day'].month}월 {r['day'].day}일{kind} {label} ([출처]({r['url']}))"

    lines = [one(r) for r in rows]
    return (
        "같은 시기에 날짜와 출처가 확인된 일이 있어요.\n"
        + "\n".join(lines)
        + "\n\n함께 일어난 일이라 알려 드리는 거예요. **이것 때문에 검색이 늘었다고 확인된 것은 아니에요.**"
    )
