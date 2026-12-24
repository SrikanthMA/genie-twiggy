import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError, api, rupees, words } from "../lib/api";
import { useStore } from "../lib/store";
import type { Dish, Restaurant } from "../lib/types";
import { DishImage, Spice, VegMark } from "../ui/Dish";
import { Empty, Rating } from "../ui/bits";

type View = {
  host: string; restaurant: Pick<Restaurant, "id" | "name" | "cuisine" | "rating" | "city">; total: number; dishes: Dish[];
  items: { dish_id: string; name: string; quantity: number; unit_price: number; added_by: Record<string, number> }[];
};

export default function Group() {
  const { code } = useParams();
  const { toast } = useStore();
  const [v, setV] = useState<View | null>(null);
  const [closed, setClosed] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState("");
  useEffect(() => {
    const load = () => api<View>(`/group/${code}`).then(setV, (e: ApiError) => e.code === "GROUP_CLOSED" && setClosed(e.message));
    void load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [code]);
  if (closed) return <div className="wrap"><Empty title="This group order has closed">{closed}</Empty></div>;
  if (!v) return <div className="wrap py-10"><div className="skeleton h-12 w-80 rounded" /></div>;
  const add = async (d: Dish) => {
    if (!name.trim()) { document.getElementById("guest")?.focus(); return toast("Add your name first, so everyone knows whose dish it is.", true); }
    setBusy(d.id);
    try { setV(await api<View>(`/group/${code}/items`, { body: { guest_name: name.trim(), dish_id: d.id, quantity: 1 } })); toast(`Added ${d.name}.`); } catch (e) { toast((e as Error).message, true); }
    setBusy("");
  };
  return (
    <div className="wrap grid gap-x-14 gap-y-10 pt-6 lg:grid-cols-[1.6fr_1fr]">
      <div>
        <h1 className="display text-5xl">{v.host}'s group order</h1>
        <p className="mt-3 text-lg">Pick what you want from {v.restaurant.name} (<Rating value={v.restaurant.rating} />). {v.host} reviews the cart and places the order.</p>
        <label className="mt-6 grid max-w-xs gap-1.5">Your name<input id="guest" className="field" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} autoComplete="given-name" /></label>
        <ul className="mt-6">
          {v.dishes.map((d) => (
            <li key={d.id} className="flex items-center gap-4 border-t border-rim py-4"><DishImage name={d.name} width={320} decorative className="size-20 shrink-0 rounded-lg" />
              <div className="min-w-0 flex-1"><p className="text-lg font-bold leading-tight"><VegMark type={d.veg_type} /> {d.name}</p><p className="flex flex-wrap items-center gap-x-3"><span className="font-semibold">{rupees(d.price)}</span><Spice level={d.spice_level} /></p><p className="text-aubergine-soft">{d.allergens.length ? `Contains ${d.allergens.map(words).join(", ")}` : "No allergens listed"}</p></div>
              <button className="btn btn-line" disabled={busy === d.id} onClick={() => add(d)} aria-label={`Add ${d.name}`}>Add</button></li>
          ))}
        </ul>
      </div>
      <aside className="self-start rounded-lg bg-steel p-6 lg:sticky lg:top-24" aria-live="polite">
        <h2 className="display text-2xl">Together so far</h2>
        <ul className="mt-3">{v.items.map((i) => <li key={i.dish_id} className="border-t border-rim py-2.5"><p className="flex justify-between gap-3"><span>{i.quantity} × {i.name}</span><span className="tabular-nums">{rupees(i.unit_price * i.quantity)}</span></p><p className="text-aubergine-soft">{Object.entries(i.added_by).map(([n, q]) => `${n || v.host} ${q}`).join(", ") || v.host}</p></li>)}</ul>
        <p className="flex justify-between border-t-2 border-aubergine pt-3 text-xl font-bold"><span>Total</span><span>{rupees(v.total)}</span></p>
      </aside>
    </div>
  );
}
