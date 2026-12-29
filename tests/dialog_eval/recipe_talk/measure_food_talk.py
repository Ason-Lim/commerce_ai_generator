"""식품을 묻는 대화(샌드위치 야채 → 사진 → 하는 법 → 블로그·유튜브 → 네)를 실제 AI 와 실제 검색으로 (2026-12-29). 상품만 시험용.

실행 (.env 가 다른 곳이면 TALK_ENV=경로): TALK_OUT=/tmp/food_talk uv run pytest tests/dialog_eval/recipe_talk/measure_food_talk.py -q -s
TALK_OUT.md 는 읽을 글, TALK_OUT.json 은 화면 그림을 만들 답 전체. TALKS='말1>말2|말1>말2' 로 대화를 바꿀 수 있다.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

from tests.services.chat.carbonara_world import Shop

TALKS = [
    "샌드위치에 들어가는 파란 야채는 무언가요?>로메인 이미지를 보여주세요>양상추 이미지를 보여주세요>샌드위치에 양상추와 로메인 상추를 넣는 방법을 보여주세요.>블로그나 유튜브 영상을 찾아 주세요>네",
    "샌드위치에 들어가는 파란 야채는 무언가요?>네>네 알려주세요>영상도 있어요?>양상추 추천해줘",
    "상추 추천해줘>상추랑 깻잎 차이가 뭐야?>깻잎 사진 보여줘>깻잎 보관하는 법 알려줘>깻잎 찾아줘",
    "김밥 안 터지게 마는 법 알려줘>유튜브 영상 보여줘>네",
    "카레에 들어가는 향신료는 뭐예요?>강황 사진 보여줘>고등어 사진 보여줘>고등어 비린내 없애는 방법 알려줘",
    "떡국 떡이랑 떡볶이 떡은 뭐가 달라요?>네>만원 이하로 떡국 떡 찾아줘",
    "오늘 저녁 뭐 먹지?>된장찌개 끓이는 법 알려줘>블로그 글 찾아줘",
]


def test_measure(tmp_path, monkeypatch):
    from dotenv import dotenv_values

    from app.api import chat_routes
    from tests.services.chat.conftest import DDL, SqliteDb

    for k, v in dotenv_values(os.environ.get("TALK_ENV") or ".env").items():
        if v and not re.search(r"DATABASE|POSTGRES|^PG|^DB_|SLACK|COUPANG", k):  # 운영 DB 와 쿠팡에는 닿지 않는다
            monkeypatch.setenv(k, v)
    monkeypatch.setenv("CUSTOMER_LLM_PROVIDER", "openai")  # 시험 설정은 deepseek 이지만 운영은 OpenAI 다
    monkeypatch.setenv("CHAT_FIRST_READ", "on")
    monkeypatch.setenv("RECIPE_AI_IMAGE", "off")
    made = []
    for i, talk in enumerate((os.environ.get("TALKS") or "|".join(TALKS)).split("|")):
        db, shop = SqliteDb(tmp_path / f"{i}.db"), Shop()
        raw = sqlite3.connect(db.path)
        raw.executescript(DDL)
        raw.close()
        monkeypatch.setattr(chat_routes, "engine_db", lambda db=db: db)
        service = chat_routes.build_default_service()
        service.shopping = shop
        made.append((talk.split(">"), shop, service))

    def run(one):
        says, shop, s = one
        sid, rows = None, []
        for say in says:
            shop.calls.clear()
            t0 = time.monotonic()
            r = s.handle(sid, message=say)
            sid = r["session_id"]
            rows.append({"say": say, "sec": round(time.monotonic() - t0, 1), "shop": shop.calls[:5], **r})
        return rows

    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(run, made))
    lines = []
    for rows in got:
        lines.append(f"\n# {rows[0]['say']}")
        for r in rows:
            lines.append(f"\n## {r['say']}\n[{r['stage']}] {r['sec']}초 · 검색 {r['shop']}")
            for b in r["blocks"][:8]:
                d = b["data"]
                lines.append(
                    f"({b['type']}) {d['md']}"
                    if d.get("md")
                    else f"({b['type']}) {json.dumps(d, ensure_ascii=False, default=str)[:700]}"
                )
    if path := os.environ.get("TALK_OUT"):
        with open(f"{path}.md", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        with open(f"{path}.json", "w", encoding="utf-8") as f:
            json.dump(got, f, ensure_ascii=False, default=str)
    print("\n".join(lines))
