/**
 * 문의하기 /#/help (2026-12-29 사용자 결정 '문의 나누기부터').
 * 종류를 고르고 글을 적어 [문의 보내기]를 눌렀을 때만 접수한다. 이름·연락처 칸은 없다. 답은 내 보관함 → 문의에도 남는다.
 * 같은 날 결정(관리자는 꼭 볼 것만): 대부분은 보내는 즉시 답이 나오고, 식품 안전·우리 책임 분쟁 등만 사람이 답한다 (서버 cs/auto_answer.py).
 */
import { useEffect, useRef, useState } from "react";
import type { ShelfTicket } from "../types/blocks";
import { moreInquiry, sendInquiry, type InquiryResult } from "../api/client";
import { cx } from "../lib/format";
import { Markdown } from "../lib/Markdown";
import { PENDING_ASK } from "./TrendsPage";
import { Brand } from "./Brand";
import { HELP_HASH, ME_HASH, MobileTabBar, MOBILE_TAB_H, ShelfLink, SiteFooter, SiteNav } from "./SiteNav";

const MAX = 500;
const KINDS: { key: string; label: string; hint: string; example: string }[] = [
  { key: "site", label: "사이트 이용", hint: "", example: "예: 비교표가 화면에서 잘려 보여요" },
  { key: "recommend", label: "추천이 이상해요", hint: "무엇을 물었고 어떤 답이 나왔는지 적어 주시면 빨리 찾을 수 있어요.", example: "예: 떡국 떡을 찾았는데 떡볶이 떡이 나왔어요" },
  { key: "food_safety", label: "식품 안전 신고", hint: "몸이 불편하면 먼저 진료를 받아 주세요. 상품 이름과 산 곳을 함께 적고, 남은 상품과 포장은 보관해 주세요. 식품의약품안전처(국번 없이 1399)에도 신고할 수 있어요.", example: "예: 쿠팡에서 산 ○○ 만두에서 비닐 조각이 나왔어요" },
  { key: "privacy", label: "기록·개인정보", hint: "기록은 언제든 직접 지울 수 있어요. 내 보관함에서 하나씩, 또는 맨 아래에서 한꺼번에 지우세요.", example: "예: 대화 기록은 어떻게 지우나요?" },
  { key: "order", label: "산 곳에서 해결이 안 돼요", hint: "환불과 배송은 상품을 산 곳에서 처리해요. 저희가 대신 환불해 드릴 수는 없어요. 저희가 보여 드린 정보가 잘못됐다면 사람이 확인해요.", example: "예: 여기서 본 상품과 다른 상품이 왔는데 판매처가 답이 없어요" },
];
const ERR: Record<string, string> = {
  short: "무슨 일인지 조금만 더 적어 주세요.",
  too_many: "짧은 시간에 여러 번 보내셨어요. 한 시간 뒤에 다시 보내 주세요.",
};
const FAIL = "보내지 못했어요. 적은 글은 그대로 있으니 잠시 뒤 다시 눌러 주세요.";

const day = (iso: string) => `${Number(iso.slice(5, 7))}월 ${Number(iso.slice(8, 10))}일`;

type Sent = InquiryResult & { ticket: ShelfTicket };

