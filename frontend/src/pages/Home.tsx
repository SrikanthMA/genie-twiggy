import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, baseName, rupees } from "../lib/api";
import { useLoad } from "../lib/hooks";
import { useStore } from "../lib/store";
import type { Dish, Search, Usual } from "../lib/types";
import { DishImage, VegMark } from "../ui/Dish";
import { Dabba } from "../ui/Dabba";
import { CardSkeleton, RestaurantCard } from "../ui/RestaurantCard";

const ease = [0.2, 0.8, 0.2, 1] as const;
const HEADLINE = "Say what you feel like eating".split(" ");
/** Rises into place when it scrolls into view, once. */
const onView = (delay = 0) => ({ initial: { opacity: 0, y: 28 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true, margin: "-60px" }, transition: { duration: 0.7, ease, delay } });

const ASKS = [
  "something spicy and vegetarian under ₹300, no peanuts",
  "bhai kuch teekha chahiye, 300 se kam",
  "ನನಗೆ ಮಸಾಲ ದೋಸೆ ಬೇಕು, 350 ರೂಪಾಯಿ ಒಳಗೆ",
  "मुझे चिकन बिरयानी चाहिए, दो लोगों के लिए",
  "a light Jain lunch in 40 minutes",
];

export default function Home() {
  const { user, city } = useStore();
  const go = useNavigate();
  const [text, setText] = useState("");
  const [n, setN] = useState(0);
  useEffect(() => { const t = setInterval(() => setN((x) => (x + 1) % ASKS.length), 3600); return () => clearInterval(t); }, []);
  const key = user === undefined ? null : `${user?.id ?? ""}:${city}:${user?.diet}:${user?.allergens}`;
  const near = useLoad(key, () => api<Search>(`/restaurants?city=${city}&limit=9`));
  const now = useLoad(key, () => api<{ meal: string; dishes: { dish: Dish; restaurant_id: string; restaurant_name: string }[]; usuals: Usual[] }>(`/suggestions?city=${city}`));
  const ask = (q: string) => go(`/genie?q=${encodeURIComponent(q)}`);
  const submit = (e: FormEvent) => { e.preventDefault(); ask(text.trim() || ASKS[n]); };

  return (
    <>
      <section className="wrap grid items-center gap-x-14 gap-y-10 pb-16 pt-8 lg:grid-cols-[1.08fr_1fr] lg:pb-24 lg:pt-10">
        <div>
          {/* Each word of the headline rises out of its own line, one after another */}
          <h1 className="display text-[clamp(2.9rem,6.6vw,5.6rem)]" aria-label={HEADLINE.join(" ")}>
            {HEADLINE.map((w, i) => (
              <span key={i} aria-hidden className="inline-block overflow-hidden pb-[0.12em] align-bottom">
                <motion.span className="inline-block" initial={{ y: "110%" }} animate={{ y: 0 }} transition={{ duration: 0.8, ease, delay: 0.1 + i * 0.08 }}>{w}</motion.span>
                {i < HEADLINE.length - 1 && "\u00a0"}
              </span>
            ))}
          </h1>
          <motion.p initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, ease, delay: 0.65 }} className="mt-5 max-w-[34rem] text-xl leading-relaxed">Genie finds the dish, checks it against your diet and allergies, and orders only when you say yes.</motion.p>
          <motion.form initial={{ opacity: 0, y: 20, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.7, ease, delay: 0.85 }} onSubmit={submit} className="mt-8 flex max-w-[38rem] items-center gap-2 rounded-lg border-2 border-aubergine bg-steel p-2 transition-shadow focus-within:shadow-[0_0_0_4px_rgb(240_162_2/0.55)]">
            <div className="relative min-w-0 flex-1">
              <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500} aria-label="Tell Genie what you feel like eating" className="relative z-10 h-12 w-full bg-transparent px-3 text-lg outline-none" />
              {!text && (
                <span className="pointer-events-none absolute inset-0 flex items-center overflow-hidden px-3 text-lg text-aubergine-soft" aria-hidden>
                  <AnimatePresence mode="wait" initial={false}>
                    <motion.span key={n} className="truncate" initial={{ y: 14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -14, opacity: 0 }} transition={{ duration: 0.28 }}>{ASKS[n]}</motion.span>
                  </AnimatePresence>
                </span>
              )}
            </div>
            <button className="btn btn-saffron !size-12 !p-0" aria-label="Ask Genie"><ArrowUp className="size-6" /></button>
          </motion.form>
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: 1.15 }} className="mt-3 text-aubergine-soft">Ask in English, हिन्दी, Hinglish or ಕನ್ನಡ.</motion.p>
        </div>
        <Dabba />
      </section>

      {now.data && now.data.dishes.length > 0 && (
        <section className="bg-aubergine py-12 text-cardamom">
          <div className="wrap">
            <motion.h2 {...onView()} className="display text-3xl sm:text-4xl">Good for {now.data.meal === "evening snack" ? "an evening snack" : now.data.meal === "late-night bite" ? "a late-night bite" : now.data.meal} in {city}</motion.h2>
            {now.data.usuals[0] && (
              <p className="mt-3 text-lg">Your usual from {now.data.usuals[0].restaurant_name}: {now.data.usuals[0].items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}. <button className="link font-semibold" onClick={() => ask("my usual")}>Order it again</button></p>
            )}
            <ul className="mt-7 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
              {now.data.dishes.map(({ dish, restaurant_id, restaurant_name }, i) => (
                <motion.li key={dish.id} {...onView(0.1 + i * 0.08)}>
                  <Link to={`/restaurant/${restaurant_id}#${dish.id}`} className="group flex items-center gap-4">
                    {/* each plate spins onto the table as it arrives */}
                    <motion.span className="spun size-[5.5rem] shrink-0 rounded-full p-1" initial={{ rotate: -120, scale: 0.6 }} whileInView={{ rotate: 0, scale: 1 }} viewport={{ once: true, margin: "-60px" }} transition={{ type: "spring", stiffness: 140, damping: 16, delay: 0.15 + i * 0.08 }}><DishImage name={dish.name} width={320} decorative className="size-full rounded-full transition-transform duration-500 group-hover:rotate-[14deg]" /></motion.span>
                    <span className="min-w-0 leading-snug"><span className="block text-lg font-semibold group-hover:underline"><VegMark type={dish.veg_type} /> {baseName(dish.name)}</span><span className="block truncate text-cardamom/80">{restaurant_name}</span><span>{rupees(dish.price)}, {dish.eta_minutes} min</span></span>
                  </Link>
                </motion.li>
              ))}
            </ul>
          </div>
        </section>
      )}

      <section className="wrap pt-16">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <motion.h2 {...onView()} className="display text-4xl sm:text-5xl">Open now in {city}</motion.h2>
          <Link to="/explore" className="link text-lg">See all restaurants</Link>
        </div>
        {user && (user.allergens.length > 0 || user.diet !== "nonveg") && near.data && (
          <p className="mt-3 text-aubergine-soft">Showing dishes that fit your profile. {near.data.excluded_for_safety} others in {city} are left out. <Link to="/profile" className="link">Change diet or allergies</Link></p>
        )}
        {near.error && <p className="mt-6 border-l-4 border-chilli pl-4">{near.error} <button className="link" onClick={near.reload}>Try again</button></p>}
        <div className="mt-8 grid gap-x-7 gap-y-11 sm:grid-cols-2 lg:grid-cols-4">
          {near.data ? near.data.restaurants.map((r, i) => <RestaurantCard key={r.id} r={r} lead={i === 0} eager={i < 3} reveal={i} />) : !near.error && Array.from({ length: 9 }, (_, i) => <CardSkeleton key={i} lead={i === 0} />)}
        </div>
        {near.data?.count === 0 && <p className="mt-6 text-lg">{near.data.note}</p>}
      </section>

      <section className="wrap relative mt-24 grid gap-10 pt-10 lg:grid-cols-[1fr_1.7fr]">
        {/* the rule above draws itself across the page */}
        <motion.span aria-hidden className="absolute inset-x-0 top-0 h-0.5 origin-left bg-aubergine" initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={{ duration: 1.1, ease }} />
        <motion.h2 {...onView()} className="display text-4xl sm:text-5xl">You decide, every time</motion.h2>
        <dl className="grid gap-8 text-lg sm:grid-cols-2">
          {[
            ["It asks before it orders", "Genie shows the dishes, the total and the address, then waits for your yes. A yes to anything else doesn't count."],
            ["Allergies are checked three times", "When it searches, when a dish goes in the cart, and again as the order is placed. A dish that lists your allergen can't get in."],
            ["Big orders get a second look", "Above ₹2,000 you approve the amount once more before anything is placed."],
            ["It says when it doesn't know", "If the menu doesn't record an ingredient, Genie tells you instead of guessing."],
          ].map(([t, d], i) => <motion.div key={t} {...onView(0.1 + i * 0.1)}><dt className="font-bold">{t}</dt><dd className="mt-1 text-aubergine-soft">{d}</dd></motion.div>)}
        </dl>
      </section>
    </>
  );
}
