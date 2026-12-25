import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError, api, rupees, words } from "../lib/api";
import { useStore } from "../lib/store";
import type { Dish, Places, Restaurant } from "../lib/types";
import { DishImage, Spice, VegMark } from "../ui/Dish";
import { Empty, Rating } from "../ui/bits";

type GroupDish = Omit<Dish, "compatible" | "conflicts" | "eta_minutes"> & { fits: boolean; why: string };
type View = {
  host: string; restaurant: Pick<Restaurant, "id" | "name" | "cuisine" | "rating" | "city">; total: number; dishes: GroupDish[];
  items: { dish_id: string; name: string; quantity: number; unit_price: number; added_by: Record<string, number> }[];
};
type Me = { name: string; diet: string; allergens: string[] };

const DIETS: [string, string][] = [["veg", "Vegetarian"], ["eggetarian", "Eggetarian"], ["jain", "Jain"], ["nonveg", "Everything"]];

// A guest's name, diet and allergies stay on this device, so a reload keeps them. Storage can be unavailable.
const remembered = (): Me => {
  try { return { name: "", diet: "nonveg", allergens: [], ...JSON.parse(localStorage.getItem("genie-guest") ?? "{}") }; } catch { return { name: "", diet: "nonveg", allergens: [] }; }
};

export default function Group() {
  const { code } = useParams();
  const { toast } = useStore();
  const [v, setV] = useState<View | null>(null);
  const [closed, setClosed] = useState("");
  const [me, setMe] = useState<Me>(remembered);
  const [tracked, setTracked] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const query = () => { const q = new URLSearchParams({ diet: me.diet }); me.allergens.forEach((a) => q.append("allergens", a)); return q.toString(); };

  useEffect(() => { void api<Places>("/cities").then((p) => setTracked(p.tracked_allergens), () => {}); }, []);
  useEffect(() => { try { localStorage.setItem("genie-guest", JSON.stringify(me)); } catch { /* private browsing */ } }, [me]);
  useEffect(() => {
    const load = () => api<View>(`/group/${code}?${query()}`).then(setV, (e: ApiError) => e.code === "GROUP_CLOSED" && setClosed(e.message));
    void load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, me.diet, me.allergens.join()]);

  if (closed) return <div className="wrap"><Empty title="This group order has closed">{closed}</Empty></div>;
  if (!v) return <div className="wrap py-10"><div className="skeleton h-12 w-80 rounded" /></div>;

  const flip = (a: string) => setMe({ ...me, allergens: me.allergens.includes(a) ? me.allergens.filter((x) => x !== a) : [...me.allergens, a] });
  const add = async (d: GroupDish) => {
    if (!me.name.trim()) { document.getElementById("guest")?.focus(); return toast("Add your name first, so everyone knows whose dish it is.", true); }
    setBusy(d.id);
    try {
      setV(await api<View>(`/group/${code}/items`, { body: { guest_name: me.name.trim(), dish_id: d.id, quantity: 1, diet: me.diet, allergens: me.allergens } }));
      toast(`Added ${d.name} for you.`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy("");
  };
  const dishes = [...v.dishes].sort((a, b) => Number(b.fits) - Number(a.fits));

  return (
    <div className="wrap grid gap-x-14 gap-y-10 pt-6 lg:grid-cols-[1.6fr_1fr]">
      <div>
        <h1 className="display text-5xl">{v.host}'s group order</h1>
        <p className="mt-3 text-lg">Pick what you want from {v.restaurant.name} (<Rating value={v.restaurant.rating} />). {v.host} reviews the cart and places the order.</p>

        <section className="mt-6 grid gap-4 rounded-lg bg-steel p-5" aria-labelledby="you">
          <h2 id="you" className="text-xl font-bold">About you</h2>
          <label className="grid max-w-xs gap-1.5">Your name<input id="guest" className="field" value={me.name} maxLength={40} onChange={(e) => setMe({ ...me, name: e.target.value })} autoComplete="given-name" /></label>
          <fieldset><legend className="mb-2">What you eat</legend>
            <div className="flex flex-wrap gap-2.5" role="radiogroup">{DIETS.map(([d, t]) => <button key={d} role="radio" aria-checked={me.diet === d} className="chip" onClick={() => setMe({ ...me, diet: d })}>{t}</button>)}</div>
          </fieldset>
          <fieldset><legend className="mb-2">Your allergies</legend>
            <div className="flex flex-wrap gap-2.5">{tracked.map((a) => <button key={a} className="chip capitalize" aria-pressed={me.allergens.includes(a)} onClick={() => flip(a)}>{words(a)}</button>)}</div>
          </fieldset>
          <p className="text-aubergine-soft">Your dishes are checked against what you choose here. {v.host}'s own dishes follow {v.host}'s profile.</p>
        </section>

        <ul className="mt-6">
          {dishes.map((d) => (
            <li key={d.id} className={`flex items-center gap-4 border-t border-rim py-4 ${d.fits ? "" : "opacity-60"}`}><DishImage name={d.name} width={320} decorative className="size-20 shrink-0 rounded-lg" />
              <div className="min-w-0 flex-1"><p className="text-lg font-bold leading-tight"><VegMark type={d.veg_type} /> {d.name}</p><p className="flex flex-wrap items-center gap-x-3"><span className="font-semibold">{rupees(d.price)}</span><Spice level={d.spice_level} /></p>
                <p className="text-aubergine-soft">{d.allergens.length ? `Contains ${d.allergens.map(words).join(", ")}` : "No allergens listed"}</p>
                {!d.fits && <p className="text-chilli">{d.why}</p>}</div>
              <button className="btn btn-line" disabled={busy === d.id || !d.fits} onClick={() => add(d)} aria-label={`Add ${d.name}`}>Add</button></li>
          ))}
        </ul>
      </div>
      <aside className="self-start rounded-lg bg-steel p-6 lg:sticky lg:top-24" aria-live="polite">
        <h2 className="display text-2xl">Together so far</h2>
        <ul className="mt-3">{v.items.map((i) => <li key={i.dish_id} className="border-t border-rim py-2.5"><p className="flex justify-between gap-3"><span>{i.quantity} × {i.name}</span><span className="tabular-nums">{rupees(i.unit_price * i.quantity)}</span></p><p className="text-aubergine-soft">For {Object.entries(i.added_by).map(([n, q]) => `${n || v.host} (${q})`).join(", ") || v.host}</p></li>)}</ul>
        <p className="flex justify-between border-t-2 border-aubergine pt-3 text-xl font-bold"><span>Total</span><span>{rupees(v.total)}</span></p>
      </aside>
    </div>
  );
}
