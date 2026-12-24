import { useState } from "react";
import { baseName } from "../lib/api";
import photos from "../lib/photos.json";

export type Photo = { file: string; by: string; licence: string };
export const PHOTOS = photos as Record<string, Photo>;
/** Set VITE_PHOTO_BASE=/photos after running scripts/fetch_photos.py to serve the photos yourself. */
const LOCAL = import.meta.env.VITE_PHOTO_BASE as string | undefined;

export function photoUrl(dish: string, width: 320 | 640 | 960): string | null {
  const p = PHOTOS[baseName(dish)];
  if (!p) return null;
  if (LOCAL) return `${LOCAL}/${baseName(dish).toLowerCase().replaceAll(" ", "-")}.jpg`;
  return `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(p.file)}?width=${width}`;
}

/** A photo of the dish, over a drawing of it that shows while loading and stays if the photo can't load. */
export function DishImage({ name, width = 640, className = "", eager = false, decorative = false }: {
  name: string; width?: 320 | 640 | 960; className?: string; eager?: boolean; decorative?: boolean;
}) {
  const url = photoUrl(name, width);
  const [state, setState] = useState<"wait" | "ok" | "fail">("wait");
  return (
    <div className={`relative overflow-hidden bg-[#d5ddc8] ${className}`}>
      <DishArt name={name} />
      {url && state !== "fail" && (
        <img
          key={url} src={url} alt={decorative ? "" : baseName(name)} loading={eager ? "eager" : "lazy"} decoding="async" referrerPolicy="no-referrer"
          onLoad={() => setState("ok")} onError={() => setState("fail")}
          className={`absolute inset-0 size-full object-cover saturate-[1.08] contrast-[1.04] transition-opacity duration-500 ${state === "ok" ? "opacity-100" : "opacity-0"}`}
        />
      )}
    </div>
  );
}

type Kind = "rice" | "curry" | "fold" | "rounds" | "bread" | "strands" | "mix" | "pieces" | "roll" | "slab" | "thali";
const ART: [RegExp, Kind, string, string, string][] = [
  [/thali/i, "thali", "#e9b44c", "#a5432b", "#6f8f3f"],
  [/dosa/i, "fold", "#d99a45", "#a8632a", "#f3e3bf"],
  [/biryani|rice|khichdi|upma/i, "rice", "#eac46a", "#b4532a", "#5f7f36"],
  [/noodles/i, "strands", "#dca24b", "#a8432b", "#5f7f36"],
  [/idli|vada$|jamun|rasmalai|pani puri/i, "rounds", "#efe2c4", "#c98d4c", "#c8743a"],
  [/vada pav|dabeli/i, "slab", "#d79a4c", "#a5552b", "#6f8f3f"],
  [/paratha|bhature|pav bhaji/i, "bread", "#dcae67", "#b5672f", "#b7472a"],
  [/roll/i, "roll", "#dfb374", "#a75b2e", "#6f8f3f"],
  [/brownie|chikki/i, "slab", "#7a4526", "#4b2716", "#d9a866"],
  [/salad|bowl|chaat|bhel|custard/i, "mix", "#c9c36a", "#6f8f3f", "#c5533a"],
  [/fry|manchurian|kung pao|chilli paneer/i, "pieces", "#b5532a", "#7f3119", "#6f8f3f"],
  [/./, "curry", "#c65f2b", "#8f3a1c", "#f1dfbd"],
];

/** Small deterministic generator, so a dish always looks the same. */
function seeded(text: string) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => { h = Math.imul(h ^ (h >>> 15), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return ((h ^= h >>> 16) >>> 0) / 4294967296; };
}

