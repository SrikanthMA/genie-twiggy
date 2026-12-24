import { motion } from "framer-motion";
import { Bike, Check, ChefHat, ClipboardCheck, House, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError, readEvents, tool } from "../lib/api";
import { useStore } from "../lib/store";
import type { Order, Status } from "../lib/types";

const STEPS: [Status, string, LucideIcon][] = [
  ["PLACED", "Placed", ClipboardCheck], ["ACCEPTED", "Accepted", Check], ["PREPARING", "Cooking", ChefHat],
  ["OUT_FOR_DELIVERY", "On the way", Bike], ["DELIVERED", "Delivered", House],
];
export const statusText: Record<Status, string> = {
  PLACED: "Waiting for the kitchen", ACCEPTED: "The kitchen has your order", PREPARING: "Your food is being cooked",
  OUT_FOR_DELIVERY: "Your food is on the way", DELIVERED: "Delivered. Enjoy your meal", CANCELLED: "Cancelled",
};
const done = (s: Status) => s === "DELIVERED" || s === "CANCELLED";

/** Follows an order over server-sent events and reconnects if the connection drops. */
export function useLiveOrder(initial: Order) {
  const [order, setOrder] = useState(initial);
  useEffect(() => {
    if (done(initial.status)) return;
    const stop = new AbortController();
    let finished = false;
    (async () => {
      while (!stop.signal.aborted && !finished) {
        try {
          const res = await fetch(`/api/orders/${initial.order_id}/stream`, { signal: stop.signal });
          if (!res.ok) return;
          await readEvents(res, (event, data) => { if (event === "order") { setOrder(data); finished = done(data.status); } });
        } catch { /* retry below */ }
        if (!finished) await new Promise((r) => setTimeout(r, 2000));
      }
    })();
    return () => stop.abort();
  }, [initial.order_id, initial.status]);
  return [order, setOrder] as const;
}

export function OrderTracker({ order: initial }: { order: Order }) {
  const [order, setOrder] = useLiveOrder(initial);
  const { toast } = useStore();
  const at = STEPS.findIndex(([s]) => s === order.status);
  const cancel = async () => {
    try { setOrder(await tool<Order>("cancel_order", { order_id: order.order_id })); toast("Order cancelled."); }
    catch (e) { toast((e as ApiError).message, true); }
  };
  const time = (s: Status) => { const e = order.timeline.find((x) => x.status === s); return e && new Date(e.at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" }); };
  return (
    <section aria-label="Order status">
      <p className="display text-2xl" aria-live="polite">{statusText[order.status]}</p>
      {order.status !== "CANCELLED" && (
        <ol className="relative mt-5 grid grid-cols-5">
          <div className="absolute left-[10%] right-[10%] top-5 h-1 rounded bg-rim" aria-hidden>
            <motion.div className="h-full origin-left rounded bg-saffron" initial={false} animate={{ scaleX: at / 4 }} transition={{ duration: 0.9, ease: [0.2, 0.8, 0.2, 1] }} />
          </div>
          {STEPS.map(([s, label, Icon], i) => (
            <li key={s} className="relative flex flex-col items-center text-center" aria-current={i === at ? "step" : undefined}>
              <motion.span className="grid size-11 place-items-center rounded-full border-2" initial={false}
                animate={{ backgroundColor: i <= at ? "#f0a202" : "#f6f8f2", borderColor: i <= at ? "#f0a202" : "#c5cdb9", scale: i === at && !done(order.status) ? [1, 1.1, 1] : 1 }}
                transition={{ scale: { duration: 1.8, repeat: i === at && !done(order.status) ? Infinity : 0 }, default: { duration: 0.5, delay: 0.25 } }}>
                <Icon className={`size-5 ${i <= at ? "" : "text-aubergine-soft"}`} aria-hidden />
              </motion.span>
              <span className={`mt-2 text-[0.95rem] leading-tight ${i === at ? "font-semibold" : "text-aubergine-soft"}`}>{label}</span>
              <span className="text-[0.88rem] text-aubergine-soft tabular-nums">{time(s) ?? ""}</span>
            </li>
          ))}
        </ol>
      )}
      {order.can_cancel && <button className="link mt-4" onClick={cancel}>Cancel order</button>}
    </section>
  );
}
