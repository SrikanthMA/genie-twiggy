import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { baseName, rupees } from "../lib/api";
import type { Hit } from "../lib/types";
import { CuisineIcon } from "../lib/cuisines";
import { Rating } from "./bits";
import { DishImage, VegMark } from "./Dish";

/** The card leads with a dish the restaurant really sells. Hover or focus walks through its best three. */
export function RestaurantCard({ r, lead = false, eager = false, reveal }: { r: Hit; lead?: boolean; eager?: boolean; reveal?: number }) {
  const dishes = r.dishes.filter((d, i, all) => all.findIndex((x) => baseName(x.name) === baseName(d.name)) === i);
  const [active, setActive] = useState(false);
  const [i, setI] = useState(0);
  useEffect(() => {
    if (!active || dishes.length < 2) return;
    const next = setInterval(() => setI((n) => (n + 1) % dishes.length), 1500);
    return () => clearInterval(next);
  }, [active, dishes.length]);
  const shown = dishes[i] ?? r.dishes[0];

  return (
    <motion.article className={`group relative flex flex-col ${lead ? "sm:col-span-2 lg:row-span-2" : ""}`}
      onPointerEnter={(e) => e.pointerType === "mouse" && setActive(true)} onPointerLeave={() => { setActive(false); setI(0); }}
      onFocus={() => setActive(true)} onBlur={() => { setActive(false); setI(0); }} whileTap={{ scale: 0.99 }}
      {...(reveal === undefined ? {} : {
        // On the home page the cards rise into place as they scroll into view, a few at a time
        initial: { opacity: 0, y: 36 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true, margin: "-60px" },
        transition: { duration: 0.7, ease: [0.2, 0.8, 0.2, 1], delay: (reveal % 4) * 0.09 },
      })}>
      <div className={`relative overflow-hidden rounded-lg transition-shadow duration-300 group-hover:shadow-lift ${lead ? "aspect-[4/3] lg:aspect-auto lg:flex-1" : "aspect-[4/3]"} ${r.is_open ? "" : "grayscale"}`}>
        <AnimatePresence initial={false}>
          <motion.div key={shown.id} className="absolute inset-0" initial={{ opacity: 0, scale: 1.05 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.55, ease: [0.2, 0.8, 0.2, 1] }}>
            <DishImage name={shown.name} width={lead ? 960 : 640} eager={eager} className="size-full" decorative />
          </motion.div>
        </AnimatePresence>
        <div className="absolute inset-x-0 bottom-0 flex items-end justify-between gap-3 bg-gradient-to-t from-aubergine/90 via-aubergine/45 to-transparent px-4 pb-3 pt-10 text-steel">
          <p className={`min-w-0 leading-snug ${lead ? "text-lg" : ""}`}>
            <span className="flex items-center gap-1.5 font-semibold"><VegMark type={shown.veg_type} /><span className="truncate">{baseName(shown.name)}</span></span>
            <span className="text-steel/85">{rupees(shown.price)}</span>
          </p>
          {dishes.length > 1 && <span className="flex gap-1 pb-1.5" aria-hidden>{dishes.map((d, n) => <span key={d.id} className={`h-1 rounded-full transition-all duration-300 ${n === i ? "w-4 bg-saffron" : "w-1.5 bg-steel/60"}`} />)}</span>}
        </div>
        {!r.is_open && <p className="absolute left-3 top-3 rounded bg-aubergine px-2.5 py-1 font-semibold text-steel">Closed today</p>}
      </div>

      <div className="mt-3 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className={`display ${lead ? "text-3xl sm:text-4xl" : "text-[1.45rem]"}`}>
            <Link to={`/restaurant/${r.id}`} className="after:absolute after:inset-0 after:rounded-lg focus-visible:outline-none focus-visible:after:outline-3 focus-visible:after:outline-offset-4 focus-visible:after:outline-saffron-deep">{r.name}</Link>
          </h3>
          <p className="mt-1 flex items-center gap-2 text-aubergine-soft"><CuisineIcon cuisine={r.cuisine} size="sm" />{r.cuisine}, from {rupees(r.price_from)}</p>
        </div>
        <div className="shrink-0 text-right leading-tight">
          {r.delivers === false ? <p className="font-semibold">Not in your city</p> : <p className={`font-semibold tabular-nums ${lead ? "text-2xl" : "text-lg"}`}>{r.eta_minutes} min</p>}
          <p className="mt-0.5"><Rating value={r.rating} /></p>
        </div>
      </div>
      {lead && <p className="mt-2 max-w-prose text-aubergine-soft">Order the {baseName(r.dishes[0].name)}. It is their best-rated dish that suits you, at {r.dishes[0].rating.toFixed(1)}.</p>}
    </motion.article>
  );
}

export function CardSkeleton({ lead = false }: { lead?: boolean }) {
  return (
    <div className={lead ? "flex flex-col sm:col-span-2 lg:row-span-2" : ""} aria-hidden>
      <div className={`skeleton rounded-lg ${lead ? "aspect-[4/3] lg:aspect-auto lg:flex-1" : "aspect-[4/3]"}`} />
      <div className="skeleton mt-3 h-6 w-3/5 rounded" /><div className="skeleton mt-2 h-4 w-2/5 rounded" />
    </div>
  );
}
