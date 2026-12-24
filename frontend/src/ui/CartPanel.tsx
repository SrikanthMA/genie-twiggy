import { AnimatePresence, motion } from "framer-motion";
import { Minus, Plus, Users } from "lucide-react";
import { useState } from "react";
import { ApiError, api, baseName, rupees, tool, words } from "../lib/api";
import { useStore } from "../lib/store";
import type { Order, Preview } from "../lib/types";
import { DishImage, VegMark } from "./Dish";
import { Dialog, Rolling, settle } from "./bits";

export function Stepper({ dishId, quantity, name }: { dishId: string; quantity: number; name: string }) {
  const { changeCart } = useStore();
  const [busy, setBusy] = useState(false);
  const set = async (q: number) => { setBusy(true); await changeCart({ dish_id: dishId, quantity: q, mode: "set" }); setBusy(false); };
  return (
    <div className="inline-flex items-center rounded-md border-[1.5px] border-aubergine" role="group" aria-label={`Quantity of ${name}`}>
      <button className="grid size-10 place-items-center" disabled={busy} onClick={() => set(quantity - 1)} aria-label={quantity === 1 ? `Remove ${name}` : "One fewer"}><Minus className="size-4" /></button>
      <span className="w-6 text-center font-semibold"><Rolling value={String(quantity)} /></span>
      <button className="grid size-10 place-items-center" disabled={busy || quantity >= 50} onClick={() => set(quantity + 1)} aria-label="One more"><Plus className="size-4" /></button>
    </div>
  );
}