/** 바로 나간 답 */
function Answered({ ticket, answer, actions = [], more, masked, again }: Sent & { again: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [asked, setAsked] = useState<{ human: boolean; ticket: ShelfTicket } | null>(null);
  const [fail, setFail] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { box.current?.focus(); }, []);
  async function notSolved() {
    setBusy(true);
    setFail(false);
    try {
      const r = await moreInquiry(ticket.id);
      if (r.ok && r.ticket) setAsked({ human: Boolean(r.human), ticket: r.ticket });
      else setFail(true);
    } catch { setFail(true); }
    setBusy(false);
  }
  return (
    <div ref={box} tabIndex={-1} role="status" className="space-y-3 rounded-2xl border border-line bg-surface px-5 py-4 outline-none">
      <p className="text-lg font-bold">답변이에요 <span className="ml-1 rounded-full bg-chip px-2 py-0.5 align-middle text-xs font-normal text-ink2">자동 답변</span></p>
      <Markdown text={answer ?? ""} className="space-y-1.5 text-[15px] leading-relaxed" />
      {actions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {actions.map((a, i) => (
            <a key={a.label} href={a.href ?? "/#"} className={i === 0 ? "primary-btn inline-flex items-center" : "chip-btn"}
              {...(a.href?.startsWith("https://") ? { target: "_blank", rel: "noopener noreferrer" } : {})}
              onClick={() => { if (a.ask) try { sessionStorage.setItem(PENDING_ASK, a.ask); } catch { /* 막혀도 대화 화면으로는 간다 */ } }}>{a.label}</a>
          ))}
        </div>
      )}
      {masked && masked.length > 0 && <p className="text-sm text-ink3">개인정보로 보이는 부분({masked.join("·")})은 가리고 저장했어요.</p>}
      {asked ? (
        <p className="rounded-xl bg-chip px-3.5 py-2.5 text-[15px] leading-relaxed">
          {asked.human
            ? <>사람이 확인할게요. {day(asked.ticket.due_at)}까지 <b>내 보관함의 문의</b>에 답을 남겨요. 기록을 지우면 답을 볼 수 없어요.</>
            : <>고칠 목록에 넣었어요. 업그레이드할 때 살펴볼게요. 하나하나 따로 답을 드리지는 못해요.</>}
        </p>
      ) : (
        <div className="flex flex-wrap gap-2 border-t border-line pt-3">
          {more && <button type="button" disabled={busy} onClick={() => void notSolved()} className="chip-btn">{more}</button>}
          <button type="button" onClick={again} className="chip-btn">다른 문의 남기기</button>
        </div>
      )}
      {fail && <p role="alert" className="text-sm font-semibold text-warn">보내지 못했어요. 잠시 뒤 다시 눌러 주세요.</p>}
      <p className="text-sm text-ink3">이 답은 <a href={"/" + ME_HASH} className="underline underline-offset-2">내 보관함의 문의</a>에도 남아요. 거기서 지울 수 있어요.</p>
    </div>
  );
}

function Done({ ticket, domain, masked, again }: Sent & { again: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { box.current?.focus(); }, []);
  return (
    <div ref={box} tabIndex={-1} role="status" className="space-y-2 rounded-2xl border border-accent bg-surface px-5 py-4 outline-none">
      <p className="text-lg font-bold">접수했어요</p>
      {domain === "emergency" && (
        <p className="rounded-xl bg-warnSoft px-3.5 py-2.5 text-[15px] leading-relaxed text-warn">
          지금 위험한 상황이라면 답을 기다리지 말고 가까운 사람이나 긴급 기관에 바로 도움을 요청해 주세요.</p>
      )}
      {domain === "food_safety" && (
        <p className="rounded-xl bg-warnSoft px-3.5 py-2.5 text-[15px] leading-relaxed text-warn">
          몸이 불편하면 먼저 진료를 받아 주세요. 식품의약품안전처(국번 없이 1399)에도 신고할 수 있어요.</p>
      )}
      <p className="text-[15px] leading-relaxed text-ink2">
        접수 번호 <b className="text-ink">{ticket.id}</b><br />
        {domain === "food_safety" || domain === "emergency" ? "" : `${day(ticket.due_at)}까지 `}사람이 확인하고 <b className="text-ink">내 보관함의 문의</b>에 답을 남겨요. 이 브라우저에서만 볼 수 있으니 기록을 지우지 마세요.
      </p>
      {masked && masked.length > 0 && <p className="text-sm text-ink3">개인정보로 보이는 부분({masked.join("·")})은 가리고 접수했어요.</p>}
      <div className="flex flex-wrap gap-2 pt-1">
        <a href={"/" + ME_HASH} className="chip-btn">내 보관함 보기</a>
        <button type="button" onClick={again} className="chip-btn">다른 문의 남기기</button>
      </div>
    </div>
  );
}

