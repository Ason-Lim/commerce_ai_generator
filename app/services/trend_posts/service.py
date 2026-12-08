"""트렌드 글 상태 바꾸기.  사람(운영자)만 승인한다 — 자동 게시 없음.

  초안 draft ──검토 요청 submit──▶ 검토 대기 pending ──승인 approve(정책 검사 통과 시)──▶ 게시됨 approved
     ▲  고치기 update · 가격 다시 확인 refresh      └──반려 reject(사유 필수)──▶ 반려 rejected ──고치기──▶ 초안
     └──────────────────────────── 내림 withdraw (게시됨 → 내림, 다시 고쳐 검토 요청 가능) ◀─────────┘
같은 주제 글이 최근 30일 안에 있으면 새로 만들지 않고 그 글을 돌려준다(게시 중이면 내림 후 갱신하도록 안내).
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from app.services.trend_posts import draft, policy
from app.services.trend_posts.model import EDITABLE, VALID_ID, HistoryEntry, Post, now_iso, parse_time
from app.services.trend_posts.store import FilePostStore


class PostError(ValueError):
    def __init__(self, message: str, code: str = "bad_request", issues: list | None = None):
        super().__init__(message)
        self.code, self.issues = code, issues or []


EDIT_FIELDS = {"title", "summary", "why", "price_note", "products", "recipe",
               "question", "answer", "criteria", "constraints", "checklist", "sections", "conclusion",
               "summary_lines", "data_change", "data_events", "data_reading", "data_unknown",
               "post_type", "search_series", "search_onset", "template",
               "trend_angle", "purpose", "intro", "figures", "sources", "howto", "asks", "tags", "writer"}   # 12-03 구매 상황 유형 — refresh 스크립트가 다시 계산해 넣는다   # 11-20 프레임 0.4·템플릿 칸 · 11-21 보고서형 · 12-01 글 유형·검색량 흐름


class TrendPosts:
    def __init__(self, store: FilePostStore | None = None, clock: Callable[[], datetime] | None = None):
        self.store = store or FilePostStore()
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # ── 읽기 ──
    def get(self, post_id: str) -> Post:
        post = self.store.get(post_id) if VALID_ID.match(post_id or "") else None
        if post is None:
            raise PostError("글을 찾을 수 없어요.", "not_found")
        return post

    def public(self, post_id: str) -> Post | None:
        """공개 쪽은 이 함수만 쓴다 — 승인된 글이 아니면 None."""
        post = self.store.get(post_id) if VALID_ID.match(post_id or "") else None
        return post if post is not None and post.status == "approved" else None

    def published(self) -> list[Post]:
        return sorted(self.store.by_status("approved"), key=lambda p: p.approved_at or "", reverse=True)

    def check(self, post: Post) -> list[dict]:
        return policy.check(post, self.store.all(), self.clock())

    # ── 만들기 ──
    def recent_same_topic(self, topic: str, days: int = policy.DUPLICATE_DAYS) -> Post | None:
        now = self.clock()
        for p in self.store.all():
            t = parse_time(p.created_at)
            if p.topic == topic and p.status != "withdrawn" and t and now - t <= timedelta(days=days):
                return p
        return None

    def create_from_surge(self, report: dict, keyword: str, *, find_products: Callable[[str], dict] | None = None,
                          find_recipe: Callable[[str], dict] | None = None,
                          template: str | None = None, write: Callable[[str], dict] | None = None,
                          example: str | None = None) -> tuple[Post, bool]:
        """(글, 새로 만들었는지).  리포트에 없는 단어는 만들지 않는다.
        write = 사람 글로 쓰는 AI (writer.ask_from_env) — 주면 규칙 초안을 AI 가 다시 쓴다 (실패하면 규칙 초안 그대로)."""
        item = next((it for it in report.get("items") or [] if it.get("keyword") == keyword), None)
        if item is None:
            raise PostError("리포트에 없는 단어예요.", "not_in_report")
        from app.services.trend_posts import keyword_events
        item = keyword_events.with_events(item)                   # 2026-12-03 함께 확인한 원인 출처 (data/keyword_events.csv)
        same = self.recent_same_topic(keyword)
        if same is not None:
            return same, False
        now = self.clock()
        products = draft.products_from_result(find_products(keyword), now, keyword) if find_products else []
        recipe = draft.recipe_from_result(find_recipe(keyword), keyword) if find_recipe else None
        post = draft.build(item, report.get("data_until"), products=products, recipe=recipe, now=now,
                           sources=_used_sources(report), template=template, recent_types=self.recent_types())
        if self.store.get(post.id) is not None:                 # 같은 날짜·주제 id (내린 글) → 덮어쓰지 않음
            raise PostError(f"같은 주소의 글({post.id})이 이미 있어요. 그 글을 고쳐 다시 검토 요청해 주세요.", "exists")
        if write is not None:                                    # 2026-12-07 사람 글로 (writer.py)
            from app.services.trend_posts import writer
            post = writer.write(post, write, self.store.all(), example=example)
        return self.store.save(post), True

    def rewrite(self, post_id: str, write: Callable[[str], dict] | None, example: str | None = None) -> Post:
        """2026-12-07 'AI로 사람 글 다시 쓰기' — 규칙 문장으로 되돌린 뒤 다시 쓴다. 실패하면 PostError."""
        from app.services.trend_posts import writer

        post = self.get(post_id)
        if post.status not in EDITABLE:
            raise PostError("초안·반려 글만 다시 쓸 수 있어요.", "not_editable")
        if write is None:
            raise PostError("글쓰기 AI 설정(ANTHROPIC_API_KEY)이 없어요.", "no_writer")
        if post.intro and not post.writer:
            raise PostError("사람·Claude 가 다듬은 글(도입 문단 있음)이라 AI 로 다시 쓰지 않아요.", "hand_written")
        base = writer.revert(post)
        new = writer.write(base, write, [p for p in self.store.all() if p.id != post_id], example=example)
        if new is base:
            raise PostError("AI 글이 검사(숫자·글 정책)를 통과하지 못했어요. 다시 눌러 보거나 규칙 글을 그대로 쓰세요.", "writer_failed")
        return self.store.save(self._log(new.model_copy(update={"status": "draft"}), "rewrite", "AI 사람 글"))

    def use_rules(self, post_id: str) -> Post:
        """AI 글 → 규칙 글로 되돌리기."""
        from app.services.trend_posts import writer

        post = self.get(post_id)
        if post.status not in EDITABLE:
            raise PostError("초안·반려 글만 되돌릴 수 있어요.", "not_editable")
        if not post.writer:
            raise PostError("AI 가 쓴 글이 아니에요.", "not_ai")
        return self.store.save(self._log(writer.revert(post).model_copy(update={"status": "draft"}), "rules", "규칙 글로"))

    def recent_types(self, n: int = 2) -> list[str]:
        """최근 게시한 보고서형 글의 유형 (게시 시각 최근 순) — 2026-12-01 같은 유형이 이어지지 않게."""
        done = [p for p in self.store.all() if p.status == "approved" and p.post_type]
        done.sort(key=lambda p: p.approved_at or p.created_at, reverse=True)
        return [p.post_type for p in done[:n]]

    # ── 고치기 ──
    def _log(self, post: Post, action: str, note: str | None = None) -> Post:
        stamp = now_iso(self.clock())
        return post.model_copy(update={"updated_at": stamp,
                                       "history": post.history + [HistoryEntry(at=stamp, action=action, note=note)]})

    def update(self, post_id: str, fields: dict) -> Post:
        post = self.get(post_id)
        if post.status not in EDITABLE:
            raise PostError("초안·반려 글만 고칠 수 있어요 (게시된 글은 내린 뒤 고쳐요).", "not_editable")
        unknown = set(fields) - EDIT_FIELDS
        if unknown:
            raise PostError(f"고칠 수 없는 칸이에요: {', '.join(sorted(unknown))}")
        merged = Post.model_validate({**post.model_dump(mode="json"), **fields, "status": "draft"})
        if "conclusion" in fields and fields["conclusion"] != post.conclusion:   # 결론이 바뀌면 글 틀 칸을 다시 만든다
            from app.services.trend_posts import draft as post_draft
            merged = post_draft.apply_conclusion(merged, merged.conclusion)
        # 제휴 상품이 생기거나 없어지면 [광고]·고지를 그에 맞춘다 (사람이 빼먹지 않게)
        aff = policy.has_affiliate(merged)
        title = merged.title.removeprefix(policy.AD_PREFIX).strip()
        merged = merged.model_copy(update={"title": f"{policy.AD_PREFIX} {title}" if aff else title,
                                           "disclosure": policy.disclosure_text() if aff else None})
        return self.store.save(self._log(merged, "update", ", ".join(sorted(fields))))

    def refresh_products(self, post_id: str, find_products: Callable[[str], dict]) -> Post:
        post = self.get(post_id)
        if post.status not in EDITABLE:
            raise PostError("초안·반려 글만 가격을 다시 확인할 수 있어요.", "not_editable")
        products = draft.products_from_result(find_products(post.topic), self.clock(), post.topic)
        # 2026-12-03 함께 볼 재료는 그 재료 검색어로 다시 찾아 같은 묶음으로 붙인다
        groups: dict[str, list] = {}
        for p in post.products:
            if p.pairing and not p.pairing.startswith(draft.ALT_KIND):   # 다른 종류는 위 검색에서 다시 나눈다
                groups.setdefault(p.pairing, []).append(p)
        for label, olds in groups.items():
            q = olds[0].keyword or label
            fresh = draft.products_from_result(find_products(q), self.clock(), q, limit=len(olds))
            products += [x.model_copy(update={"pairing": label, "pairing_why": olds[0].pairing_why}) for x in fresh]
        return self.update(post_id, {"products": [p.model_dump(mode="json") for p in products]})

    # ── 상태 ──
    def submit(self, post_id: str) -> Post:
        post = self.get(post_id)
        if post.status not in EDITABLE:
            raise PostError("초안·반려 글만 검토 요청할 수 있어요.", "bad_status")
        post = post.model_copy(update={"status": "pending", "submitted_at": now_iso(self.clock())})
        return self.store.save(self._log(post, "submit"))

    def approve(self, post_id: str, note: str | None = None) -> Post:
        post = self.get(post_id)
        if post.status != "pending":
            raise PostError("검토 대기 글만 승인할 수 있어요.", "bad_status")
        issues = self.check(post)
        if issues:
            raise PostError("정책 검사를 통과하지 못해 승인할 수 없어요.", "policy", issues)
        post = post.model_copy(update={"status": "approved", "approved_at": now_iso(self.clock()),
                                       "reviewer_note": note})
        return self.store.save(self._log(post, "approve", note))

    def reject(self, post_id: str, reason: str) -> Post:
        post = self.get(post_id)
        if post.status != "pending":
            raise PostError("검토 대기 글만 반려할 수 있어요.", "bad_status")
        if not (reason or "").strip():
            raise PostError("반려 사유를 적어 주세요.")
        post = post.model_copy(update={"status": "rejected", "reviewer_note": reason.strip()})
        return self.store.save(self._log(post, "reject", reason.strip()))

    def withdraw(self, post_id: str, reason: str | None = None) -> Post:
        post = self.get(post_id)
        if post.status != "approved":
            raise PostError("게시된 글만 내릴 수 있어요.", "bad_status")
        post = post.model_copy(update={"status": "withdrawn"})
        return self.store.save(self._log(post, "withdraw", reason))

    DELETABLE = ("draft", "rejected", "withdrawn")

    def delete(self, post_id: str) -> Post:
        """초안·반려·내린 글 지우기 (2026-11-21 v1.1 — 시험 초안 정리). 게시 중·검토 대기 글은 먼저 내리거나 반려.
        되돌릴 수 없다. 지운 글(지우기 전 내용)을 돌려준다 — 대표 그림 파일 정리는 부르는 쪽."""
        post = self.get(post_id)
        if post.status not in self.DELETABLE:
            raise PostError("초안·반려·내린 글만 지울 수 있어요. 게시된 글은 먼저 내려 주세요.", "bad_status")
        self.store.delete(post.id)
        return post

    def reopen(self, post_id: str) -> Post:
        """내린 글을 다시 초안으로 (고쳐서 다시 검토 요청)."""
        post = self.get(post_id)
        if post.status != "withdrawn":
            raise PostError("내린 글만 다시 초안으로 돌릴 수 있어요.", "bad_status")
        return self.store.save(self._log(post.model_copy(update={"status": "draft"}), "reopen"))


def _used_sources(report: dict) -> dict:
    try:
        from app.services.trends.surge import used_sources

        return used_sources(report)
    except Exception:  # noqa: BLE001 — 출처 표시만 줄어든다
        return {}
