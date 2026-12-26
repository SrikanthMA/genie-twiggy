import { AnimatePresence, motion } from "framer-motion";
import { Search as SearchIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { CuisineIcon, INDIAN, TOP } from "../lib/cuisines";
import { useLoad } from "../lib/hooks";
import { useStore } from "../lib/store";
import type { Search } from "../lib/types";
import { CardSkeleton, RestaurantCard } from "../ui/RestaurantCard";

export default function Explore() {
  const { user, city, places } = useStore();
  // Only the kitchens this city really has, so a chip never leads to an empty page.
  const here = places?.cuisines_by_city?.[city];
  const has = (c: string) => !here || c === "" || (c === "Indian" ? INDIAN.some((k) => here.includes(k)) : here.includes(c));
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("query") ?? "");
  const get = (k: string) => params.get(k) ?? "";
  const set = (k: string, v: string) => setParams((p) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); return n; }, { replace: true });
  useEffect(() => { const t = setTimeout(() => text !== get("query") && set("query", text.trim()), 300); return () => clearTimeout(t); });

  const qs = new URLSearchParams(params);
  qs.set("city", city);
  const { data, error, reload } = useLoad(user === undefined ? null : `${user?.id}:${qs}`, () => api<Search>(`/restaurants?${qs}`));
  const pick = (k: string, label: string, options: [string, string][]) => (
    <label className="grid gap-1 text-[0.98rem]"><span className="text-aubergine-soft">{label}</span>
      <select className="field min-w-36 !py-1.5" value={get(k)} onChange={(e) => set(k, e.target.value)}>{options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>
  );
  return (
    <div className="wrap pt-6">
      <h1 className="display text-4xl sm:text-5xl">{get("cuisine") === "Indian" ? "Indian food" : get("cuisine") || "Restaurants"} in {city}</h1>
      <label className="relative mt-6 block max-w-2xl"><span className="sr-only">Search dishes or restaurants</span>
        <SearchIcon className="absolute left-3.5 top-1/2 size-5 -translate-y-1/2" aria-hidden />
        <input type="search" className="field !min-h-13 !pl-11 text-lg" placeholder="Search a dish or a restaurant" value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <div className="mt-5 flex gap-2 overflow-x-auto pb-2" role="group" aria-label="Cuisine">
        {["", ...TOP].filter(has).map((c) => {
          const on = get("cuisine") === c || (c === "Indian" && INDIAN.includes(get("cuisine")));
          return <button key={c} className="chip gap-2 !pl-1.5" aria-pressed={on} onClick={() => set("cuisine", c)}>{c ? <CuisineIcon cuisine={c} onDark={on} /> : <span className="w-1" />}{c || "All"}</button>;
        })}
      </div>
      <AnimatePresence initial={false}>
        {(get("cuisine") === "Indian" || INDIAN.includes(get("cuisine"))) && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
            <div className="flex gap-2 overflow-x-auto pb-2 pt-1" role="group" aria-label="Kind of Indian food">
              {["Indian", ...INDIAN].filter(has).map((c) => <button key={c} className="chip gap-2 !min-h-9 !pl-1.5 text-[0.98rem]" aria-pressed={get("cuisine") === c} onClick={() => set("cuisine", c)}><CuisineIcon cuisine={c} size="sm" onDark={get("cuisine") === c} />{c === "Indian" ? "All Indian" : c}</button>)}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      <div className="mt-4 flex items-end gap-x-3 gap-y-3 overflow-x-auto pb-2 md:flex-wrap md:gap-x-4 [&>*]:shrink-0">
        {pick("max_price", "Price per dish", [["", "Any price"], ["150", "Up to ₹150"], ["250", "Up to ₹250"], ["350", "Up to ₹350"], ["500", "Up to ₹500"]])}
        {pick("max_eta_minutes", "Delivery time", [["", "Any time"], ["25", "Up to 25 min"], ["35", "Up to 35 min"], ["50", "Up to 50 min"]])}
        {pick("min_rating", "Restaurant rating", [["", "Any rating"], ["3.5", "3.5 and up"], ["4", "4.0 and up"], ["4.5", "4.5 and up"]])}
        {pick("min_spice", "Spice", [["", "Any spice"], ["3", "Spicy"], ["4", "Very spicy"]])}
        {pick("sort_by", "Sort by", [["", "Recommended"], ["distance", "Nearest"], ["eta", "Fastest"], ["rating", "Rating"], ["price", "Price"]])}
        <button className="chip !min-h-[2.9rem]" aria-pressed={get("veg") === "true"} onClick={() => set("veg", get("veg") ? "" : "true")}>Veg only</button>
        <button className="chip !min-h-[2.9rem]" aria-pressed={get("open_only") === "false"} onClick={() => set("open_only", get("open_only") ? "" : "false")}>Include closed</button>
      </div>
      <p className="mt-7 text-aubergine-soft" aria-live="polite">{data ? `${data.count} ${data.count === 1 ? "restaurant" : "restaurants"}${data.excluded_for_safety ? `. ${data.excluded_for_safety} dishes left out for your diet or allergies` : ""}.` : "Looking around…"}</p>
      {data && data.count > 0 && data.note && <p className="mt-2 text-lg">{data.note}</p>}
      {error && <p className="mt-4 border-l-4 border-chilli pl-4">{error} <button className="link" onClick={reload}>Try again</button></p>}
      <div className="mt-6 grid gap-x-7 gap-y-11 sm:grid-cols-2 lg:grid-cols-3">
        <AnimatePresence mode="popLayout" initial={false}>
          {data ? data.restaurants.map((r) => <motion.div key={r.id} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}><RestaurantCard r={r} /></motion.div>) : !error && Array.from({ length: 6 }, (_, i) => <CardSkeleton key={i} />)}
        </AnimatePresence>
      </div>
      {data?.count === 0 && (
        <div className="max-w-xl pb-10"><p className="text-xl">{data.excluded_for_safety ? `Dishes matched, but none is safe for your profile. ${data.excluded_reasons[0] ?? ""}` : data.note}</p>
          <button className="btn btn-line mt-5" onClick={() => { setText(""); setParams({}); }}>Clear filters</button></div>
      )}
    </div>
  );
}
