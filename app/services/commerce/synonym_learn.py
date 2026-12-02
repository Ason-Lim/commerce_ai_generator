"""검색어를 스스로 바꾸기 2단계 — 추가 후보 칸의 노출·클릭을 보고 바꿔 쓸 말 표를 스스로 고친다 (2026-12-01).

1단계(search.partial_cards)가 쿠팡에 맞는 상품이 없을 때 검색어 조각으로 찾은 상품을 '추가 후보' 칸에 보였다.
이 모듈은 그 칸들(조각·넓힌 말·다른 이름)이 **실제로 눌렸는지** 모아, 하루 한 번 표(data/query_synonyms.csv)를 고친다.

* 기록: 칸이 보일 때 (검색어, 바꾼 말, 출처)별 노출 1 · 그 칸 상품을 누르면 클릭 1. 날짜별 집계만(세션·손님 문장 없음),
  검색어는 privacy.retention.agg_text — 개인정보 모양·긴 문장은 묶어 두고 표에 올리지 않는다.
* 올리기(사용자 결정 2026-12-01: 승인 없이 자동): 최근 WINDOW_DAYS 일 조각(partial)으로 보인 말 중
  노출 MIN_SHOWN 이상 · 클릭 MIN_CLICKS 이상 · 클릭률이 추가 후보 칸 전체 평균 이상 → 표에
  `검색어,바꾼 말,broaden,few,자동 …` 한 줄. 다음부터는 그 말로 쿠팡을 한 번 더 찾는다(추가 후보 칸에만 — 추천 후보 아님).
* 내리기: '자동'으로 올린 줄만. 올린 뒤 노출 MIN_SHOWN 이상인데 클릭 0 → 그 줄을 지운다. 사람이 쓴 줄은 건드리지 않는다.
* 한 번에 올리기 MAX_ADD_PER_RUN 개까지. 바꾼 것은 모두 auto_changes 에 남기고 관리자 '쿠팡 빈칸' 화면에 보인다.
* 끄기: SYNONYM_LEARN=off (기록·고치기 모두). 저장: coupang_gaps 와 같은 sqlite (COUPANG_GAPS_DB).
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from app.services.commerce import coupang_gaps as cg

log = logging.getLogger(__name__)

WINDOW_DAYS = 28
MIN_SHOWN = 30          # 관리자 화면 '관찰' 기준과 같음 — 이보다 적으면 판단하지 않는다
MIN_CLICKS = 3
MAX_ADD_PER_RUN = 5
AUTO_NOTE = "자동"       # 표 note 칸 머리 — 이 줄만 스스로 내린다
SOURCES = ("partial", "broaden", "alias")
_lock = threading.Lock()


def enabled() -> bool:
    return cg.enabled() and (os.environ.get("SYNONYM_LEARN") or "on").strip().lower() not in ("off", "0", "false")


class LearnStore:
    def __init__(self, path: Path | str | None = None, clock=None):
        self.path = Path(path) if path else cg.default_path()
        self.clock = clock or (lambda: datetime.now(cg.KST))

    def _db(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE IF NOT EXISTS alt_stats (day TEXT NOT NULL, query TEXT NOT NULL, alt TEXT NOT NULL,"
                    " src TEXT NOT NULL, shown INTEGER NOT NULL DEFAULT 0, clicks INTEGER NOT NULL DEFAULT 0,"
                    " PRIMARY KEY (day, query, alt, src))")
        con.execute("CREATE TABLE IF NOT EXISTS auto_changes (at TEXT NOT NULL, action TEXT NOT NULL, query TEXT NOT NULL,"
                    " alt TEXT NOT NULL, shown INTEGER NOT NULL, clicks INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '')")
        con.execute("CREATE TABLE IF NOT EXISTS learn_meta (k TEXT PRIMARY KEY, v TEXT)")
        return con

    def bump(self, query: str, alt: str, src: str, field: str) -> None:
        if field not in ("shown", "clicks"):
            raise ValueError(field)
        from app.services.privacy.retention import agg_text

        q, a = agg_text(query), " ".join((alt or "").split())[:60]
        if not q or not a:
            return
        src = src if src in SOURCES else "alias"
        day = self.clock().date().isoformat()
        with _lock, self._db() as con:
            con.execute(f"INSERT INTO alt_stats (day, query, alt, src, {field}) VALUES (?,?,?,?,1)"
                        f" ON CONFLICT (day, query, alt, src) DO UPDATE SET {field} = {field} + 1", (day, q, a, src))

    def stats(self, since: str) -> dict[tuple[str, str], dict]:
        """(검색어, 바꾼 말) → {'shown', 'clicks', 'srcs'} — since(YYYY-MM-DD) 이후."""
        with self._db() as con:
            rows = con.execute("SELECT query, alt, src, SUM(shown) shown, SUM(clicks) clicks FROM alt_stats"
                               " WHERE day >= ? GROUP BY query, alt, src", (since,)).fetchall()
        out: dict[tuple[str, str], dict] = {}
        for r in rows:
            g = out.setdefault((r["query"], r["alt"]), {"shown": 0, "clicks": 0, "srcs": set()})
            g["shown"] += r["shown"]
            g["clicks"] += r["clicks"]
            g["srcs"].add(r["src"])
        return out

    def changes(self, limit: int = 50) -> list[dict]:
        with self._db() as con:
            rows = con.execute("SELECT * FROM auto_changes ORDER BY at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def log_change(self, action: str, query: str, alt: str, shown: int, clicks: int, note: str = "") -> None:
        with _lock, self._db() as con:
            con.execute("INSERT INTO auto_changes (at, action, query, alt, shown, clicks, note) VALUES (?,?,?,?,?,?,?)",
                        (self.clock().isoformat(timespec="seconds"), action, query, alt, shown, clicks, note))

    def claim_day(self) -> bool:
        """오늘 처음 부른 쪽만 True — 하루 한 번 고치기."""
        today = self.clock().date().isoformat()
        with _lock, self._db() as con:
            row = con.execute("SELECT v FROM learn_meta WHERE k='last_run'").fetchone()
            if row and row["v"] == today:
                return False
            con.execute("INSERT INTO learn_meta (k, v) VALUES ('last_run', ?) ON CONFLICT (k) DO UPDATE SET v=excluded.v",
                        (today,))
        return True


# ── 기록 (대화·클릭 경로가 부른다 — 실패해도 대화에 영향 없음) ─────────────────
def _src(card: dict) -> str:
    return "partial" if card.get("more_partial") else "broaden" if card.get("more_broad") else "alias"


def shown(cards: list[dict], store: LearnStore | None = None) -> None:
    """추가 후보 칸 하나가 보였다 — (검색어, 바꾼 말, 출처)마다 노출 1. 그리고 하루 한 번 표 고치기."""
    if not enabled():
        return
    try:
        store = store or LearnStore()
        seen = {(c.get("more_q"), c.get("more_as"), _src(c)) for c in cards or [] if c.get("more_q") and c.get("more_as")}
        for q, a, s in seen:
            store.bump(q, a, s, "shown")
        maybe_learn(store)
    except Exception:  # noqa: BLE001
        log.warning("synonym learn: shown failed", exc_info=True)


def clicked(card: dict | None, store: LearnStore | None = None) -> None:
    if not enabled() or not card or not card.get("more_q") or not card.get("more_as"):
        return
    try:
        (store or LearnStore()).bump(card["more_q"], card["more_as"], _src(card), "clicks")
    except Exception:  # noqa: BLE001
        log.warning("synonym learn: click failed", exc_info=True)


# ── 표 고치기 ─────────────────────────────────────────────────────────
_AUTO_DAY = re.compile(r"^" + AUTO_NOTE + r" (\d{4}-\d{2}-\d{2})")


def _table_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def _write_lines(path: Path, lines: list[str]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    cg._rows_cache = None
    cg._cache = None


def plan(store: LearnStore, rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(올릴 것, 내릴 것) — 표는 건드리지 않고 계산만. rows = coupang_gaps.synonym_rows()."""
    today = store.clock().date()
    stats = store.stats((today - timedelta(days=WINDOW_DAYS)).isoformat())
    total_shown = sum(g["shown"] for g in stats.values())
    total_clicks = sum(g["clicks"] for g in stats.values())
    base = total_clicks / total_shown if total_shown else 0.0
    have = {(r["from"], r["to"]) for r in rows}
    add = []
    from app.services.privacy.retention import AGG_HIDDEN

    for (q, a), g in sorted(stats.items(), key=lambda kv: (-kv[1]["clicks"], kv[0])):
        if ("partial" not in g["srcs"] or (q, a) in have or q == AGG_HIDDEN or a == q
                or a in cg.PART_STOP or len(a) < 2 or "," in q + a):
            continue
        if g["shown"] >= MIN_SHOWN and g["clicks"] >= MIN_CLICKS and g["clicks"] / g["shown"] >= base:
            add.append({"query": q, "alt": a, "shown": g["shown"], "clicks": g["clicks"]})
    drop = []
    for r in rows:
        m = _AUTO_DAY.match(r.get("note") or "")
        if not m:
            continue                                       # 사람이 쓴 줄은 건드리지 않는다
        since = store.stats(m.group(1)).get((r["from"], r["to"]), {"shown": 0, "clicks": 0})
        if since["shown"] >= MIN_SHOWN and since["clicks"] == 0:
            drop.append({"query": r["from"], "alt": r["to"], "shown": since["shown"], "clicks": 0})
    return add[:MAX_ADD_PER_RUN], drop


