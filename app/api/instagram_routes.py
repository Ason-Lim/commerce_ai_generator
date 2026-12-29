"""인스타그램 작업실 화면과 API (2026-12-29) — 기능은 app/services/instagram/studio.py 하나, 들어오는 문만 둘.

  관리자(trendguide)   GET /admin/instagram    POST /admin/api/instagram/{act,file,photo,video}      관리자 로그인
  미니숍 셀러          GET /seller/instagram   POST /seller/api/instagram/{act,file,photo,video}     초대 코드(key)
셀러 쪽은 셀러 번호를 받지 않는다 — 코드로만 주인을 정한다(셀러 간 격리). 코드는 주소에 넣지 않는다(그림도 POST 로 받는다).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from app.admin.auth import require_admin
from app.api.corpmall_routes import NOINDEX, _client
from app.services.instagram import publish, studio

router = APIRouter(tags=["instagram"], include_in_schema=False)
PAGE = Path(studio.__file__).with_name("web") / "studio.html"
ADMIN = [Depends(require_admin)]


class ActIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field("", max_length=40)
    action: str = Field(..., max_length=20)
    id: str | None = Field(None, max_length=20)
    data: dict | None = None


def _seller(key: str, request: Request, data: dict | None = None) -> tuple[str, str]:
    """코드로 가게를 찾고, 이 가게가 인스타그램 서비스를 쓰는지 본다 (services.RULES)"""
    from app.services.seller import services, store

    try:
        r = services.check(services.engine(), request.url.path, {**(data or {}), "key": key}, _client(request))
    except store.SellerError as e:
        raise studio.StudioError(str(e)) from None
    return studio.seller_owner(r["seller_id"]), r["name"]


def _run(fn):
    try:
        got = fn()
    except studio.StudioError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400, headers=NOINDEX)
    if isinstance(got, tuple):
        return Response(got[0], media_type=got[1], headers={**NOINDEX, "Cache-Control": "no-store"})
    return JSONResponse({"ok": True, **got}, headers=NOINDEX)


def _photo(owner: str, shop: str, f: UploadFile) -> dict:
    raw = f.file.read(studio.MAX_PHOTO_BYTES + 1)
    return {"photo": studio.add_photo(owner, raw, f.filename or "", shop), "state": studio.state(owner, shop)}


def _video(owner: str, shop: str, f: UploadFile) -> dict:
    return {"video": studio.add_video(owner, f.file, f.filename or "", shop), "state": studio.state(owner, shop)}


@router.api_route("/ig/{name}", methods=["GET", "HEAD"])
def shared(name: str):
    """인스타그램이 올릴 파일을 가져가는 주소 — 올리는 중인 것만, 두 시간까지 (publish.py)"""
    p = publish.shared_file(name) if len(name) < 400 else None
    if p is None:
        return Response(status_code=404, headers=NOINDEX)
    return FileResponse(
        p,
        media_type="video/mp4" if p.suffix == ".mp4" else "image/jpeg",
        headers={**NOINDEX, "Cache-Control": "no-store"},
    )


# ── 관리자 ──
@router.get("/admin/instagram")
def admin_page(request: Request):
    from app.admin.routes import _page

    return _page(request, PAGE)


@router.post("/admin/api/instagram/act", dependencies=ADMIN)
def admin_act(body: ActIn):
    return _run(lambda: studio.act(studio.STARTER, body.action, body.model_dump()))


@router.post("/admin/api/instagram/file", dependencies=ADMIN)
def admin_file(body: ActIn):
    return _run(lambda: studio.file(studio.STARTER, body.action, body.model_dump()))


@router.post("/admin/api/instagram/photo", dependencies=ADMIN)
def admin_photo(file: Annotated[UploadFile, File()]):
    return _run(lambda: _photo(studio.STARTER, "", file))


@router.post("/admin/api/instagram/video", dependencies=ADMIN)
def admin_video(file: Annotated[UploadFile, File()]):
    return _run(lambda: _video(studio.STARTER, "", file))


# ── 미니숍 셀러 ──
@router.get("/seller/instagram")
def seller_page():
    page = PAGE.read_text(encoding="utf-8").replace("</head>", '<script src="/seller/menu.js"></script></head>', 1)
    page = re.sub(
        r"<aside>.*?</aside>", "", page, count=1, flags=re.S
    )  # 관리자 메뉴는 셀러에게 보내지 않는다
    return HTMLResponse(page, headers=NOINDEX)


@router.post("/seller/api/instagram/act")
def seller_act(body: ActIn, request: Request):
    def go():
        owner, shop = _seller(body.key, request, {"action": body.action})
        return studio.act(owner, body.action, body.model_dump(), shop)

    return _run(go)


@router.post("/seller/api/instagram/file")
def seller_file(body: ActIn, request: Request):
    def go():
        owner, shop = _seller(body.key, request)
        return studio.file(owner, body.action, body.model_dump(), shop)

    return _run(go)


@router.post("/seller/api/instagram/photo")
def seller_photo(request: Request, key: Annotated[str, Form(max_length=40)], file: Annotated[UploadFile, File()]):
    def go():
        owner, shop = _seller(key, request)
        return _photo(owner, shop, file)

    return _run(go)


@router.post("/seller/api/instagram/video")
def seller_video(request: Request, key: Annotated[str, Form(max_length=40)], file: Annotated[UploadFile, File()]):
    def go():
        owner, shop = _seller(key, request)
        return _video(owner, shop, file)

    return _run(go)