export function DishArt({ name }: { name: string }) {
  const base = baseName(name);
  const [, kind, a, b, c] = ART.find(([rx]) => rx.test(base))!;
  const r = seeded(base);
  const at = (max: number) => { const t = r() * Math.PI * 2, d = Math.sqrt(r()) * max; return [100 + Math.cos(t) * d, 100 + Math.sin(t) * d] as const; };
  const many = (n: number, max: number, f: (x: number, y: number, i: number) => React.ReactNode) => Array.from({ length: n }, (_, i) => { const [x, y] = at(max); return f(x, y, i); });
  return (
    <svg viewBox="20 20 160 160" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full" aria-hidden>
      <rect x="-60" y="-60" width="320" height="320" fill="#d3dbc5" />
      <ellipse cx="104" cy="108" rx="74" ry="72" fill="#2a1230" opacity=".16" />
      <circle cx="100" cy="100" r="72" fill="#fbfcf8" /><circle cx="100" cy="100" r="58" fill="#e9eee0" />
      {kind === "curry" && <><circle cx="100" cy="100" r="54" fill={a} /><circle cx="100" cy="100" r="54" fill="none" stroke={b} strokeWidth="4" opacity=".55" />
        {many(9, 36, (x, y, i) => <rect key={i} x={x - 9} y={y - 8} width="18" height="16" rx="5" fill={/paneer/i.test(base) ? "#f6ead0" : b} transform={`rotate(${r() * 90} ${x} ${y})`} />)}
        <path d="M70 92q14-18 32 0t30-4" stroke={c} strokeWidth="4" fill="none" strokeLinecap="round" opacity=".85" /></>}
      {kind === "rice" && <>{many(210, 50, (x, y, i) => <ellipse key={i} cx={x} cy={y} rx="5" ry="1.7" fill={i % 7 === 0 ? b : i % 3 ? a : "#fbf1d6"} transform={`rotate(${r() * 180} ${x} ${y})`} />)}
        {many(7, 34, (x, y, i) => <circle key={i} cx={x} cy={y} r={i % 2 ? 5 : 8} fill={i % 2 ? c : b} />)}</>}
      {kind === "strands" && <>{many(46, 40, (x, y, i) => <path key={i} d={`M${x - 22} ${y}q11 ${-16 + r() * 32} 22 0t22 0`} stroke={i % 4 ? a : "#efc77c"} strokeWidth="2.6" fill="none" strokeLinecap="round" transform={`rotate(${r() * 180} ${x} ${y})`} />)}
        {many(10, 36, (x, y, i) => <rect key={i} x={x} y={y} width="13" height="4" rx="2" fill={i % 2 ? b : c} transform={`rotate(${r() * 180} ${x} ${y})`} />)}</>}
      {kind === "fold" && <><path d="M46 122 126 54q24 20 24 48-46 34-104 20z" fill={a} /><path d="M46 122 126 54q8 6 13 15L64 124z" fill={b} opacity=".35" /><circle cx="72" cy="74" r="14" fill={c} /><circle cx="132" cy="134" r="13" fill="#b7552b" /></>}
      {kind === "rounds" && [0, 1, 2, 3].map((i) => { const x = 100 + Math.cos(i * 1.57 + 0.6) * 25, y = 100 + Math.sin(i * 1.57 + 0.6) * 25; return <g key={i}><circle cx={x} cy={y + 3} r="20" fill="#2a1230" opacity=".12" /><circle cx={x} cy={y} r="20" fill={/jamun/i.test(base) ? "#7d3f1e" : /puri|vada/i.test(base) ? b : a} /><circle cx={x - 5} cy={y - 6} r="6" fill="#fff" opacity=".28" />{/vada/i.test(base) && <circle cx={x} cy={y} r="6" fill="#e9eee0" />}</g>; })}
      {kind === "bread" && <><circle cx="86" cy="92" r="38" fill={a} />{many(14, 30, (x, y, i) => <circle key={i} cx={x - 14} cy={y - 8} r={2 + r() * 4} fill={b} opacity=".55" />)}<circle cx="132" cy="122" r="22" fill="#fbfcf8" /><circle cx="132" cy="122" r="18" fill={c} /></>}
      {kind === "roll" && [0, 1].map((i) => <g key={i} transform={`rotate(-32 100 100) translate(0 ${i * 34 - 17})`}><rect x="52" y="86" width="96" height="28" rx="14" fill={a} /><ellipse cx="146" cy="100" rx="8" ry="13" fill={b} /><circle cx="146" cy="97" r="3.5" fill={c} /></g>)}
      {kind === "slab" && [0, 1, 2].map((i) => <g key={i} transform={`rotate(${i * 18 - 20} 100 100)`}><rect x={62 + i * 12} y={62 + i * 22} width="54" height="30" rx="6" fill={i % 2 ? b : a} /><rect x={66 + i * 12} y={66 + i * 22} width="46" height="6" rx="3" fill={c} opacity=".7" /></g>)}
      {kind === "mix" && many(70, 48, (x, y, i) => <circle key={i} cx={x} cy={y} r={3 + r() * 5} fill={[a, b, c, "#f3ead0"][i % 4]} />)}
      {kind === "pieces" && <>{many(18, 42, (x, y, i) => <rect key={i} x={x - 11} y={y - 9} width="22" height="18" rx="7" fill={i % 3 ? a : b} transform={`rotate(${r() * 90} ${x} ${y})`} />)}{many(9, 42, (x, y, i) => <path key={i} d={`M${x} ${y}l9 4`} stroke={c} strokeWidth="4" strokeLinecap="round" />)}</>}
      {kind === "thali" && <><circle cx="100" cy="100" r="16" fill="#fdf6e2" />{[a, b, c, "#f4ead2", "#8c3b22", "#d8a03c"].map((f, i) => <g key={i}><circle cx={100 + Math.cos(i * 1.047) * 36} cy={100 + Math.sin(i * 1.047) * 36} r="15" fill="#fbfcf8" /><circle cx={100 + Math.cos(i * 1.047) * 36} cy={100 + Math.sin(i * 1.047) * 36} r="12" fill={f} /></g>)}</>}
    </svg>
  );
}

/** The green, brown and yellow marks printed on food in India. */
export function VegMark({ type }: { type: "veg" | "egg" | "nonveg" }) {
  const [colour, label] = { veg: ["#2f7a2b", "Vegetarian"], egg: ["#c98a00", "Contains egg"], nonveg: ["#8c2f1b", "Non-vegetarian"] }[type];
  return (
    <svg viewBox="0 0 16 16" className="inline-block size-[1.05em] shrink-0 align-[-0.12em]" role="img" aria-label={label}>
      <rect x="1" y="1" width="14" height="14" rx="1.5" fill="#fff" stroke={colour} strokeWidth="1.6" />
      {type === "nonveg" ? <path d="M8 4.2 12 11.5H4z" fill={colour} /> : <circle cx="8" cy="8" r="3.6" fill={colour} />}
    </svg>
  );
}

export function Spice({ level }: { level: number }) {
  if (level === 0) return <span className="text-aubergine-soft">No heat</span>;
  return (
    <span className="inline-flex items-center gap-[3px]" role="img" aria-label={`Spice ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => <span key={i} className={`h-2.5 w-[5px] rounded-full ${i <= level ? "bg-chilli" : "bg-rim"}`} />)}
    </span>
  );
}
