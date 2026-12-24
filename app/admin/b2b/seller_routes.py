"""판매자 찾기 화면의 API (2026-12-24) — 모두 운영자 토큰이 있어야 한다. 화면 주소는 app/admin/routes.py 의 /admin/b2b/sellers."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.admin.auth import require_admin
from app.admin.b2b import seller_book as book
from app.admin.b2b import seller_index as index
from app.services.corpmall.store import MallError

router = APIRouter(dependencies=[Depends(require_admin)])


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TermsIn(_In):
    bid_id: str = Field(..., min_length=1, max_length=80)
    terms: dict[str, str] = Field(default_factory=dict, max_length=10)


class AddIn(_In):
    ref: str = Field(..., min_length=3, max_length=200)
    bid_id: str = Field("", max_length=80)
    item: str = Field("", max_length=80)
    reason: str = Field("", max_length=120)
    products: list[str] = Field(default_factory=list, max_length=10)


class EditIn(_In):
    status: str | None = Field(None, max_length=10)
    memo: str | None = Field(None, max_length=300)
    contact: dict[str, str] | None = None


class DraftIn(_In):
    terms: dict[str, str] = Field(default_factory=dict, max_length=10)


class LinkIn(_In):
    a: str = Field(..., min_length=3, max_length=200)
    b: str = Field(..., min_length=3, max_length=200)
    note: str = Field("", max_length=150)


class NoteIn(_In):
    note: str = Field("", max_length=200)


def _call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except index.IndexMissing as e:
        raise HTTPException(503, str(e)) from e
    except sqlite3.Error as e:
        raise HTTPException(503, "찾기용 표를 읽지 못했어요. 표를 다시 만들어 주세요") from e
    except (book.BookError, MallError, ValueError) as e:
        raise HTTPException(400, str(e)) from e


@router.get("/admin/api/b2b-sellers/info")
def sellers_info():
    """찾기용 표 상태와 고를 수 있는 값. 표가 없어도 화면은 열린다."""
    try:
        got = index.info()
    except index.IndexMissing as e:
        got = {"missing": str(e), "kinds": []}
    return {"index": got, "sidos": list(index.SIDO), "status": book.STATUS, "storage": book.STORAGE}


@router.get("/admin/api/b2b-sellers")
def sellers_search(
    q: str = Query("", max_length=80),
    region: str = Query("", max_length=50),
    kind: str = Query("", max_length=30),
    near: str = Query("", max_length=80),
    include_unknown: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    got = _call(index.search, q, region, kind, include_unknown=include_unknown, near=near, offset=offset, limit=limit)
    return {**got, "known": book.search_known(q) if offset == 0 else None}


@router.get("/admin/api/b2b-sellers/terms")
def sellers_terms(bid: str = Query(..., min_length=1, max_length=80)):
    return _call(book.bid_terms, bid)


@router.post("/admin/api/b2b-sellers/terms")
def sellers_terms_save(body: TermsIn):
    return _call(book.save_terms, body.bid_id, body.terms)


@router.get("/admin/api/b2b-shortlist")
def shortlist(bid: str | None = Query(None, max_length=80)):
    return {"items": _call(book.shortlist, bid)}


@router.post("/admin/api/b2b-shortlist")
def shortlist_add(body: AddIn):
    return _call(book.add, body.ref, body.bid_id, body.item, body.reason, body.products)


@router.get("/admin/api/b2b-shortlist/{sid}")
def shortlist_detail(sid: str):
    return _call(book.detail, sid)


@router.post("/admin/api/b2b-shortlist/{sid}")
def shortlist_edit(sid: str, body: EditIn):
    return _call(book.edit, sid, status=body.status, memo=body.memo, contact=body.contact)


@router.delete("/admin/api/b2b-shortlist/{sid}")
def shortlist_remove(sid: str):
    _call(book.remove, sid)
    return {"ok": True}


@router.post("/admin/api/b2b-shortlist/{sid}/request")
def shortlist_request(sid: str, body: DraftIn):
    """견적 요청서 초안 글. 보내지 않는다."""
    return _call(book.request_draft, sid, body.terms)


@router.post("/admin/api/b2b-shortlist/{sid}/to-supplier")
def shortlist_to_supplier(sid: str):
    return _call(book.to_supplier, sid)


@router.get("/admin/api/b2b-links")
def links():
    return {"items": _call(book.links)}


@router.get("/admin/api/b2b-links/suggest")
def links_suggest(ref: str = Query(..., min_length=3, max_length=200)):
    return _call(book.suggest, ref)


@router.post("/admin/api/b2b-links")
def links_add(body: LinkIn):
    return _call(book.link, body.a, body.b, body.note)


@router.post("/admin/api/b2b-links/{link_id}/release")
def links_release(link_id: str, body: NoteIn):
    _call(book.release, link_id, body.note)
    return {"ok": True}
