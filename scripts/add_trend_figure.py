"""트렌드 글 본문에 위키미디어 공용 사진 붙이기 (2026-12-03 사용자: '인도식 파라타 이미지' — 자유 이용 사진 + 출처 표시).

    uv run python scripts/add_trend_figure.py 2026-12-02-파라타 "File:Lachha-paratha.jpg" \\
        --alt "겹겹이 층이 보이는 둥근 파라타" --caption "층을 내어 구운 인도식 파라타(라차 파라타)"
    uv run python scripts/add_trend_figure.py 2026-12-02-파라타 --clear      # 본문 사진 모두 빼기

* 위키미디어 공용 API 로 라이선스·저작자·원본 주소를 읽는다. CC0 · 퍼블릭 도메인 · CC BY · CC BY-SA 만 받는다
  (NC·ND·'공정 이용'은 거절). 원본을 고치지 않고 그대로 var/trend_images/<글 id>-<n>.jpg 로 내려받는다.
* 초안·반려 글에만 붙는다 — 게시된 글은 관리자 화면에서 '내리기' → '다시 초안으로' 뒤에.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

API = "https://commons.wikimedia.org/w/api.php"
UA = "commerce-ai-trendposts/1.0 (trend post figure fetch)"
OK_LICENSE = re.compile(r"^(?:CC0(?: 1\.0)?|Public domain|PD.*|CC BY(?:-SA)? \d\.\d(?: [a-z]{2,3})?)$", re.I)
MAX_BYTES = 8 * 1024 * 1024


def _strip(v: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", v or "")).strip()


def commons_info(title: str) -> dict:
    """위키미디어 공용 파일 정보 — {url, page, license, license_url, author, mime}. 못 쓰는 라이선스면 ValueError."""
    if not title.startswith("File:"):
        title = "File:" + title
    q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "imageinfo", "format": "json",
                                "iiprop": "url|extmetadata|mime|size"})
    req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    page = next(iter(data["query"]["pages"].values()))
    if "imageinfo" not in page:
        raise ValueError(f"위키미디어 공용에서 '{title}' 파일을 찾지 못했어요.")
    ii = page["imageinfo"][0]
    meta = ii.get("extmetadata") or {}
    lic = _strip((meta.get("LicenseShortName") or {}).get("value"))
    if not OK_LICENSE.match(lic):
        raise ValueError(f"이 사진은 '{lic or '라이선스 모름'}' 이라 쓸 수 없어요 (CC0·퍼블릭 도메인·CC BY·CC BY-SA 만).")
    if ii.get("mime") != "image/jpeg":
        raise ValueError("JPG 사진만 받아요.")
    author = _strip((meta.get("Artist") or {}).get("value"))[:120] or "작성자 표기 없음"
    return {"url": ii["url"].split("?")[0], "page": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title}",
            "license": lic, "license_url": _strip((meta.get("LicenseUrl") or {}).get("value")) or "",
            "author": author, "size": ii.get("size") or 0}


def main(argv: list[str] | None = None) -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    from app.services.trend_posts.cover import image_dir
    from app.services.trend_posts.model import VALID_IMAGE
    from app.services.trend_posts.service import TrendPosts

    ap = argparse.ArgumentParser(description="트렌드 글 본문 사진 (위키미디어 공용)")
    ap.add_argument("post_id")
    ap.add_argument("commons_file", nargs="?")
    ap.add_argument("--alt", default="")
    ap.add_argument("--caption", default="")
    ap.add_argument("--clear", action="store_true")
    a = ap.parse_args(argv)
    svc = TrendPosts()
    post = svc.get(a.post_id)
    if a.clear:
        svc.update(post.id, {"figures": []})
        print("본문 사진을 모두 뺐어요.")
        return 0
    if not a.commons_file or not a.alt.strip():
        ap.error("위키미디어 파일 이름과 --alt(사진 설명, 화면 낭독용)를 적어 주세요.")
    info = commons_info(a.commons_file)
    if info["size"] > MAX_BYTES:
        print("사진이 8MB 를 넘어요 — 더 작은 파일을 골라 주세요.")
        return 1
    n = len(post.figures) + 1
    name = f"{post.id}-{n}.jpg"
    if not VALID_IMAGE.match(name):
        print(f"파일 이름을 만들 수 없어요: {name}")
        return 1
    req = urllib.request.Request(info["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES or not body.startswith(b"\xff\xd8"):
        print("내려받은 파일이 JPG 가 아니거나 너무 커요.")
        return 1
    d = image_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(body)
    fig = {"file": name, "alt": a.alt.strip()[:200], "caption": a.caption.strip()[:200], "author": info["author"],
           "license": info["license"], "license_url": info["license_url"], "source_url": info["page"]}
    svc.update(post.id, {"figures": [f.model_dump(mode="json") for f in post.figures] + [fig]})
    print(f"붙였어요: {name} · {info['license']} · 사진 {info['author']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
