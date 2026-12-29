"""사진 AI (2026-12-29) — 글로 사진 그리기, 가진 사진을 글로 고치기. 맥미니의 ComfyUI 에 맡긴다.

사용자: '사진 이미지도 AI가 만들어 줄 수 있게 … 프롬프트로 원하는 컨셉을 넣으면 생성되고'.

* **연결해야 켜진다.** INSTAGRAM_COMFY_URL (예: http://127.0.0.1:8188) 과 작업 파일이 있어야 하고, 없으면 화면에 칸이 나오지 않는다.
* 작업 파일: var/instagram_engine/make.json · edit.json (INSTAGRAM_COMFY_DIR 로 바꿈). ComfyUI 에서 잘 되는 것을 확인한 뒤
  'API 형식으로 내보내기' 한 파일이다. 값 자리에 "{{prompt}}" · "{{seed}}" · "{{image}}"(edit 만) 를 적어 둔다. 그래서 모델을 바꿔도 코드는 그대로다.
* 이 컴퓨터나 같은 집 안(사설 주소)의 엔진만 부른다. 사진과 글을 외부 AI 로 보내지 않는다.
* 후보 모델: FLUX.2 [klein] 4B (Apache-2.0, 그리기+고치기). 9B 는 비상업용이라 쓰지 않는다. **실제 엔진으로는 아직 시험하지 않았다.**
"""

from __future__ import annotations

import ipaddress
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from app.services.instagram import cards

TIMEOUT = 600
_ROOT = Path(__file__).resolve().parents[3]
_http = requests.Session()
_http.trust_env, _http.max_redirects = False, 0  # 정해 둔 엔진 밖으로 나가지 않게


class DrawError(Exception):
    pass


def _url() -> str:
    """이 컴퓨터나 사설 주소만"""
    u = (os.getenv("INSTAGRAM_COMFY_URL") or "").strip().rstrip("/")
    host = urlsplit(u).hostname or ""
    try:
        near = host == "localhost" or ipaddress.ip_address(host).is_private
    except ValueError:
        near = False
    return u if near and u.startswith(("http://", "https://")) else ""


def _file(kind: str) -> Path:
    return Path(os.getenv("INSTAGRAM_COMFY_DIR") or _ROOT / "var" / "instagram_engine") / f"{kind}.json"


def ready() -> dict:
    on = bool(_url())
    return {k: on and _file(k).exists() for k in ("make", "edit")}


def _fill(x, values: dict):
    if isinstance(x, dict):
        return {k: _fill(v, values) for k, v in x.items()}
    if isinstance(x, list):
        return [_fill(v, values) for v in x]
    if isinstance(x, str):
        for k, v in values.items():
            if x == k:
                return v
            x = x.replace(k, str(v))
    return x


def draw(prompt: str, image: bytes | None = None):
    """→ 그림(PIL). image 가 있으면 그 사진을 고친다."""
    url, kind = _url(), "edit" if image else "make"
    if not ready()[kind]:
        raise DrawError("사진 AI가 아직 연결되지 않았어요")
    try:
        values = {"{{prompt}}": prompt, "{{seed}}": secrets.randbelow(2**31)}
        if image:
            r = _http.post(f"{url}/upload/image", files={"image": (f"tg_{secrets.token_hex(6)}.jpg", image, "image/jpeg")}, timeout=60)  # fmt: skip
            r.raise_for_status()
            j = r.json()
            values["{{image}}"] = f"{j['subfolder']}/{j['name']}" if j.get("subfolder") else j["name"]
        flow = _fill(json.loads(_file(kind).read_text(encoding="utf-8")), values)
        r = _http.post(f"{url}/prompt", json={"prompt": flow}, timeout=60)
        r.raise_for_status()
        job, end = r.json()["prompt_id"], time.monotonic() + TIMEOUT
        while True:
            got = _http.get(f"{url}/history/{job}", timeout=30).json().get(job)
            if got and (got.get("status") or {}).get("status_str") == "error":
                raise DrawError("그림을 만들지 못했어요. 글을 바꿔 다시 해 주세요")
            if got and got.get("outputs"):
                break
            if time.monotonic() > end:
                raise DrawError("너무 오래 걸려 멈췄어요. 잠시 뒤 다시 해 주세요")
            time.sleep(2)
        files = [f for o in got["outputs"].values() for f in o.get("images") or []]
        pick = next((f for f in files if f.get("type") == "output"), files[0] if files else None)
        if pick is None:
            raise DrawError("그림을 만들지 못했어요. 글을 바꿔 다시 해 주세요")
        r = _http.get(f"{url}/view", params={k: pick.get(k, "") for k in ("filename", "subfolder", "type")}, timeout=60)  # fmt: skip
        r.raise_for_status()
        return cards.load_photo(r.content)
    except requests.RequestException, KeyError, ValueError, OSError, AttributeError:
        raise DrawError("사진 AI에 연결하지 못했어요. 잠시 뒤 다시 해 주세요") from None
