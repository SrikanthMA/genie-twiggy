import { AnimatePresence, motion } from "framer-motion";
import { Star } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { useStore } from "../lib/store";

export const settle = { type: "spring", stiffness: 320, damping: 32 } as const;

export function Rating({ value }: { value: number }) {
  return <span className="inline-flex items-center gap-1 font-semibold" aria-label={`Rated ${value}`}><Star className="size-[0.95em] fill-saffron text-saffron-deep" aria-hidden />{value.toFixed(1)}</span>;
}

export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { const d = ref.current; if (open && !d?.open) d?.showModal(); if (!open && d?.open) d.close(); }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => e.target === ref.current && onClose()} aria-label={title}
      className="m-auto w-[min(92vw,27rem)] rounded-lg bg-steel p-0 text-aubergine shadow-lift backdrop:bg-aubergine/55">
      {open && <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={settle} className="p-6">
        <h2 className="display text-2xl">{title}</h2>{children}
      </motion.div>}
    </dialog>
  );
}

export function Toasts() {
  const { toasts } = useStore();
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex flex-col items-center gap-2 px-4" role="status" aria-live="polite">
      <AnimatePresence>
        {toasts.map((t) => (
          <motion.div key={t.id} layout initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.97 }} transition={settle}
            className={`max-w-lg rounded-md px-4 py-3 text-steel shadow-lift ${t.bad ? "bg-chilli" : "bg-aubergine"}`}>{t.text}</motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

/** Shown when a dish from a second restaurant is added. */
export function ReplaceCart() {
  const { replaceAsk, setReplaceAsk, changeCart } = useStore();
  return (
    <Dialog open={!!replaceAsk} onClose={() => setReplaceAsk(null)} title="Start a new cart?">
      <p className="mt-3">{replaceAsk?.message} Adding this dish will empty it.</p>
      <div className="mt-6 flex gap-3">
        <button className="btn btn-ink" onClick={() => { const id = replaceAsk!.dish_id; setReplaceAsk(null); void changeCart({ dish_id: id, replace_cart: true }); }}>Start a new cart</button>
        <button className="btn btn-line" onClick={() => setReplaceAsk(null)}>Keep my cart</button>
      </div>
    </Dialog>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="max-w-xl py-14"><h2 className="display text-3xl">{title}</h2><div className="mt-3 text-aubergine-soft">{children}</div></div>;
}

/** A number that rolls to its new value, so a changed total is noticed. */
export function Rolling({ value }: { value: string }) {
  return (
    <span className="relative inline-flex overflow-hidden tabular-nums" aria-live="polite">
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={value} initial={{ y: "0.9em", opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: "-0.9em", opacity: 0 }} transition={settle}>{value}</motion.span>
      </AnimatePresence>
    </span>
  );
}
