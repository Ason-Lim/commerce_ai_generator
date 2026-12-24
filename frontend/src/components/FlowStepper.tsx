import type { FlowStep } from "../state/useConversation";
import { cx } from "../lib/format";

const STEPS: { n: FlowStep; label: string }[] = [
  { n: 1, label: "원하는 것" },
  { n: 2, label: "조건 확인" },
  { n: 3, label: "후보 비교" },
  { n: 4, label: "상품 판단" },
  { n: 5, label: "구매 연결" },
];

/** 지금 어느 단계인지 보여 주는 진행 표시.
 *  compact: 좁은 머리줄용 한 덩어리 (B안, 2026-11-18). 2026-12-22: '3/5 후…'가 남은 질문 수로 읽혔다 —
 *  숫자는 빼고 단계 이름만 온전히 쓴다 (점 5개와 읽어 주는 이름에는 몇 단계인지 그대로). */
export function FlowStepper({ step, compact = false }: { step: FlowStep; compact?: boolean }) {
  if (compact) {
    const cur = STEPS.find(s => s.n === step) ?? STEPS[0];
    return (
      <span className="flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full bg-chip px-3 py-1 text-xs sm:max-[699px]:p-1.5"
        aria-label={`진행 단계 ${step}/5 ${cur.label}`} title={STEPS.map(s => `${s.n} ${s.label}`).join(" › ")}>
        {/* 2026-11-23: 점 5개는 넓은 화면에서만 (머리줄 겹침 방지) */}
        <span className="hidden shrink-0 items-center gap-1 lg:flex" aria-hidden>
          {STEPS.map(s => (
            <span key={s.n} className={cx("h-1.5 rounded-full", s.n === step ? "w-4 bg-accent" : s.n < step ? "w-1.5 bg-accent" : "w-1.5 bg-line")} />
          ))}
        </span>
        {/* 메뉴가 함께 있는 좁은 폭(640~699)에는 글자가 들어갈 자리가 없다 — 잘린 글자 대신 점 하나 */}
        <span className="hidden h-2 w-2 rounded-full bg-accent sm:max-[699px]:block" aria-hidden />
        <span className="font-semibold sm:max-[699px]:hidden">{cur.label}</span>
      </span>
    );
  }
  return (
    <ol className="flex items-center gap-1" aria-label="진행 단계">
      {STEPS.map((s, i) => {
        const state = s.n < step ? "done" : s.n === step ? "now" : "todo";
        return (
          <li key={s.n} className="flex items-center gap-1" aria-current={state === "now" ? "step" : undefined}>
            {i > 0 && <span className={cx("hidden h-px w-2 min-[420px]:block sm:w-4", s.n <= step ? "bg-accent" : "bg-line")} aria-hidden />}
            <span className={cx("grid h-6 w-6 place-items-center rounded-full text-[11px] font-bold tabular-nums",
              state === "now" ? "bg-accent text-onAccent" : state === "done" ? "bg-accentSoft text-accent" : "bg-chip text-ink3")}>
              {state === "done" ? "✓" : s.n}
            </span>
            <span className={cx("whitespace-nowrap text-xs", state === "now" ? "font-bold" : "text-ink3")}>{s.label}</span>
          </li>
        );
      })}
    </ol>
  );
}
