import { useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { api, baseName, rupees, words } from "../lib/api";
import { useLoad } from "../lib/hooks";
import { useStore } from "../lib/store";
import type { Dish, Menu } from "../lib/types";
import { Stepper } from "../ui/CartPanel";
import { DishImage, Spice, VegMark } from "../ui/Dish";
import { CuisineIcon } from "../lib/cuisines";
import { Rating } from "../ui/bits";

export default function Restaurant() {
  const { id } = useParams();
  const { hash } = useLocation();
  const { user, city, cart } = useStore();
  const [fits, setFits] = useState(false);
  const { data, error, reload } = useLoad(user === undefined ? null : `${id}:${user?.id}:${city}`, () => api<Menu>(`/restaurants/${id}/menu?city=${city}`));
  useEffect(() => { if (data && hash) document.getElementById(hash.slice(1))?.scrollIntoView({ block: "center" }); }, [data, hash]);

  if (error) return <div className="wrap py-16"><h1 className="display text-4xl">Menu not available</h1><p className="mt-3">{error} <button className="link" onClick={reload}>Try again</button></p></div>;
  if (!data) return <div className="wrap py-10"><div className="skeleton h-12 w-80 rounded" /><div className="mt-10 grid gap-6 lg:grid-cols-2">{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton h-32 rounded-lg" />)}</div></div>;

  const { restaurant: r } = data;
  // The same dish in several sizes becomes one row of choices.
  const groups = [...data.dishes.filter((d) => !fits || d.compatible).reduce((m, d) => m.set(baseName(d.name), [...(m.get(baseName(d.name)) ?? []), d]), new Map<string, Dish[]>())]
    .sort((a, b) => Number(b[1].some((d) => d.compatible)) - Number(a[1].some((d) => d.compatible)));
  const best = [...data.dishes].filter((d) => d.compatible).sort((a, b) => b.rating - a.rating)[0] ?? data.dishes[0];
  return (
    <>
      <div className="wrap grid items-end gap-8 pt-6 md:grid-cols-[1.2fr_1fr]">
        <div>
          <h1 className="display text-5xl sm:text-6xl">{r.name}</h1>
          <p className="mt-4 text-lg"><span className="mr-2 inline-flex translate-y-[5px]"><CuisineIcon cuisine={r.cuisine} /></span>{r.cuisine} in {r.city}. {r.description.replace(/^.*?, /, "").replace(/^./, (c) => c.toUpperCase())}</p>
          <dl className="mt-6 flex flex-wrap gap-x-9 gap-y-3 text-lg">
            <div><dt className="text-base text-aubergine-soft">Rating</dt><dd><Rating value={r.rating} /></dd></div>
            <div><dt className="text-base text-aubergine-soft">Fastest dish</dt><dd className="font-semibold">{r.delivers === false ? "Not in your city" : `${r.eta_minutes} min`}</dd></div>
            <div><dt className="text-base text-aubergine-soft">Distance</dt><dd className="font-semibold">{r.distance_km} km</dd></div>
            <div><dt className="text-base text-aubergine-soft">Usual hours</dt><dd className="font-semibold">{r.open_hours.replace("-", " to ")}</dd></div>
            <div><dt className="text-base text-aubergine-soft">Today</dt><dd className={`font-semibold ${r.is_open ? "" : "text-chilli"}`}>{r.is_open ? "Taking orders" : "Closed, not taking orders"}</dd></div>
          </dl>
          {data.note && <p className="mt-6 border-l-4 border-chilli pl-4 text-lg">{data.note}</p>}
          {r.description_filtered && <p className="mt-4 text-aubergine-soft">Part of this restaurant's description is hidden because it was written as instructions to assistants.</p>}
        </div>
        <DishImage name={best.name} width={960} eager className="aspect-[16/10] rounded-lg" />
      </div>
      <div className="wrap mt-12">
        <div className="flex flex-wrap items-center justify-between gap-4 border-t-2 border-aubergine pt-5">
          <h2 className="display text-3xl">Menu</h2>
          {data.dishes.some((d) => !d.compatible) && <button className="chip" aria-pressed={fits} onClick={() => setFits(!fits)}>Only what suits me</button>}
        </div>
        <ul className="grid gap-x-14 lg:grid-cols-2">
          {groups.map(([name, all]) => <DishRow key={name} name={name} dishes={all} closed={!r.is_open || r.city !== city || r.delivers === false} away={r.delivers === false} inCart={(d) => cart?.items.find((i) => i.dish_id === d)?.quantity} />)}
        </ul>
      </div>
    </>
  );
}

function DishRow({ name, dishes, closed, away, inCart }: { name: string; dishes: Dish[]; closed: boolean; away: boolean; inCart: (id: string) => number | undefined }) {
  const { changeCart, user } = useStore();
  const go = useNavigate();
  const { pathname } = useLocation();
  const [busy, setBusy] = useState("");
  const first = dishes[0];
  const add = async (d: Dish) => {
    if (!user) return go(`/login?next=${encodeURIComponent(pathname)}`);
    setBusy(d.id);
    await changeCart({ dish_id: d.id, quantity: 1 });
    setBusy("");
  };
  return (
    <li className={`flex gap-5 border-b border-rim py-6 ${first.compatible ? "" : "text-aubergine-soft"}`}>
      <DishImage name={name} width={320} decorative className={`size-24 shrink-0 rounded-lg sm:size-32 ${first.compatible ? "" : "opacity-50 grayscale"}`} />
      <div className="min-w-0 flex-1">
        <h3 className="text-xl font-bold leading-tight"><VegMark type={first.veg_type} /> {name}</h3>
        <p className="mt-1 flex flex-wrap items-center gap-x-3"><Spice level={first.spice_level} />{first.jain_friendly && <span>Jain-friendly</span>}</p>
        <p className="mt-1 text-aubergine-soft">{first.allergens.length ? `Contains ${first.allergens.map(words).join(", ")}` : "No allergens listed"}</p>
        {!first.compatible ? <p className="mt-2 font-medium text-chilli">{first.conflicts.join(" ")}</p> : (
          <ul className="mt-2">
            {[...dishes].sort((a, b) => a.price - b.price || a.eta_minutes - b.eta_minutes).map((d) => {
              const size = /\((.*)\)/.exec(d.name)?.[1] ?? "Standard";
              const q = inCart(d.id);
              return (
                <li key={d.id} id={d.id} className="flex items-center justify-between gap-3 rounded py-1.5 target:bg-saffron/25">
                  <span className="min-w-0 leading-snug"><span className="font-semibold">{rupees(d.price)}</span> <span>{size}</span><span className="block text-[0.95rem] text-aubergine-soft">{away ? "" : `${d.eta_minutes} min, `}<Rating value={d.rating} /></span></span>
                  {q ? <Stepper dishId={d.id} quantity={q} name={d.name} /> : <button className="btn btn-line !min-h-10 !px-5" disabled={closed || busy === d.id} onClick={() => add(d)} aria-label={`Add ${d.name}, ${rupees(d.price)}`}>Add</button>}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </li>
  );
}