export function CartPanel({ onPlaced, onReview, compact = false }: { onPlaced: (o: Order) => void; onReview?: () => void; compact?: boolean }) {
  const { cart, user, refreshCart, toast } = useStore();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);

  const review = async () => {
    if (onReview) return onReview();
    setBusy(true);
    try { setPreview(await tool<Preview>("preview_order")); } catch (e) { toast((e as ApiError).message, true); }
    setBusy(false);
  };
  const share = async () => {
    try {
      const { code } = await api<{ code: string }>("/group", { method: "POST" });
      await refreshCart();
      await navigator.clipboard?.writeText(`${location.origin}/g/${code}`);
      toast("Group link copied. Friends can add dishes; only you can order.");
    } catch (e) { toast((e as Error).message, true); }
  };
  const stopShare = async () => { await api("/group", { method: "DELETE" }); await refreshCart(); toast("Group link closed."); };

  if (!cart || cart.items.length === 0) {
    return (
      <div className={compact ? "" : "py-4"}>
        <h2 className="display text-2xl">Your cart</h2>
        <p className="mt-2 text-aubergine-soft">{user ? "Nothing here yet. Dishes you pick will appear as you choose them." : "Log in to start a cart."}</p>
      </div>
    );
  }
  return (
    <div className="flex min-h-0 flex-col">
      <h2 className="display text-2xl">{cart.restaurant_name}</h2>
      <p className="text-aubergine-soft">About {cart.eta_minutes} min to {user?.address_line}</p>
      <ul className="mt-4 min-h-0 flex-1 overflow-y-auto">
        <AnimatePresence initial={false}>
          {cart.items.map((i) => (
            <motion.li key={i.dish_id} layout initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={settle} className="overflow-hidden border-t border-rim">
              <div className="flex items-center gap-3 py-3">
                <DishImage name={i.name} width={320} decorative className="size-14 shrink-0 rounded-md" />
                <div className="min-w-0 flex-1">
                  <p className="font-semibold leading-snug"><VegMark type={i.veg_type} /> {i.name}</p>
                  <p className="text-aubergine-soft"><Rolling value={rupees(i.line_total)} /></p>
                  {Object.keys(i.added_by).length > 0 && <p className="text-[0.95rem] text-aubergine-soft">{Object.entries(i.added_by).map(([n, q]) => `${n || "You"} ${q}`).join(", ")}</p>}
                </div>
                <Stepper dishId={i.dish_id} quantity={i.quantity} name={baseName(i.name)} />
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
      <div className="border-t-2 border-aubergine pt-4">
        <p className="flex items-baseline justify-between"><span className="text-lg">Total</span><span className="text-3xl font-bold"><Rolling value={rupees(cart.total)} /></span></p>
        {cart.over_budget && <p className="mt-1 text-chilli">Over your usual budget of {rupees(cart.budget!)}.</p>}
        {cart.extra_allergens.length > 0 && <p className="mt-1 text-aubergine-soft">Also avoiding {cart.extra_allergens.map(words).join(", ")} for this order.</p>}
        <button className="btn btn-saffron mt-4 w-full text-lg" disabled={busy} onClick={review}>Review order</button>
        <div className="mt-3 text-center">
          {cart.group_code
            ? <p className="text-[0.98rem]"><button className="link" onClick={share}>Copy group link</button> <span aria-hidden className="mx-1">or</span> <button className="link" onClick={stopShare}>close it</button></p>
            : <button className="link inline-flex items-center gap-1.5" onClick={share}><Users className="size-4" aria-hidden />Order as a group</button>}
        </div>
      </div>
      <Dialog open={!!preview} onClose={() => setPreview(null)} title="Your order">
        {preview && <PreviewSlip preview={preview} onPlaced={(o) => { setPreview(null); onPlaced(o); }} onStale={() => { setPreview(null); void refreshCart(); }} />}
      </Dialog>
    </div>
  );
}

/** The one place outside the chat where an order can be confirmed. Uses the same preview_order and place_order tools. */
function PreviewSlip({ preview: p, onPlaced, onStale }: { preview: Preview; onPlaced: (o: Order) => void; onStale: () => void }) {
  const { toast, refreshCart } = useStore();
  const [asked, setAsked] = useState(false); // above ₹2,000
  const [overBudget, setOverBudget] = useState(false); // over the saved budget
  const [ask, setAsk] = useState<"" | "budget" | "high">("");
  const [busy, setBusy] = useState(false);
  const place = async () => {
    setBusy(true);
    try {
      const o = await tool<Order>("place_order", { confirmation_id: p.confirmation_id, high_value_approved: asked, budget_approved: overBudget });
      await refreshCart();
      onPlaced(o);
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "OVER_BUDGET_APPROVAL_REQUIRED") { setOverBudget(true); setAsk("budget"); }
      else if (err.code === "HIGH_VALUE_APPROVAL_REQUIRED") { setAsked(true); setAsk("high"); }
      else { toast(err.message, true); onStale(); }
    }
    setBusy(false);
  };
  return (
    <div className="mt-3">
      <SlipBody p={p} />
      <button className="btn btn-saffron mt-5 w-full text-lg" onClick={place} disabled={busy}>{ask ? `Yes, spend ${rupees(p.total)}` : `Place order for ${rupees(p.total)}`}</button>
      {ask === "budget" && <p className="mt-3">This is over your budget of {rupees(p.cart.budget ?? 0)}. Approve going over it, or close this and change the cart.</p>}
      {ask === "high" && <p className="mt-3">This is above ₹2,000, so please approve the amount once more.</p>}
    </div>
  );
}

export function SlipBody({ p }: { p: Preview }) {
  return (
    <>
      <ul>
        {p.cart.items.map((i) => <li key={i.dish_id} className="flex justify-between gap-4 border-t border-rim py-2 first:border-0"><span>{i.quantity} × {i.name}</span><span className="tabular-nums">{rupees(i.line_total)}</span></li>)}
      </ul>
      <p className="mt-1 flex items-baseline justify-between border-t-2 border-aubergine pt-3"><span>Total</span><span className="text-2xl font-bold tabular-nums">{rupees(p.total)}</span></p>
      <p className="mt-2 text-aubergine-soft">From {p.cart.restaurant_name} to {p.delivery_address}, in about {p.eta_minutes} minutes.</p>
      {p.warnings.map((w) => <p key={w} className="mt-2 border-l-4 border-saffron pl-3">{w}</p>)}
    </>
  );
}
