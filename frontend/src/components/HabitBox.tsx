/**
 * 내 보관함 '생활 패턴 기억' (2027-01-01 사용자 결정: 몸 상태·주량도 기억).
 * - 서버가 켜져 있을 때만 보인다 (HABIT_MEMORY). 끼니와 몸 상태·주량은 동의를 따로 받고, 처음에는 아무것도 골라 두지 않는다.
 * - 동의 문구를 고치면 서버 habit.py 의 VERSION 도 올린다.
 */
import { useEffect, useState } from "react";
import { CalendarHeart, X } from "lucide-react";
import { changeHabit } from "../api/client";
import type { HabitKind, HabitRow, HabitView } from "../types/blocks";
import { Section } from "./MyShelf";
import { PrivacyLink } from "./SiteNav";

const FAIL = "저장하지 못했어요. 잠시 후 다시 해 주세요.";
const day = (d: string) => `${Number(d.slice(5, 7))}월 ${Number(d.slice(8, 10))}일`;
const KIND: Record<HabitKind, string> = { meal: "끼니와 준비 방식", body: "몸 상태와 주량" };

function Terms({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="mt-2 grid grid-cols-[4.5rem_1fr] gap-x-3 gap-y-1 text-xs leading-relaxed text-ink2">
      {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-ink3">{k}</dt><dd>{v}</dd></div>)}
    </dl>
  );
}

function Consent({ now, onAgree, onClose }: { now: HabitKind[]; onAgree: (kinds: HabitKind[], adult: boolean) => void; onClose?: () => void }) {
  const [meal, setMeal] = useState(now.includes("meal"));
  const [body, setBody] = useState(now.includes("body"));
  const [adult, setAdult] = useState(false);
  const kinds: HabitKind[] = [...(meal ? ["meal" as const] : []), ...(body ? ["body" as const] : [])];
  return (
    <div className="space-y-3 text-sm">
      <p className="leading-relaxed text-ink2">
        대화에서 말씀하신 것을 기억해 두었다가 "나한테 맞는 음식 추천해 줘"라고 물으실 때 써요.
        원하는 것만 고르세요. 동의하지 않아도 대화와 추천은 똑같이 쓸 수 있어요.
      </p>
      <div className="rounded-2xl border border-line p-4">
        <label className="flex items-start gap-2.5 font-semibold">
          <input type="checkbox" className="mt-1" checked={meal} onChange={(e) => setMeal(e.target.checked)} />
          <span>[선택] 끼니와 준비 방식을 기억하는 데 동의해요</span>
        </label>
        <Terms rows={[["기억할 것", "아침·점심·저녁·야식 같은 끼니와 거르는 끼니, 간단히·직접 요리 같은 준비 방식, 말한 날짜"],
          ["쓰는 곳", "내 습관에 맞는 음식을 물을 때 답하기"], ["기간", "말한 날부터 90일"]]} />
      </div>
      <div className="rounded-2xl border border-line p-4">
        <label className="flex items-start gap-2.5 font-semibold">
          <input type="checkbox" className="mt-1" checked={body} onChange={(e) => setBody(e.target.checked)} />
          <span>[선택] 건강에 관한 민감정보인 몸 상태와 주량을 기억하는 데 동의해요</span>
        </label>
        <Terms rows={[["기억할 것", "숙취·속쓰림·더부룩함·메스꺼움·혈당·변비를 말한 것과 그 날짜, 말한 주량"],
          ["쓰는 곳", "내 상태에 맞는 음식을 물을 때 답하기. 상품 순서, 광고, 통계에는 쓰지 않아요"], ["기간", "말한 날부터 90일"]]} />
      </div>
      <p className="text-xs leading-relaxed text-ink3">
        쓰신 문장은 여기에 적지 않아요. 가족이나 친구 이야기는 기억하지 않도록 만들었지만 잘못 읽을 수 있으니, 기억한 것은 여기에서 보고 지워 주세요.
        언제든 그만둘 수 있고, 그만두면 바로 지워요. 자세한 내용은 <PrivacyLink />에 있어요.
      </p>
      <label className="flex items-center gap-2.5"><input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />만 14세 이상이에요</label>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={!kinds.length || !adult} onClick={() => onAgree(kinds, adult)} className="primary-btn text-sm">고른 것만 기억하기</button>
        {onClose && <button type="button" onClick={onClose} className="ghost-btn">닫기</button>}
      </div>
    </div>
  );
}

function Rows({ title, rows, onDrop }: { title: string; rows: HabitRow[]; onDrop: (r: HabitRow) => void }) {
  return (
    <div>
      <h3 className="text-xs font-bold text-ink3">{title}</h3>
      {rows.length ? (
        <ul className="divide-y divide-line">
          {rows.map((r) => (
            <li key={r.axis + r.value} className="flex items-center gap-3 py-2">
              <p className="min-w-0 flex-1"><b>{r.axis === "주량" ? `주량 ${r.value}` : r.value}</b>
                <span className="ml-2 text-xs text-ink3">{r.days > 1 ? `${r.days}일 말함 · 마지막 ${day(r.last)}` : `${day(r.last)}에 말함`}</span></p>
              <button type="button" aria-label={`${r.value} 지우기`} onClick={() => onDrop(r)}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-ink3 hover:bg-chip"><X size={16} aria-hidden /></button>
            </li>
          ))}
        </ul>
      ) : <p className="py-2 text-ink3">아직 기억한 것이 없어요.</p>}
    </div>
  );
}

export function HabitBox({ onEnabled }: { onEnabled?: (on: boolean) => void }) {
  const [view, setView] = useState<HabitView | null>(null);
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => { changeHabit({ action: "view" }).then((r) => { setView(r); onEnabled?.(r.enabled); }).catch(() => {}); }, [onEnabled]);
  if (!view?.enabled) return null;

  async function run(body: Parameters<typeof changeHabit>[0], done: string) {
    try {
      const r = await changeHabit(body);
      if (!r.ok) { setMsg(r.error === "no_storage" ? "이 브라우저가 저장을 막고 있어 기억할 수 없어요." : FAIL); return; }
      setView(r);
      setOpen(false);
      setMsg(done);
    } catch { setMsg(FAIL); }
  }
  const on = view.kinds.length > 0;
  return (
    <Section id="shelf-habit" icon={CalendarHeart} title="생활 패턴 기억">
      {msg && <p role="status" className="mb-3 rounded-xl bg-chip px-4 py-2.5 text-sm">{msg}</p>}
      {!on || open ? (
        <Consent now={view.kinds} onClose={on ? () => setOpen(false) : undefined}
          onAgree={(kinds, adult) => void run({ action: "agree", kinds, adult, version: view.version }, `이제 ${kinds.map((k) => KIND[k]).join(", ")}을 기억해요.`)} />
      ) : (
        <div className="space-y-3 text-sm">
          <p className="text-ink2">{view.kinds.map((k) => KIND[k]).join(", ")}을 기억하고 있어요. 90일이 지나면 저절로 지워져요.</p>
          {view.kinds.includes("meal") && <Rows title="끼니와 준비 방식" rows={view.rows.filter((r) => r.axis === "끼니" || r.axis === "습관" || r.axis === "준비")}
            onDrop={(r) => void run({ action: "drop", axis: r.axis, value: r.value }, `'${r.value}' 기록을 지웠어요.`)} />}
          {view.kinds.includes("body") && <Rows title="몸 상태와 주량" rows={view.rows.filter((r) => r.axis === "몸" || r.axis === "주량")}
            onDrop={(r) => void run({ action: "drop", axis: r.axis, value: r.value }, `'${r.value}' 기록을 지웠어요.`)} />}
          <div className="flex flex-wrap gap-2 pt-1">
            <button type="button" onClick={() => { setMsg(""); setOpen(true); }} className="ghost-btn">동의 바꾸기</button>
            {view.rows.length > 0 && <button type="button" onClick={() => void run({ action: "clear" }, "기억한 것을 모두 지웠어요. 앞으로 말씀하시는 것은 다시 기억해요.")} className="ghost-btn">기억한 것 모두 지우기</button>}
            <button type="button" onClick={() => void run({ action: "stop" }, "그만 기억할게요. 기억한 것과 동의 기록을 지웠어요.")}
              className="ghost-btn text-red-700">그만 기억하기</button>
          </div>
        </div>
      )}
    </Section>
  );
}
