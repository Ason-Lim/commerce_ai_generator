"""식품 전문가 리포트 저장본 (2026-12-26 사용자: '버섯 전문가 리포트를 DB 에 저장하고 대화에 사용할 수 있게').

원본은 data/food_reports/<주제>/ 에 있다: facts.yaml(대화가 쓰는 낱개 사실)과 *.md(사람이 읽는 리포트 본문).
scripts/import_food_report.py 가 DB 표 food_report 에 넣고, 대화는 DB 에서 읽는다.
DB 를 못 읽거나 아직 넣지 않았으면 같은 내용의 파일로 답한다. 그래서 표를 만들기 전에 배포해도 답이 끊기지 않는다.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import yaml

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2] / "data" / "food_reports"
MAPS = ("items", "ways", "topics", "photos", "sources")  # 이름 → 내용
LISTS = ("pairs", "dishes", "wants")  # 순서가 있는 목록
TTL = 60.0


def load_file(topic: str) -> dict:
    return yaml.safe_load((ROOT / topic / "facts.yaml").read_text(encoding="utf-8"))


def digest(payload) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _list_name(kind: str, row: dict) -> str:
    return " · ".join(row["of"]) if kind == "pairs" else row["name"]


def rows_of(topic: str) -> list[dict]:
    """파일 → 표에 넣을 행. 리포트 본문(*.md)도 한 편이 한 행이다."""
    doc, out = load_file(topic), []

    def add(kind: str, name: str, payload, n: int) -> None:
        out.append(
            {
                "topic": topic,
                "kind": kind,
                "name": name,
                "ord": n,
                "payload": payload,
                "content_hash": digest([n, payload]),
            }
        )

    for kind in MAPS:
        for n, (name, payload) in enumerate((doc.get(kind) or {}).items()):
            add(kind, name, payload, n)
    for kind in LISTS:
        for n, row in enumerate(doc.get(kind) or []):
            add(kind, _list_name(kind, row), row, n)
    for n, path in enumerate(sorted((ROOT / topic).glob("*.md"))):
        text = path.read_text(encoding="utf-8")
        title = next((x[2:].strip() for x in text.splitlines() if x.startswith("# ")), path.stem)
        add("report", path.stem, {"title": title, "md": text}, n)
    return out


def assemble(rows: list[dict]) -> dict:
    """표의 행 → facts.yaml 과 같은 모양."""
    doc: dict = {k: {} for k in MAPS} | {k: [] for k in LISTS}
    for r in sorted(rows, key=lambda r: r["ord"]):
        if r["kind"] in MAPS:
            doc[r["kind"]][r["name"]] = r["payload"]
        elif r["kind"] in LISTS:
            doc[r["kind"]].append(r["payload"])
    return doc


def load_db(engine, topic: str) -> dict | None:
    from sqlalchemy import text

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT kind, name, ord, payload::text AS payload FROM food_report WHERE topic = :t AND active AND kind <> 'report'"
            ),
            {"t": topic},
        ).mappings()
        got = [dict(r, payload=json.loads(r["payload"])) for r in rows]
    return assemble(got) if any(r["kind"] == "items" for r in got) else None


class Store:
    """주제별 저장본. DB 를 TTL 마다 다시 읽고, 한 번 읽은 뒤 DB 가 끊기면 마지막으로 읽은 것을 쓴다."""

    def __init__(self, engine_getter: Callable | None = None, ttl: float = TTL):
        self._engine_getter, self.ttl = engine_getter, ttl
        self._kept: dict[str, tuple[float, dict, str]] = {}
        self._lock = threading.Lock()

    def _engine(self):
        if self._engine_getter is not None:
            return self._engine_getter()
        from app.db import engine_provider

        return engine_provider.get_engine() if engine_provider.is_bound() else None

    def get(self, topic: str) -> dict:
        now, old = time.monotonic(), self._kept.get(topic)
        if old and now - old[0] < self.ttl:
            return old[1]
        with self._lock:
            old = self._kept.get(topic)
            if old and now - old[0] < self.ttl:
                return old[1]
            doc = None
            try:
                engine = self._engine()
                doc = load_db(engine, topic) if engine is not None else None
            except Exception as e:  # noqa: BLE001 — 저장본을 못 읽어도 파일로 답한다
                log.warning("food report %s: DB unavailable (%s)", topic, type(e).__name__)
            if doc is not None:
                kept = (now, doc, "db")
            else:
                kept = (now, old[1], old[2]) if old else (now, load_file(topic), "file")
            self._kept[topic] = kept
            return kept[1]

    def source(self, topic: str) -> str:
        """'db' 또는 'file' — 지금 어느 쪽으로 답하나."""
        self.get(topic)
        return self._kept[topic][2]


store = Store()


def get(topic: str) -> dict:
    return store.get(topic)
