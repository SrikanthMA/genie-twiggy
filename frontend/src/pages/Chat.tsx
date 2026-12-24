import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp, AudioLines, Mic, ShoppingBag, Square, Volume2, VolumeX, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, baseName, readEvents, rupees } from "../lib/api";
import { useStore } from "../lib/store";
import type { Card, Option, Trace } from "../lib/types";
import { VOICE_LANGS, hush, speak, useVoice, type VoiceLang } from "../lib/voice";
import { CartPanel, SlipBody } from "../ui/CartPanel";
import { DishImage, Spice, VegMark } from "../ui/Dish";
import { OrderTracker } from "../ui/OrderTracker";
import { Empty, settle } from "../ui/bits";

type Msg = { id: number; role: "user" | "assistant"; content: string; trace: Trace[]; cards: Card[]; working?: string | null; live?: boolean; engine?: string };
type Action = { type: "choose" | "confirm" | "preview"; dish_id?: string; confirmation_id?: string };

const DOING: Record<string, string> = {
  search_restaurants: "Looking through the kitchens", get_menu: "Reading the menu", add_to_cart: "Updating your cart", view_cart: "Checking your cart",
  preview_order: "Adding it up", place_order: "Placing your order", track_order: "Finding your order", cancel_order: "Cancelling your order",
};
const DID: Record<string, string> = {
  search_restaurants: "Searched restaurants", get_menu: "Read a menu", add_to_cart: "Changed the cart", view_cart: "Checked the cart",
  preview_order: "Previewed the order", place_order: "Asked to place the order", track_order: "Looked up the order", cancel_order: "Asked to cancel",
};
const STARTERS = ["Something spicy under ₹300", "Kuch meetha khana hai", "ಮಸಾಲ ದೋಸೆ ಬೇಕು", "What's quick for dinner?"];
let ids = 0;

