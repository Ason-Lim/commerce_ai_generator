import { useState } from "react";
import type { DishImageBlock } from "../types/blocks";

/** 2026-11-28: 김치 담그기 답 위의 요리 사진 — 못 불러오면 조용히 숨긴다 */
export function DishImage({ block }: { block: DishImageBlock }) {
  const [failed, setFailed] = useState(false);
  const { src, alt, kind, caption } = block.data;
  if (!src || failed) return null;
  return (
    <figure className="my-3 overflow-hidden rounded-2xl border border-line bg-surface">
      <img src={src} alt={alt} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)}
        className="h-48 w-full bg-chip object-cover sm:h-64" />
      {caption && (
        <figcaption className={kind === "ai" ? "px-3 py-2 text-[11px] font-medium text-warn" : "px-3 py-2 text-[11px] text-ink3"}>
          {caption}
        </figcaption>
      )}
    </figure>
  );
}