export function HelpPage() {
  const from = window.location.hash.slice(HELP_HASH.length + 1);
  const [kind, setKind] = useState(KINDS.some((k) => k.key === from) ? from : "");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState<Sent | null>(null);
  useEffect(() => { document.title = "문의하기 | AI 식품 추천"; }, []);
  const now = KINDS.find((k) => k.key === kind);

  async function send() {
    if (busy) return;
    if (!kind) { setErr("어떤 문의인지 먼저 골라 주세요."); return; }
    if (text.trim().length < 5) { setErr(ERR.short); return; }
    setBusy(true);
    setErr("");
    try {
      const r = await sendInquiry(kind, text);
      if (r.ok && r.ticket) { setDone({ ...r, ticket: r.ticket }); setText(""); }
      else setErr(ERR[r.error ?? ""] ?? FAIL);
    } catch { setErr(FAIL); }
    setBusy(false);
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/95 backdrop-blur">
        <div className="mx-auto flex h-[64px] w-full max-w-[900px] items-center justify-between gap-3 px-4 sm:px-8">
          <Brand />
          <div className="flex items-center gap-2"><SiteNav current="me" /><ShelfLink /></div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[760px] px-4 pt-8 sm:px-8 sm:!pb-12" style={{ paddingBottom: MOBILE_TAB_H + 32 }}>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">문의하기</h1>
        <p className="mt-2 text-[15px] leading-7 text-ink2">적어 주시면 바로 답해 드려요. 식품 안전 신고처럼 꼭 확인할 일은 사람이 보고 답해요. 로그인이나 연락처는 필요 없어요.</p>
        <div className="mt-6">
          {done ? done.answer ? <Answered {...done} again={() => setDone(null)} /> : <Done {...done} again={() => setDone(null)} /> : (
            <form onSubmit={(e) => { e.preventDefault(); void send(); }} className="space-y-4" noValidate>
              <fieldset>
                <legend className="font-bold">어떤 문의인가요?</legend>
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {KINDS.map((k) => (
                    <button key={k.key} type="button" aria-pressed={kind === k.key} onClick={() => { setKind(k.key); setErr(""); }}
                      className={cx("chip-btn", kind === k.key && "!border-accent !bg-accentSoft font-semibold !text-accent")}>{k.label}</button>
                  ))}
                </div>
              </fieldset>
              {now?.hint && <p className="rounded-xl bg-chip px-3.5 py-2.5 text-[15px] leading-relaxed text-ink2">{now.hint}</p>}
              <div className="rounded-2xl border border-line bg-surface px-4 py-3.5 focus-within:border-accent">
                <label htmlFor="help-text" className="font-bold">무슨 일인지 적어 주세요</label>
                <textarea id="help-text" value={text} maxLength={MAX} rows={5} aria-describedby="help-note"
                  onChange={(e) => { setText(e.target.value); setErr(""); }} placeholder={now?.example ?? "예: 비교표가 화면에서 잘려 보여요"}
                  className="mt-2 block w-full resize-y bg-transparent text-base leading-relaxed outline-none placeholder:text-ink3" />
                <p id="help-note" className="mt-1 flex justify-between gap-3 text-xs text-ink3">
                  <span>이름, 전화번호, 주소는 적지 마세요.</span><span className="shrink-0">{text.length}/{MAX}</span>
                </p>
              </div>
              {err && <p role="alert" className="text-sm font-semibold text-warn">{err}</p>}
              <button type="submit" disabled={busy} className="primary-btn">{busy ? "보내는 중" : "문의 보내기"}</button>
            </form>
          )}
        </div>
        <SiteFooter />
      </main>
      <MobileTabBar current="me" />
    </div>
  );
}
