"""2026-12-25 사용자: '참송이버섯' 카드에 비빔밥 상차림 사진 — 아침 검사가 화면과 같은 표로 사진을 찾는다 (card_photo.py)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.trends import card_photo

FOOD = Path(__file__).resolve().parents[1] / "frontend" / "src" / "assets" / "food"
CASES = [
    ("참송이버섯", "참송이버섯 구워 먹는 법이랑 어울리는 재료 알려줘", "chamsongi"),
    ("친환경참송이버섯", "", "chamsongi"),
    ("새송이버섯", "", "king-oyster"),
    ("감자", "", "potato"),
    ("시금치", "", "spinach"),
    ("복숭아사과", "", "apple"),
    ("절임배추20kg", "", "napa-cabbage"),
    ("냉동블루베리", "", "blueberry"),
    ("대맛조개", "대맛조개미역국 레시피 알려줘", "seaweed-soup"),
    ("한효주김", "", "gim"),
    ("LA갈비", "", "galbi"),
    ("순대국", "순대국, 추운 날 집에서 데워 먹을 거 찾아줘", "sundaeguk"),
    ("순댓국밥", "", "sundaeguk"),
    ("돼지국밥", "", "gukbap"),
    ("마른오징어", "", "dried-squid"),  # 2026-12-28 사용자: 알뜰 장보기 카드에 사진이 없었다
    ("오징어", "", "squid"),
    ("건사과", "", None),
    ("족발", "", "jokbal"),
    ("불족발", "", None),
    ("매생이", "요즘 뜨는 매생이, 처음 사 보는데 어떤 걸 추천해?", None),   # 2026-12-28: 생선 사진이 붙었다 — 맞는 사진이 없으면 없음
    ("배", "", "korean-pear"),
    ("양배추", "", None),
    ("단팥죽", "", "patjuk"),
    ("간장게장", "", "soy-crab"),
    ("느타리버섯", "", None),
    ("오징어튀김", "", None),
    ("포춘쿠키", "요즘 뜨는 포춘쿠키, 맛있게 먹는 법 알려줘", "fortune-cookie"),
    ("초코칩쿠키", "", "cookie"),
    ("크리스마스쿠키", "", "christmas-cookies"),
    ("버터링쿠키", "", None),
    ("함박스테이크", "", None),
    ("안심스테이크", "", "steak"),
    ("밀푀유나베", "", "millefeuille-nabe"),
    ("소고기샤브샤브", "", "hotpot"),
    ("떡국떡", "", "tteokguk"),
    ("굴떡국", "", "tteokguk"),
    ("떡만둣국", "", "tteok-mandu-guk"),
    ("사골곰탕", "사골곰탕, 추운 날 데워 먹기 좋은 거 찾아줘", "gomtang"),   # 2026-12-31 사용자: 카드에 이름 글씨만 나왔다
    ("설렁탕", "", "gomtang"),
    ("나주곰탕", "", None),   # 맑은 국물
    ("갈비탕", "", "galbitang"),
    ("감자탕", "", "gamjatang"),
    ("짬뽕", "", "jjamppong"),
    ("백짬뽕", "", None),
    ("군밤", "", "roasted-chestnut"),
    ("호떡", "", "hotteok"),
]


@pytest.mark.parametrize(("keyword", "question", "photo"), CASES)
def test_photo_of(keyword, question, photo):
    assert card_photo.photo_of(keyword, question) == photo
    assert photo is None or (FOOD / f"{photo}.jpg").is_file()


def test_same_answer_as_the_screen(tmp_path):
    """화면 코드(foodPhotos.ts)를 그대로 돌려 파이썬 쪽과 견준다."""
    node = shutil.which("node")
    if (
        not node
        or int(
            subprocess.run([node, "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True).stdout
            or 0
        )
        < 22
    ):
        pytest.skip("node 22 이상이 없어요")
    files = {f"../assets/food/{p.name}": p.stem for p in FOOD.glob("*.jpg")}
    code = card_photo.TABLE.read_text(encoding="utf-8")
    head = 'import.meta.glob<string>("../assets/food/*.jpg", { eager: true, import: "default" })'
    assert head in code
    (tmp_path / "food.ts").write_text(
        code.replace(head, f"({json.dumps(files)} as Record<string, string>)"), encoding="utf-8"
    )
    names, dishes, _, _ = card_photo._tables()
    asks = [[k, q] for k, q, _ in CASES] + [[n, ""] for n in [*names, *(d for d, _ in dishes)]]
    (tmp_path / "run.mjs").write_text(
        f"import {{ foodPhoto }} from './food.ts'; console.log(JSON.stringify({json.dumps(asks)}.map(([k, q]) => foodPhoto(k, q))))",
        encoding="utf-8",
    )
    out = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", str(tmp_path / "run.mjs")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [card_photo.photo_of(k, q) for k, q in asks]
