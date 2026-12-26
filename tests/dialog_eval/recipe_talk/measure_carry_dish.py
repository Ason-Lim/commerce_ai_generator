"""상품을 보다가 이름 없이 레시피를 묻는 대화를 실제 AI 로 처음부터 끝까지 (2026-12-26). 상품만 시험용이고 말뜻 읽기·레시피 작성은 실제 AI.

실행 (.env 가 다른 곳이면 CARRY_ENV=경로): CARRY_OUT=/tmp/carry.md uv run pytest tests/dialog_eval/recipe_talk/measure_carry_dish.py -q -s
CARRY_TALKS='말1>말2|말1>말2' 로 대화를 바꿀 수 있다.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

from tests.services.chat.carbonara_world import Shop

ASK = "직접 만들고 싶은데 레시피와 재료를 소개해 주세요"
TALKS = [
    f"밀푀유나베, 추운 날 온 가족이 먹을 밀키트 추천해 줘>{ASK}>4인분으로 바꿔줘>깻잎은 없어요>재료 상품도 찾아줘",
    f"{ASK}>밀푀유나베",
    "부대찌개 밀키트 추천해줘>더 싼 거 없어?>그냥 내가 만들래요>이거랑 어울리는 반찬 추천해줘",
    "떡볶이 추천해 주세요>재료는 뭐가 들어가?>사는 것보다 만드는 게 나을까?>만드는 법 알려주세요",
    "삼겹살 추천해줘>레시피 알려줘",
    "잡채 추천해줘>냉동 보관해도 돼?>이거랑 어울리는 반찬 추천해줘>요리법도 궁금해요",
    "만두 추천해줘>만두 냉동 보관해도 돼?>레시피와 재료를 알려 주세요",
]


def test_measure(tmp_path, monkeypatch):
    from dotenv import dotenv_values

    from app.api import chat_routes
    from tests.services.chat.conftest import DDL, SqliteDb

    for k, v in dotenv_values(os.environ.get("CARRY_ENV") or ".env").items():
        if v and not re.search(r"DATABASE|POSTGRES|^PG|^DB_|SLACK|COUPANG", k):  # 운영 DB 와 쿠팡에는 닿지 않는다
            monkeypatch.setenv(k, v)
    monkeypatch.setenv("CHAT_FIRST_READ", "on")
    monkeypatch.setenv("RECIPE_AI_IMAGE", "off")

    def build(path, shop):
        db = SqliteDb(path)
        raw = sqlite3.connect(db.path)
        raw.executescript(DDL)
        raw.close()
        monkeypatch.setattr(chat_routes, "engine_db", lambda: db)
        service = chat_routes.build_default_service()
        service.shopping = shop
        return service

    talks = [t.split(">") for t in (os.environ.get("CARRY_TALKS") or "|".join(TALKS)).split("|")]

    made = []
    for i, says in enumerate(talks):
        shop = Shop()
        made.append((says, shop, build(tmp_path / f"{i}.db", shop)))

    def run(one):
        says, shop, s = one
        sid, lines = None, [f"\n# {says[0]}"]
        for say in says:
            shop.calls.clear()
            t0 = time.monotonic()
            r = s.handle(sid, message=say)
            sid = r["session_id"]
            body = " / ".join(
                str(b["data"].get("md") or b["data"].get("title") or b["data"].get("items") or "")[:260].replace(
                    "\n", " "
                )
                for b in r["blocks"][:6]
            )
            lines.append(f"- {say}\n  [{r['stage']}] {time.monotonic() - t0:.1f}초 · 검색 {shop.calls[:5]}\n  {body}")
        return "\n".join(lines)

    with ThreadPoolExecutor(3) as pool:
        text = "\n".join(pool.map(run, made))
    if path := os.environ.get("CARRY_OUT"):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
