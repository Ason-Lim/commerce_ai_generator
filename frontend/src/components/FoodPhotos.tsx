import type { FoodPhotosBlock } from "../types/blocks";

const FILES = import.meta.glob<string>("../assets/food/{,cheese/,mushroom/,vegetable/}*.jpg", { eager: true, import: "default" });
/** "mushroom/king-oyster"처럼 폴더를 적은 이름은 그대로, "/lettuce"는 폴더 없는 사진, 아무것도 없으면 치즈 사진이다 */
const src = (photo: string) => FILES[`../assets/food/${photo.startsWith("/") ? photo.slice(1) : photo.includes("/") ? photo : `cheese/${photo}`}.jpg`] ?? null;

/** 2026-12-25: 답에 나온 치즈·버섯의 사진 — 한 장이면 크게, 여러 장이면 세 칸(두 장이면 두 칸)으로. 파일이 없으면 그 칸은 빼고, 찍은 사람과 사용 조건은 아래에 모아 적는다 */
export function FoodPhotos({ block }: { block: FoodPhotosBlock }) {
  const items = block.data.items.filter(i => src(i.photo));
  if (!items.length) return null;
  const one = items.length === 1;
  const shot = items.filter(i => !i.ai);
  const drawn = items.length > shot.length;
  return (
    <figure className="my-3">
      <ul className={`grid gap-2 ${one ? "max-w-sm grid-cols-1" : items.length === 2 ? "max-w-lg grid-cols-2" : "max-w-2xl grid-cols-3"}`}>
        {items.map(i => (
          <li key={i.photo} className="relative overflow-hidden rounded-2xl border border-line bg-surface">
            <img src={src(i.photo)!} alt={i.ai ? `${i.name}, AI로 만든 그림` : `${i.name} 사진`} loading="lazy" className="aspect-[3/2] w-full bg-chip object-cover" />
            {i.ai && <span className="absolute left-2 top-2 rounded-full bg-black/65 px-2 py-0.5 text-[11px] font-medium text-white">AI로 만든 그림</span>}
            <p className="px-2.5 py-1.5 text-[13px] font-medium leading-snug text-ink2">{i.name}</p>
          </li>
        ))}
      </ul>
      <figcaption className="mt-1.5 text-[11px] leading-relaxed text-ink3">
        {shot.length > 0 && <>사진(자르고 줄임):{" "}</>}
        {shot.map((i, n) => (
          <span key={i.photo}>
            {n > 0 && ", "}
            <a href={i.url} target="_blank" rel="noopener noreferrer" className="underline">{one ? i.by : `${i.name} ${i.by}`}</a>{" "}
            {i.license_url ? <a href={i.license_url} target="_blank" rel="noopener noreferrer" className="underline">{i.license}</a> : i.license === "Public domain" ? "퍼블릭 도메인" : i.license}
          </span>
        ))}
        {drawn && <span className="block">AI로 만든 그림은 요리의 느낌을 보여 주는 예시예요. 실제 버섯과 모양이 다를 수 있어요.</span>}
      </figcaption>
    </figure>
  );
}
