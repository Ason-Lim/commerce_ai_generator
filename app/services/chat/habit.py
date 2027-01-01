"""생활 패턴 기억 — 동의한 손님의 끼니·준비 방식·몸 상태·주량 (2027-01-01 사용자 결정: '몸 상태·주량도 기억').

- **꺼 둔 채로 둔다.** HABIT_MEMORY=on 일 때만 동작한다 (화면 그림 확인과 변호사 확인 뒤에 켠다).
- 동의는 둘로 나눠 받는다: meal(끼니·준비 방식) / body(몸 상태·주량, 민감정보라 따로). 동의하지 않은 것은 적지 않는다.
- 적는 것은 날짜와 정해진 낱말뿐이다. 손님이 쓴 문장, 시각, 상품은 적지 않는다.
- 여는 값(key)은 보관함 번호와 다르다. 보관함 번호는 상품 이동 주소에 들어가서 건강 정보를 여는 데 쓰면 안 된다.
  key 는 주소에 싣지 않고 본문으로만 받으며, 서버에는 해시만 둔다.
- 저장: recipe_chat_session 의 'habit:<해시>' 한 줄 (새 표 없음). 날짜마다 90일 뒤 지우고, 90일 동안 새로 적은 것이 없으면 줄째 지운다.
- 쓰는 곳: 손님이 자기 것을 물을 때의 글 답. 상품을 고르거나 순서를 정하는 데는 쓰지 않는다 (질병과 상품을 잇지 않는다).
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from datetime import date, datetime, timedelta, timezone

from app.services.chat import body_talk, meal_scene
from app.services.chat.state_store import ChatStateStore, new_state

VERSION = "2027-01-01"  # 동의 문구를 고치면 올린다 — 예전 문구로 받은 동의로는 더 적지 않고 다시 묻는다
KINDS = ("meal", "body")
PREFIX = "habit:"
KEY_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
KEEP_DAYS = 90
MIN_DAYS = 3
HALF_LIFE, PRIOR, LIFT = 30.0, 5.0, 1.5  # 시작값
KST = timezone(timedelta(hours=9))

MEALS = {
    "아침": r"(?<![가-힣])아침(?!\s*(?:햇살|고요|이슬))|조식",
    "브런치": r"브[런론]치|아점",
    "점심": r"점심|(?<!브)런치",
    "저녁": r"(?<![가-힣])저녁|석식",
    "야식": r"야식|밤참|(?:밤|새벽)에\s*(?:\S+\s*){0,2}(?:먹|배고|출출|당기)",
    "간식": r"간식",
}
WAYS = {
    "간단히": r"간단|간편|금방|귀찮|데우기만|전자레인지|(?:5|10|15)\s*분",
    "직접 요리": r"레시피|만드는\s*법|끓이는\s*법|해\s*먹|만들어\s*먹",
    "사 먹기": r"배달|밀키트|완제품|시켜\s*먹|사\s*먹",
}
# 전체 손님의 비율 대신 쓰는 시작값 — 실제 집계가 생기면 바꾼다
BASE = {
    "끼니": {"아침": 0.15, "브런치": 0.08, "점심": 0.2, "저녁": 0.27, "야식": 0.12, "간식": 0.18},
    "준비": {"간단히": 0.35, "직접 요리": 0.4, "사 먹기": 0.25},
}
SKIPS = (
    "아침 거름",
    "점심 거름",
    "저녁 거름",
)  # 본인이 "아침은 잘 안 먹어"라고 직접 말한 것만. 검색이 없다고 거른다고 보지 않는다
AXES = {"끼니": tuple(MEALS), "습관": SKIPS, "준비": tuple(WAYS), "몸": tuple(body_talk.STATES)}
LASTING = ("혈당", "변비")
KIND_OF = {"끼니": "meal", "습관": "meal", "준비": "meal", "몸": "body", "주량": "body"}
# '내일 아침까지 도착' — 받을 때를 말한 것은 끼니가 아니다
_ARRIVE = re.compile(
    r"(?:아침|점심|저녁)\S{0,2}\s*(?:\S+\s*){0,2}(?:배송|도착|예약|받을|받아|올\s*수|오는\s*(?:거|것)|와야)"
)
_OTHER = re.compile(
    r"엄마|어머니|아빠|아버지|부모님|할머니|할아버지|남편|아내|와이프|아이(?!스|디어|템)|애들|(?:두|세|네|어르신|어른)\s*분|어른|어르신|환자|아기|애기|(?<![가-힣])(?:딸|아들)|친구|동생|언니|누나|오빠"
    r"|장모|장인|손님|상사|선생님|선물|동료|강아지|고양이"
)
_WHAT_IF = re.compile(
    r"(?:생기|나|있|걸리|심하|쓰리|마시)(?:으)?면|일\s*때|할\s*때|쓰릴\s*때"
)  # '숙취가 생기면?' — 지금 그렇다는 말이 아니다
_NOT_SO = re.compile(r"말고|빼고|안\s*먹|끊")
_AMOUNT = re.compile(r"(소주|맥주|와인|막걸리|위스키)\S{0,2}\s*(\d{1,2}|한|두|세|네|다섯|반)\s*(병|잔|캔)(\s*반)?")
_RECALL = re.compile(
    r"(?:나|저|내|제)\S{0,2}\s*(?:에\s*대해|생활\s*패턴|습관|몸\s*상태|식습관)?.{0,12}(?:기억하|기억해|기억하고|알고\s*있)\S*"
    r"|(?:내|제)\s*(?:생활\s*패턴|식습관|먹는\s*습관)\S{0,2}\s*(?:보여|알려|뭐|어때|분석)"
    r"|(?:내|제)\s*주량\S{0,2}\s*(?:뭐|얼마|알|기억|이었|였)"
)
_MINE = re.compile(
    r"(?:나|내|저|제)(?:한테|에게|게|\s*(?:몸\s*상태|생활\s*패턴|식습관|습관))\S{0,2}\s*(?:맞는|맞게|맞춰|맞춘)\s*(?:음식|메뉴|거|것|걸|먹을)?\S{0,2}\s*(?:좀\s*)?(?:추천|알려|골라|찾아|뭐)\S*(?:\s*(?:줘|주세요|있어))?\s*[?.!~]*$"
)


def enabled() -> bool:
    return os.getenv("HABIT_MEMORY", "").strip().lower() in {"1", "on", "true"}


def today() -> date:
    return datetime.now(KST).date()


def signals(text: str | None) -> dict:
    """한 문장에서 적어 둘 것만: {'끼니': [..], '준비': [..], '몸': [..], '주량': str|None}. 다른 사람 이야기면 비운다."""
    t = " ".join((text or "").split())
    out = {"끼니": [], "습관": [], "준비": [], "몸": [], "주량": None}
    if not t or _OTHER.search(t):
        return out
    if not _NOT_SO.search(t):
        meal = _ARRIVE.sub(" ", t)
        hits = [k for k, p in MEALS.items() if re.search(p, meal)]
        narrow = [k for k in hits if k in ("브런치", "야식", "간식")]  # '밤에 먹을 간식'처럼 둘이면 더 좁은 말
        out["끼니"] = (narrow or hits)[:1]
        out["준비"] = [k for k, p in WAYS.items() if re.search(p, t)][:1]
    if (ms := meal_scene.read(t)) and ms["kind"] == "skip":
        out["습관"] = [f"{ms['meal']} 거름"]
    got = None if _WHAT_IF.search(t) else body_talk.read(t)
    if got and got["kind"] in ("food", "low"):
        out["몸"] = got["states"]
    if "주량" in t and (m := _AMOUNT.search(t)):
        out["주량"] = f"{m[1]} {m[2]}{'' if m[2].isdigit() else ' '}{m[3]}{' 반' if m[4] else ''}"
    return out


# ── 적어 둔 것 ──────────────────────────────────────────────────────────────
def prune(h: dict, now: date | None = None) -> dict:
    """90일 지난 날짜를 뺀 사본."""
    cut = ((now or today()) - timedelta(days=KEEP_DAYS)).isoformat()
    out = dict(h, days=[d for d in h.get("days") or [] if d[0] > cut])
    if (out.get("drink") or {}).get("day", "9") <= cut:
        out["drink"] = None
    return out


def learn(h: dict, got: dict, now: date | None = None) -> dict | None:
    """동의한 것만 더한 사본. 더할 것이 없으면 None. 같은 날 같은 것은 한 번만 적는다."""
    agreed = agreed_kinds(h)
    day = (now or today()).isoformat()
    days = [list(d) for d in h.get("days") or []]
    new = [
        [day, axis, v]
        for axis in AXES
        if KIND_OF[axis] in agreed
        for v in got.get(axis) or []
        if [day, axis, v] not in days
    ]
    drink = got.get("주량") if "body" in agreed else None
    if not new and not drink:
        return None
    out = dict(h, days=days + new)
    if drink:
        out["drink"] = {"said": drink, "day": day}
    return prune(out, now)


def agreed_kinds(h: dict | None) -> list[str]:
    c = (h or {}).get("consent") or {}
    return [k for k in KINDS if k in (c.get("kinds") or [])] if c.get("version") == VERSION else []


def often(h: dict, axis: str, now: date | None = None) -> list[str]:
    """전체보다 뚜렷이 자주 말한 것 (끼니·준비). 서로 다른 날이 3일, 서로 다른 주가 2주는 돼야 한다."""
    now = now or today()
    base, w, n, weeks = BASE[axis], {}, {}, {}
    for v in AXES[axis]:
        ages = [(now - date.fromisoformat(d)).days for d, a, x in h.get("days") or [] if a == axis and x == v]
        n[v], weeks[v] = len(ages), len({a // 7 for a in ages})
        w[v] = sum(0.5 ** (max(a, 0) / HALF_LIFE) for a in ages)
    total = sum(w.values()) + PRIOR
    p = {v: (w[v] + PRIOR * base[v]) / total for v in base}
    good = [
        v for v in base
        if n[v] >= MIN_DAYS and weeks[v] >= 2 and p[v] >= LIFT * base[v] and p[v] - 1.5 * math.sqrt(p[v] * (1 - p[v]) / (total + 1)) > base[v]
    ]  # fmt: skip
    return sorted(good, key=lambda v: -p[v])


def rows(h: dict) -> list[dict]:
    """화면에 보일 것: 무엇을 며칠 말했는지와 마지막 날짜. 적어 둔 것은 모두 보인다."""
    seen: dict[tuple[str, str], list[str]] = {}
    for d, axis, v in h.get("days") or []:
        seen.setdefault((axis, v), []).append(d)
    out = [{"axis": a, "value": v, "days": len(ds), "last": max(ds)} for (a, v), ds in seen.items()]
    out.sort(key=lambda r: (list(AXES).index(r["axis"]), -r["days"], r["value"]))
    if h.get("drink"):
        out.append({"axis": "주량", "value": h["drink"]["said"], "days": 1, "last": h["drink"]["day"]})
    return out


def recent_state(h: dict) -> list[str]:
    """지금 답에 쓸 몸 상태 — 가장 최근 날에 말한 것. 숙취·속쓰림처럼 지나가는 것은 말한 날에만 쓴다 (일요일 숙취로 월요일에 해장을 권하지 않는다)."""
    now = today().isoformat()
    got = [(d, v) for d, a, v in h.get("days") or [] if a == "몸" and (v in LASTING or d == now)]
    last = max((d for d, _ in got), default=None)
    return [v for d, v in got if d == last]


def asks(text: str | None) -> str | None:
    """'recall'(무엇을 기억하나) · 'mine'(나한테 맞는 음식) · None."""
    t = " ".join((text or "").split())
    if not 3 <= len(t) <= 40 or _OTHER.search(t):
        return None
    return "recall" if _RECALL.search(t) else "mine" if _MINE.search(t) else None


_DAY = lambda d: f"{int(d[5:7])}월 {int(d[8:])}일"  # noqa: E731
WHERE = "**내 보관함**에서 하나씩 지우거나 그만 기억하게 할 수 있어요."

INVITE = "이 이야기는 기록에 남기지 않았어요. 다음에도 기억하길 원하시면 내 보관함에서 켤 수 있어요."

NOT_SAFE = "주량은 말씀하신 그대로 적은 것이고, 마셔도 안전한 양이라는 뜻은 아니에요."


def recall_md(h: dict) -> str:
    got = rows(h)
    if not got:
        return f"아직 기억한 것이 없어요. 대화에서 말씀하신 것 중에 동의하신 것만 적어 둘게요.\n\n{WHERE}"
    lines = [
        f"- {'주량: ' if r['axis'] == '주량' else ''}**{r['value']}**"
        + (f" ({_DAY(r['last'])}에 말씀하심)" if r["days"] == 1 else f" ({r['days']}일, 마지막은 {_DAY(r['last'])})")
        for r in got
    ]
    return (
        "말씀하신 것 중에 이만큼 기억하고 있어요.\n\n"
        + "\n".join(lines)
        + (f"\n\n{NOT_SAFE}" if h.get("drink") else "")
        + f"\n\n{WHERE}"
    )


def mine(h: dict) -> tuple[str, list[str]] | None:
    """'나한테 맞는 음식' — 몸 상태가 있으면 그 답, 없으면 자주 찾는 끼니. 쓸 것이 없으면 None."""
    if ks := recent_state(h):
        last = max(d for d, a, v in h["days"] if a == "몸" and v in ks)
        md, chips = body_talk.answer({"kind": "food", "states": ks})
        return (
            f"{_DAY(last)}에 말씀하신 **{'·'.join(ks)}**에 맞춰 알려 드릴게요. 지금은 다르면 말씀해 주세요.\n\n{md}",
            chips,
        )
    meals, ways = often(h, "끼니"), often(h, "준비")
    if not meals and not ways:
        return None
    word = " ".join(filter(None, [{"간단히": "간단한", "사 먹기": "배달", "직접 요리": ""}.get(ways[0]) if ways else "", meals[0] if meals else "메뉴"]))  # fmt: skip
    said = "과 ".join(f"**{x}**" for x in [*meals[:1], *ways[:1]])
    return f"요즘 {said} 쪽을 자주 찾으셨어요. 그쪽으로 볼까요?", [f"{word} 추천해줘"]


# ── 저장 ────────────────────────────────────────────────────────────────────
class HabitStore:
    def __init__(self, conn, statement_factory=None):
        self.conn, self.store = conn, ChatStateStore(conn, statement_factory)

    @staticmethod
    def sid(key: str) -> str:
        return PREFIX + hashlib.sha256(key.encode()).hexdigest()

    def load(self, key: str) -> tuple[dict, int]:
        state, rev = self.store.load(self.sid(key))
        return prune(state.get("habit") or {}), rev

    def save(self, key: str, h: dict, revision: int) -> None:
        self.store.save(self.sid(key), dict(new_state(), habit=h), revision)

    def delete(self, key: str) -> None:
        """줄째 지운다 — 동의한 기록도 남기지 않는다."""
        self.conn.execute(
            self.store.sql("DELETE FROM recipe_chat_session WHERE session_id=:session_id"),
            dict(session_id=self.sid(key)),
        )


def view(h: dict | None) -> dict:
    return {"enabled": enabled(), "version": VERSION, "kinds": agreed_kinds(h), "rows": rows(h or {})}


def change(
    db, key: str | None, action: str, kinds=(), axis: str = "", value: str = "", version: str = "", adult: bool = False
) -> dict:
    """화면의 동의·하나 지우기·모두 지우기·그만 기억하기. 꺼져 있어도 지우기(stop)는 된다."""
    if not KEY_RE.fullmatch(key or "") or db is None:
        return {"ok": False, "error": "invalid", **view(None)}
    if action != "stop" and not enabled():
        return {"ok": False, "error": "off", **view(None)}
    with db.write() as conn:
        store = HabitStore(conn, db.sql)
        h, rev = store.load(key)
        if action == "view":
            return {"ok": True, **view(h)}
        if action == "stop":
            store.delete(key)
            return {"ok": True, **view(None)}
        if action == "agree":
            want = [k for k in KINDS if k in kinds]
            if not want or version != VERSION or not adult:  # 보여 준 문구에 직접 표시한 것만 동의로 본다
                return {"ok": False, "error": "consent", **view(h)}
            keep = [d for d in h.get("days") or [] if KIND_OF[d[1]] in want]
            at = datetime.now(KST).isoformat(timespec="seconds")
            h = dict(h, days=keep, drink=h.get("drink") if "body" in want else None)
            h["consent"] = {"version": VERSION, "at": at, "kinds": want, "adult": True}
        elif not rev:
            return {"ok": False, "error": "consent", **view(None)}
        elif action == "clear":
            h = dict(h, days=[], drink=None)
        elif action == "drop" and axis == "주량":
            h = dict(h, drink=None)
        elif action == "drop":
            h = dict(h, days=[d for d in h.get("days") or [] if d[1:] != [axis, value]])
        else:
            return {"ok": False, "error": "invalid", **view(h)}
        store.save(key, h, rev)
        return {"ok": True, **view(h)}


def load(db, key: str | None) -> dict | None:
    """동의가 살아 있는 손님의 기록. 꺼져 있거나 동의가 없으면 None."""
    if not enabled() or db is None or not KEY_RE.fullmatch(key or ""):
        return None
    with db.read() as conn:
        h, _ = HabitStore(conn, db.sql).load(key)
    return h if agreed_kinds(h) else None


def remember(db, key: str | None, text: str | None) -> None:
    got = signals(text) if enabled() and db is not None and KEY_RE.fullmatch(key or "") else None
    if not got or not any(got.values()):
        return
    with db.write() as conn:
        store = HabitStore(conn, db.sql)
        h, rev = store.load(key)
        if rev and (new := learn(h, got)):
            store.save(key, new, rev)
