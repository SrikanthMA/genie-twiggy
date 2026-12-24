import { AnimatePresence, motion } from "framer-motion";
import { MapPin, Receipt, ShoppingBag, UserRound, UtensilsCrossed, X, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, rupees } from "../lib/api";
import { useStore } from "../lib/store";
import { CartPanel } from "./CartPanel";
import { ReplaceCart, Toasts, settle } from "./bits";

export function Logo() {
  return <span className="inline-flex items-center gap-2.5"><img src="/icon.svg" alt="" className="size-9" /><span className="display hidden translate-y-[3px] text-[1.7rem] sm:inline">Genie</span></span>;
}

/** A word on larger screens, an icon on phones. */
function Item({ icon: Icon, children }: { icon: LucideIcon; children: React.ReactNode }) {
  return <><Icon className="mx-1.5 inline size-[1.35rem] sm:hidden" aria-hidden /><span className="hidden sm:inline">{children}</span></>;
}

export function Shell() {
  const { user, setUser, cart, city, setCity, places } = useStore();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const go = useNavigate();
  const chat = pathname === "/genie";
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [pathname]);
  useEffect(() => { const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false); addEventListener("keydown", esc); return () => removeEventListener("keydown", esc); }, []);
  const nav = ({ isActive }: { isActive: boolean }) => `rounded px-2 py-2 transition-colors sm:px-3 ${isActive ? "font-semibold underline decoration-saffron-deep decoration-[3px] underline-offset-[0.45em]" : "hover:underline hover:underline-offset-[0.45em]"}`;

  return (
    <>
      <a href="#main" className="btn btn-ink fixed left-3 top-3 z-50 -translate-y-24 focus:translate-y-0">Skip to content</a>
      <header className="sticky top-0 z-30 bg-cardamom">
        <div className="wrap flex h-[4.5rem] items-center gap-2 sm:gap-4">
          <Link to="/" aria-label="Genie home" className="mr-1 shrink-0"><Logo /></Link>
          {user
            ? <Link to="/profile#address" className="hidden min-w-0 items-center gap-1.5 md:inline-flex"><MapPin className="size-[1.1em] shrink-0" aria-hidden /><span className="truncate">{user.address_line}</span></Link>
            : <label className="hidden items-center gap-1.5 md:inline-flex"><MapPin className="size-[1.1em]" aria-hidden /><span className="sr-only">City</span>
                <select value={city} onChange={(e) => setCity(e.target.value)} className="rounded bg-transparent py-2 pr-1">{(places?.cities ?? [{ name: city }]).map((c) => <option key={c.name}>{c.name}</option>)}</select></label>}
          <nav className="ml-auto flex items-center" aria-label="Main">
            <NavLink to="/genie" className={(s) => `${nav(s)} whitespace-nowrap`}>Ask Genie</NavLink>
            <NavLink to="/explore" className={nav} aria-label="Restaurants"><Item icon={UtensilsCrossed}>Restaurants</Item></NavLink>
            {user && <NavLink to="/orders" className={nav} aria-label="Orders"><Item icon={Receipt}>Orders</Item></NavLink>}
            {user
              ? <NavLink to="/profile" className={nav} aria-label="Your profile"><Item icon={UserRound}>{user.name.split(" ")[0] || "Profile"}</Item></NavLink>
              : user === null && <NavLink to="/login" className={nav}>Log in</NavLink>}
          </nav>
          {!chat && user && (
            <button className="btn btn-ink relative shrink-0 !px-3.5" onClick={() => setOpen(true)} aria-label={`Cart, ${cart?.item_count ?? 0} items`}>
              <ShoppingBag className="size-5" aria-hidden />
              {!!cart?.item_count && <motion.span key={cart.item_count} initial={{ scale: 1.35 }} animate={{ scale: 1 }} transition={settle} className="tabular-nums">{cart.item_count}<span className="hidden sm:inline">, {rupees(cart.total)}</span></motion.span>}
            </button>
          )}
        </div>
      </header>

      <main id="main" tabIndex={-1} className={`outline-none ${chat ? "" : "min-h-[calc(100dvh-20rem)]"}`}>
        {/* No exit animation: <Outlet /> would render the next page inside the old one and mount it twice. */}
        <motion.div key={pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}><Outlet /></motion.div>
      </main>

      {!chat && (
        <footer className="mt-24 bg-aubergine py-12 text-cardamom">
          <div className="wrap flex flex-wrap items-start justify-between gap-8">
            <div className="max-w-md"><p className="display text-2xl">Genie by Twiggy</p><p className="mt-2 text-cardamom/80">Food delivery in Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. A demonstration: restaurants, prices and deliveries are simulated.</p></div>
            <ul className="grid gap-1.5">
              <li><Link className="link" to="/explore">All restaurants</Link></li>
              <li><Link className="link" to="/profile#connect">Use Twiggy from your own assistant</Link></li>
              <li><Link className="link" to="/credits">Photo credits</Link></li>
              {user && <li><button className="link" onClick={async () => { await api("/auth/logout", { method: "POST" }).catch(() => {}); setUser(null); go("/"); }}>Log out</button></li>}
            </ul>
          </div>
        </footer>
      )}

      <AnimatePresence>
        {open && (
          <motion.div className="fixed inset-0 z-40 bg-aubergine/50" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)}>
            <motion.aside role="dialog" aria-modal="true" aria-label="Cart" className="absolute inset-y-0 right-0 flex w-[min(100%,27rem)] flex-col bg-steel p-6 shadow-lift"
              initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }} transition={settle} onClick={(e) => e.stopPropagation()}>
              <button autoFocus className="-mr-2 -mt-2 mb-1 grid size-11 place-items-center self-end rounded" onClick={() => setOpen(false)} aria-label="Close cart"><X /></button>
              <CartPanel compact onPlaced={(o) => go(`/orders/${o.order_id}`)} />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
      <ReplaceCart />
      <Toasts />
    </>
  );
}
