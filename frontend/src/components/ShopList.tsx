import { useContext, useState } from "react";
import { Copy } from "lucide-react";
import type { ShopListBlock, ShopListItem } from "../types/blocks";
import { cx } from "../lib/format";
import { useListTicks } from "../state/shelf";
import { useChatActions } from "./ChatActions";
import { LatestAnswer } from "./ChipsRow";

/** 장보기 체크리스트 (2026-12-30) — 파는 자리별 묶음. 누르면 산 것으로 표시되고, 목록을 말로 고쳐도 표시는 이어진다. 지난 목록은 접어 둔다. */
export function ShopList({ block }: { block: ShopListBlock }) {
  const { title, sections } = block.data;
  const { send, busy, sessionId } = useChatActions();
  const latest = useContext(LatestAnswer);
  const [ticks, setTick] = useListTicks(sessionId);
  const [msg, setMsg] = useState("");
  const isOn = (it: ShopListItem) => ticks[it.name] ?? it.have;
  const all = sections.flatMap((s) => s.items);
  const done = all.filter(isOn).length;

  async function copy() {
    const text = [title, ...sections.flatMap((s) => {
      const left = s.items.filter((it) => !isOn(it));
      return left.length ? ["", `[${s.name}]`, ...left.map((it) => `- ${it.name}${it.amount ? ` ${it.amount}` : ""}`)] : [];
    })].join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setMsg("남은 것만 복사했어요");
    } catch {
      setMsg("복사하지 못했어요. 화면을 길게 눌러 복사해 주세요");
    }
  }

  const body = (
    <div className="md:columns-2 md:gap-8">
      {sections.map((s) => (
        <div key={s.name} role="group" aria-label={s.name} className={cx("pt-4", s.items.length <= 8 && "break-inside-avoid")}>
          <h4 className="break-after-avoid text-[13px] font-semibold text-ink2">{s.name}</h4>
          <ul className="mt-1 divide-y divide-line">
            {s.items.map((it) => (
              <li key={it.name} className="flex break-inside-avoid items-center gap-2">
                <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3 py-1.5">
                  <input type="checkbox" checked={isOn(it)} onChange={(e) => setTick(it.name, e.target.checked)}
                    className="h-5 w-5 shrink-0 accent-accent" />
                  <span className="min-w-0">
                    <span className={cx("text-[15.5px]", isOn(it) ? "text-ink3 line-through" : "font-semibold")}>{it.name}</span>
                    {it.amount && <span className={cx("ml-1.5 text-[14.5px]", isOn(it) ? "text-ink3" : "text-ink2")}>{it.amount}</span>}
                    {it.fresh_in && <span className="ml-1.5 rounded-md bg-accentSoft px-1.5 py-px text-[11.5px] font-semibold text-accent">새로 넣음</span>}
                    {it.fresh && !isOn(it) && <span className="ml-1.5 rounded-md bg-warnSoft px-1.5 py-px text-[11.5px] text-warn">전날·당일</span>}
                    {it.use.length > 0 && <span className="block truncate text-xs text-ink3">{it.use.join(", ")}</span>}
                  </span>
                </label>
                <button type="button" disabled={busy} aria-label={`${it.name} 상품 보기`} onClick={() => send({ message: `${it.find} 찾아줘` }, `${it.find} 찾아줘`)}
                  className="min-h-9 shrink-0 px-1.5 text-[13px] font-semibold text-accent hover:underline disabled:opacity-40">
                  상품 보기
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );

  if (!latest) {
    return (
      <details className="my-3 rounded-2xl border border-line bg-surface px-4 py-3">
        <summary className="cursor-pointer text-sm text-ink2">{title} (이전 목록)</summary>
        {body}
      </details>
    );
  }
  return (
    <section aria-label={title} className="my-3 rounded-2xl border border-line bg-surface px-4 py-4">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h3 className="text-base font-bold">{title}</h3>
        <span className="text-[13px] text-ink2" role="status">{all.length}가지 중 {done}가지 챙김</span>
        <button type="button" onClick={copy} className="chip-btn ml-auto gap-1.5 px-3 py-1 text-[13px]">
          <Copy size={13} aria-hidden />목록 복사
        </button>
      </header>
      {msg && <p role="status" className="mt-1 text-[13px] text-ink2">{msg}</p>}
      {body}
    </section>
  );
}