export default function Chat() {
  const { user, setCart, refreshCart, cart, toast } = useStore();
  const [params, setParams] = useSearchParams();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [aloud, setAloud] = useState(false);
  const [voice, setVoice] = useState<VoiceLang>("en-IN");
  const [sheet, setSheet] = useState(false);
  // Talk mode: Genie listens, answers out loud, then listens again, until you end it.
  const [talk, setTalk] = useState(false);
  const talkRef = useRef(false);
  const relisten = useRef<() => void>(() => {});
  const voiceRef = useRef(voice);
  voiceRef.current = voice;
  const conversation = useRef<string | null>(null);
  const spoke = useRef(false);
  const end = useRef<HTMLDivElement>(null);
  const started = useRef(false);

  const send = useCallback(async (message: string, action?: Action, shown?: string) => {
    hush(); setBusy(true); setSheet(false); setText("");
    let speaking: Promise<void> | null = null;
    const reply = ++ids;
    setMsgs((m) => [...m.map((x) => ({ ...x, live: false })), { id: ++ids, role: "user", content: shown ?? message, trace: [], cards: [] }, { id: reply, role: "assistant", content: "", trace: [], cards: [], working: "Thinking", live: true }]);
    const edit = (f: (m: Msg) => Partial<Msg>) => setMsgs((all) => all.map((m) => (m.id === reply ? { ...m, ...f(m) } : m)));
    try {
      const res = await fetch("/api/genie/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ conversation_id: conversation.current, message, action }) });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.error?.message ?? "Genie could not answer. Try again.");
      await readEvents(res, (event, d) => {
        if (event === "start") conversation.current = d.conversation_id;
        else if (event === "tool_start") edit(() => ({ working: DOING[d.name] ?? "Working" }));
        else if (event === "tool_end") edit((m) => ({ trace: [...m.trace, d], working: "Thinking" }));
        else if (event === "delta") edit((m) => ({ content: m.content + d.text, working: null }));
        else if (event === "reset") edit(() => ({ content: "", cards: [] }));
        else if (event === "card") edit((m) => ({ cards: [...m.cards, d] }));
        else if (event === "cart") setCart(d);
        else if (event === "error") edit(() => ({ content: d.message, working: null }));
        else if (event === "done") {
          edit(() => ({ content: d.text, working: null, engine: d.engine }));
          if (d.language === "kn") setVoice("kn-IN"); else if (d.language === "hi") setVoice("hi-IN");
          if (aloud || spoke.current || talkRef.current) speaking = speak(d.text, d.language);
        }
      });
    } catch (e) {
      edit(() => ({ content: (e as Error).message === "Failed to fetch" ? "Can't reach Twiggy. Check your connection and send that again." : (e as Error).message, working: null }));
    }
    spoke.current = false;
    edit(() => ({ working: null }));
    setBusy(false);
    // In talk mode, listen again once the reply has been read out
    void (speaking ?? Promise.resolve()).then(() => talkRef.current && relisten.current());
  }, [aloud, setCart]);

  // Arrive with a question from the home page, or pick up the last conversation.
  useEffect(() => {
    if (!user || started.current) return;
    started.current = true;
    const q = params.get("q");
    if (q) { setReady(true); setParams({}, { replace: true }); void send(q); return; }
    api<{ conversation_id: string | null; messages: Omit<Msg, "id">[] }>("/genie/conversations/latest").then((c) => {
      conversation.current = c.conversation_id;
      setMsgs(c.messages.map((m) => ({ ...m, id: ++ids })));
    }).catch(() => {}).finally(() => setReady(true));
  }, [user, params, setParams, send]);

  useEffect(() => { end.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [msgs]);
  // Friends may be adding to a shared cart.
  useEffect(() => { if (!cart?.group_code) return; const t = setInterval(refreshCart, 4000); return () => clearInterval(t); }, [cart?.group_code, refreshCart]);

  const misses = useRef(0);
  const endTalk = useCallback(() => { talkRef.current = false; setTalk(false); hush(); }, []);
  const mic = useVoice({
    onDone: (t) => { misses.current = 0; spoke.current = true; setText(""); void send(t); },
    onPartial: setText,
    onNothing: () => {
      if (!talkRef.current) return;
      if (++misses.current >= 2) { endTalk(); toast("Talk mode paused because it went quiet. Tap Talk to start again."); } else relisten.current();
    },
    onError: (m) => { endTalk(); toast(m, true); },
  });
  relisten.current = () => { if (talkRef.current) mic.start(voiceRef.current); };
  const startTalk = () => { hush(); misses.current = 0; talkRef.current = true; setTalk(true); mic.start(voice); };
  const stopTalk = () => { endTalk(); mic.stop(); };
  useEffect(() => () => { talkRef.current = false; hush(); }, []);
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim() && !busy) void send(text.trim()); };

  if (user === null) {
    const q = params.get("q");
    const next = encodeURIComponent(`/genie${q ? `?q=${encodeURIComponent(q)}` : ""}`);
    return <div className="wrap"><Empty title="Log in so Genie knows what's safe for you">Your diet and allergies live in your account, and every dish is checked against them.<div className="mt-6 flex flex-wrap gap-3"><Link className="btn btn-ink" to={`/login?next=${next}`}>Log in</Link><Link className="btn btn-line" to={`/login?new&next=${next}`}>Create an account</Link></div><p className="mt-4">Or <Link className="link" to={`/login?next=${next}`}>continue as a guest</Link>, with no email needed.</p></Empty></div>;
  }

  return (
    <div className="grid h-[calc(100dvh-4.5rem)] lg:grid-cols-[1fr_26rem]">
      <section className="flex min-h-0 min-w-0 flex-col" aria-label="Conversation with Genie">
        <div className="min-h-0 flex-1 overflow-y-auto px-5 sm:px-8">
          <div className="mx-auto max-w-[46rem] py-6">
            {ready && msgs.length === 0 && (
              <div className="py-8">
                <h1 className="display text-5xl sm:text-6xl">What are you in the mood for?</h1>
                <p className="mt-4 text-lg text-aubergine-soft">Name a dish, a taste, a price or a time. Any one of them is enough.</p>
                <div className="mt-7 flex flex-wrap gap-2.5">{STARTERS.map((s) => <button key={s} className="chip" onClick={() => send(s)}>{s}</button>)}</div>
              </div>
            )}
            {msgs.map((m) => m.role === "user"
              ? <motion.p key={m.id} layout="position" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={settle} className="my-6 ml-auto w-fit max-w-[85%] whitespace-pre-wrap rounded-lg rounded-br-none bg-aubergine px-4 py-2.5 text-lg text-steel">{m.content}</motion.p>
              : <Reply key={m.id} m={m} busy={busy} send={send} />)}
            <div ref={end} />
          </div>
        </div>
        <form onSubmit={submit} className="px-5 pb-[max(1rem,env(safe-area-inset-bottom))] pt-2 sm:px-8">
          <div className="mx-auto max-w-[46rem]">
            <AnimatePresence>
              {talk && (
                <motion.div role="status" aria-live="polite" initial={{ opacity: 0, y: 12, height: 0 }} animate={{ opacity: 1, y: 0, height: "auto" }} exit={{ opacity: 0, y: 8, height: 0 }} transition={settle} className="overflow-hidden">
                  <div className="mb-2 flex items-center gap-4 rounded-lg bg-aubergine px-4 py-3 text-steel">
                    <span className="relative grid size-11 shrink-0 place-items-center">
                      <motion.span className="absolute inset-0 rounded-full bg-saffron/35" animate={mic.listening ? { scale: 1 + mic.level * 0.9 } : { scale: [1, 1.18, 1] }} transition={mic.listening ? { duration: 0.1 } : { duration: 1.6, repeat: Infinity }} />
                      <span className="relative grid size-9 place-items-center rounded-full bg-saffron text-aubergine"><AudioLines className="size-5" /></span>
                    </span>
                    <span className="min-w-0 flex-1 text-lg leading-snug">
                      {mic.listening ? "Listening. Say what you'd like." : mic.working ? "Catching that…" : busy ? "Genie is thinking…" : "Genie is speaking…"}
                      <span className="block text-[0.95rem] text-steel/70">Say "yes" to place an order once Genie reads it back.</span>
                    </span>
                    <button type="button" onClick={stopTalk} className="btn shrink-0 bg-steel text-aubergine hover:bg-cardamom">End talk</button>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
            <div className="flex items-end gap-1.5 rounded-lg border-2 border-aubergine bg-steel p-1.5 focus-within:shadow-[0_0_0_4px_rgb(240_162_2/0.55)]">
              <textarea rows={1} value={text} maxLength={1000} aria-label="Message to Genie" placeholder={mic.listening ? "Listening…" : mic.working ? "Catching that…" : "Message Genie"} onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form!.requestSubmit(); } }}
                className="max-h-36 min-h-12 flex-1 resize-none bg-transparent px-3 py-2.5 text-lg outline-none [field-sizing:content]" />
              {mic.supported && !talk && <button type="button" className={`grid size-12 place-items-center rounded-md ${mic.listening ? "bg-chilli text-steel" : "hover:bg-cardamom"}`} onClick={() => (mic.listening ? mic.stop() : (hush(), mic.start(voice)))} disabled={busy || mic.working} aria-label={mic.listening ? "Stop listening" : "Speak once to Genie"} title="Speak once">{mic.listening ? <Square className="size-5 fill-current" /> : <Mic className="size-5" />}</button>}
              {mic.supported && !talk && <button type="button" className="hidden h-12 items-center gap-1.5 rounded-md px-3 font-semibold hover:bg-cardamom sm:inline-flex" onClick={startTalk} disabled={busy || mic.listening || mic.working} aria-label="Talk with Genie hands-free" title="Talk hands-free: Genie answers out loud and listens again"><AudioLines className="size-5" />Talk</button>}
              {mic.supported && !talk && <button type="button" className="grid size-12 place-items-center rounded-md hover:bg-cardamom sm:hidden" onClick={startTalk} disabled={busy || mic.listening || mic.working} aria-label="Talk with Genie hands-free"><AudioLines className="size-5" /></button>}
              <button className="btn btn-saffron !size-12 !p-0" disabled={busy || !text.trim()} aria-label="Send"><ArrowUp className="size-6" /></button>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[0.98rem] text-aubergine-soft">
              {mic.supported && <label>Voice in <select value={voice} onChange={(e) => setVoice(e.target.value as VoiceLang)} className="rounded bg-transparent font-medium text-aubergine">{VOICE_LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>}
              <button type="button" className="inline-flex items-center gap-1.5" aria-pressed={aloud} onClick={() => { if (aloud) hush(); setAloud(!aloud); }}>{aloud ? <Volume2 className="size-4" /> : <VolumeX className="size-4" />}{aloud ? "Reading replies aloud" : "Read replies aloud"}</button>
              {msgs.length > 0 && <button type="button" className="link ml-auto" disabled={busy} onClick={() => { conversation.current = null; setMsgs([]); hush(); }}>New chat</button>}
              <button type="button" className="inline-flex items-center gap-1.5 font-semibold text-aubergine lg:hidden" onClick={() => setSheet(true)}><ShoppingBag className="size-4" />{cart?.item_count ? `${cart.item_count} in cart, ${rupees(cart.total)}` : "Cart"}</button>
            </div>
          </div>
        </form>
      </section>
      <aside className="hidden min-h-0 flex-col border-l border-rim bg-steel p-6 lg:flex" aria-label="Live cart"><CartPanel onPlaced={() => {}} onReview={() => !busy && void send("", { type: "preview" }, "Review my order")} /></aside>
      <AnimatePresence>
        {sheet && (
          <motion.div className="fixed inset-0 z-40 flex items-end bg-aubergine/50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setSheet(false)}>
            <motion.div role="dialog" aria-modal="true" aria-label="Cart" initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "100%" }} transition={settle} onClick={(e) => e.stopPropagation()} className="relative flex max-h-[85dvh] w-full flex-col rounded-t-xl bg-steel p-6">
              <button autoFocus className="absolute right-3 top-3 grid size-11 place-items-center" onClick={() => setSheet(false)} aria-label="Close cart"><X /></button>
              <CartPanel onPlaced={() => {}} onReview={() => !busy && void send("", { type: "preview" }, "Review my order")} />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Reply({ m, busy, send }: { m: Msg; busy: boolean; send: (message: string, action?: Action, shown?: string) => void }) {
  // One preview and one full list per reply: the latest of each.
  const cards = m.cards.filter((c, i) => !(c.kind === "preview" || c.kind === "all") || !m.cards.slice(i + 1).some((x) => x.kind === c.kind));
  // Options are drawn as cards, so the numbered lines under the first paragraph would say it twice.
  const shown = cards.some((c) => c.kind === "options") ? m.content.replace(/\n+(?:\d\. .*(?:\n|$))+/g, "\n").trim() : m.content;
  return (
    <motion.div layout="position" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={settle} className="my-6">
      {(m.trace.length > 0 || m.engine) && (
        <details className="mb-2 text-aubergine-soft">
          <summary className="w-fit select-none rounded">{m.trace.length === 1 ? "1 step" : `${m.trace.length} steps`}{m.engine && `, answered by ${m.engine === "built-in" ? "the built-in engine" : m.engine}`}</summary>
          <ol className="mt-1.5 border-l-2 border-rim pl-4 text-[0.98rem]">
            {m.trace.map((t, i) => <li key={i} className="py-1"><span className="font-medium text-aubergine">{DID[t.name] ?? t.name}</span>: {t.summary} <span className="tabular-nums">({t.ms} ms)</span>{Object.keys(t.args).length > 0 && <code className="block break-words font-sans text-[0.92rem]">{t.name}({Object.entries(t.args).map(([k, v]) => `${k}: ${JSON.stringify(v)}`).join(", ")})</code>}</li>)}
          </ol>
        </details>
      )}
      {shown && <p className="whitespace-pre-wrap text-lg leading-relaxed" aria-live={m.live ? "polite" : undefined}>{shown}</p>}
      {m.working && <p className="flex items-center gap-2.5 text-lg text-aubergine-soft" role="status"><motion.img src="/icon.svg" alt="" className="size-6" animate={{ rotate: 360 }} transition={{ duration: 2.4, repeat: Infinity, ease: "linear" }} />{m.working}…</p>}
      {cards.map((c, i) => <div key={i} className="mt-4"><CardView c={c} live={!!m.live && !busy} send={send} /></div>)}
    </motion.div>
  );
}

function CardView({ c, live, send }: { c: Card; live: boolean; send: (message: string, action?: Action, shown?: string) => void }) {
  if (c.kind === "options") return <ul className="grid gap-4 sm:grid-cols-3">{c.data.map((o, i) => <OptionCard key={o.dish_id} o={o} i={i} live={live} choose={() => send("", { type: "choose", dish_id: o.dish_id }, `${baseName(o.name)} from ${o.restaurant_name}`)} />)}</ul>;
  if (c.kind === "preview") return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={settle} className="max-w-md rounded-lg border-2 border-aubergine bg-steel p-5">
      <SlipBody p={c.data} />
      {live ? <button className="btn btn-saffron mt-4 w-full text-lg" onClick={() => send("", { type: "confirm", confirmation_id: c.data.confirmation_id }, "Yes, place the order")}>Place order for {rupees(c.data.total)}</button> : <p className="mt-3 text-aubergine-soft">This preview is no longer active.</p>}
    </motion.div>
  );
  if (c.kind === "all") return <AllDishes data={c.data} live={live} send={send} />;
  if (c.kind === "high_value") return live ? <button className="btn btn-saffron text-lg" onClick={() => send("", { type: "confirm", confirmation_id: c.data.confirmation_id }, `Yes, spend ${rupees(c.data.total)}`)}>Yes, spend {rupees(c.data.total)}</button> : null;
  return <div className="rounded-lg bg-steel p-5"><OrderTracker order={c.data} /><Link className="link mt-3 inline-block" to={`/orders/${c.data.order_id}`}>Open order</Link></div>;
}

type All = Extract<Card, { kind: "all" }>["data"];

/** Every dish that matched, grouped by dish. Groups open on demand so a long list stays readable. */
function AllDishes({ data, live, send }: { data: All; live: boolean; send: (message: string, action?: Action, shown?: string) => void }) {
  const [sort, setSort] = useState<"price" | "eta_minutes" | "rating">("price");
  const [open, setOpen] = useState<string | null>(data.groups.length === 1 ? data.groups[0].name : null);
  const order = (items: Option[]) => [...items].sort((a, b) => (sort === "rating" ? b.rating - a.rating : a[sort] - b[sort]));
  return (
    <section className="rounded-lg border border-rim bg-steel" aria-label={`All ${data.total} matching dishes`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2 px-5 pt-4">
        <h3 className="text-lg font-bold">All {data.total} {data.query.toLowerCase()} dishes{data.max_price ? ` up to ${rupees(data.max_price)}` : ""}, from {data.restaurants} {data.restaurants === 1 ? "kitchen" : "kitchens"}</h3>
        <label className="text-[0.98rem] text-aubergine-soft">Sort by <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="rounded bg-transparent font-medium text-aubergine"><option value="price">Price</option><option value="eta_minutes">Delivery time</option><option value="rating">Rating</option></select></label>
      </div>
      <ul className="mt-2 pb-2">
        {data.groups.map((g) => {
          const shown = open === g.name;
          const prices = g.items.map((i) => i.price);
          return (
            <li key={g.name} className="border-t border-rim first:border-0">
              <button className="flex w-full items-center gap-3 px-5 py-2.5 text-left hover:bg-cardamom/60" aria-expanded={shown} onClick={() => setOpen(shown ? null : g.name)}>
                <DishImage name={g.name} width={320} decorative className="size-11 shrink-0 rounded-md" />
                <span className="min-w-0 flex-1"><span className="font-semibold"><VegMark type={g.items[0].veg_type} /> {g.name}</span><span className="block text-[0.95rem] text-aubergine-soft">{g.items.length} {g.items.length === 1 ? "option" : "options"}, {rupees(Math.min(...prices))}{Math.max(...prices) > Math.min(...prices) ? ` to ${rupees(Math.max(...prices))}` : ""}</span></span>
                <motion.span animate={{ rotate: shown ? 90 : 0 }} transition={settle} aria-hidden className="text-xl">›</motion.span>
              </button>
              <AnimatePresence initial={false}>
                {shown && (
                  <motion.ul initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={settle} className="overflow-hidden px-5">
                    {order(g.items).map((o) => (
                      <li key={o.dish_id} className="flex items-center gap-3 border-t border-dashed border-rim py-2.5">
                        <span className="min-w-0 flex-1 leading-snug"><span className="block font-medium">{o.restaurant_name}</span><span className="text-[0.95rem] text-aubergine-soft">{/\((.*)\)/.exec(o.name)?.[1] ?? "Regular"}, {o.eta_minutes} min, {o.distance_km} km, {o.rating.toFixed(1)}★</span></span>
                        <span className="font-bold tabular-nums">{rupees(o.price)}</span>
                        <button className="btn btn-line !min-h-9 !px-4" disabled={!live} onClick={() => send("", { type: "choose", dish_id: o.dish_id }, `${o.name} from ${o.restaurant_name}`)} aria-label={`Choose ${o.name} from ${o.restaurant_name}, ${rupees(o.price)}`}>Choose</button>
                      </li>
                    ))}
                  </motion.ul>
                )}
              </AnimatePresence>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function OptionCard({ o, i, live, choose }: { o: Option; i: number; live: boolean; choose: () => void }) {
  return (
    <motion.li initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ ...settle, delay: i * 0.07 }} className="flex gap-4 sm:flex-col sm:gap-0">
      <DishImage name={o.name} className="aspect-square w-28 shrink-0 rounded-lg sm:aspect-[4/3] sm:w-full" />
      <div className="flex min-w-0 flex-1 flex-col sm:mt-3">
        <h3 className="text-lg font-bold leading-tight"><VegMark type={o.veg_type} /> {o.name}</h3>
        <p className="leading-snug text-aubergine-soft">{o.restaurant_name}</p>
        <p className="mt-1 flex flex-wrap items-center gap-x-3"><span className="font-bold">{rupees(o.price)}</span><span>{o.eta_minutes} min</span>{o.distance_km != null && <span>{o.distance_km} km</span>}<Spice level={o.spice_level} /></p>
        <p className="mt-1 text-[0.98rem] leading-snug text-aubergine-soft first-letter:uppercase">{o.reason}</p>
        <div className="mt-auto pt-3"><button className="btn btn-ink sm:w-full" disabled={!live} onClick={choose} aria-label={`Choose ${o.name} from ${o.restaurant_name}`}>Choose</button></div>
      </div>
    </motion.li>
  );
}