def learn(store: LearnStore | None = None, path: Path | None = None) -> dict:
    """표를 고친다 — {'added': [...], 'dropped': [...]}. 표 파일이 없으면 아무것도 하지 않는다."""
    store = store or LearnStore()
    path = path or cg.SYNONYMS
    if not path.exists():
        return {"added": [], "dropped": []}
    cg._rows_cache = None
    add, drop = plan(store, cg.synonym_rows(path))
    if not add and not drop:
        return {"added": [], "dropped": []}
    today = store.clock().date().isoformat()
    lines = _table_lines(path)
    gone = {(d["query"], d["alt"]) for d in drop}
    kept = []
    for line in lines:
        cells = line.split(",")
        if (len(cells) >= 5 and (cells[0].strip(), cells[1].strip()) in gone
                and cells[2].strip() == "broaden" and _AUTO_DAY.match(cells[4].strip())):
            continue
        kept.append(line)
    for a in add:
        kept.append(f"{a['query']},{a['alt']},broaden,few,{AUTO_NOTE} {today} 노출 {a['shown']}·클릭 {a['clicks']}")
    _write_lines(path, kept)
    for a in add:
        store.log_change("add", a["query"], a["alt"], a["shown"], a["clicks"], "조각 추가 후보가 눌려 표에 올림")
    for d in drop:
        store.log_change("drop", d["query"], d["alt"], d["shown"], d["clicks"], f"올린 뒤 노출 {d['shown']}번 클릭 0")
    log.info("synonym learn: +%d -%d", len(add), len(drop))
    return {"added": add, "dropped": drop}


def maybe_learn(store: LearnStore | None = None) -> None:
    store = store or LearnStore()
    if store.claim_day():
        learn(store)
