import { LocateFixed } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { ApiError, api, words } from "../lib/api";
import { useLoad } from "../lib/hooks";
import { useStore } from "../lib/store";
import type { Usual, User } from "../lib/types";
import { Empty } from "../ui/bits";

const DIETS: [string, string, string][] = [["veg", "Vegetarian", "No meat, fish or egg"], ["eggetarian", "Eggetarian", "Vegetarian plus egg"], ["jain", "Jain", "Only dishes marked Jain-friendly"], ["nonveg", "Everything", "No diet limits"]];

export default function Profile() {
  const { user, setUser, places, toast } = useStore();
  const { hash } = useLocation();
  const [other, setOther] = useState("");
  const [budget, setBudget] = useState("");
  const [address, setAddress] = useState("");
  useEffect(() => { if (user) { setBudget(user.default_budget ? String(user.default_budget) : ""); setAddress(user.address_line); } }, [user]);
  useEffect(() => { if (user && hash) document.getElementById(hash.slice(1))?.scrollIntoView(); }, [!!user, hash]);

  if (user === null) return <div className="wrap"><Empty title="Log in to set up your profile"><Link className="btn btn-ink mt-2" to="/login?next=/profile">Log in</Link></Empty></div>;
  if (!user) return null;
  const save = async (changes: Partial<User>, said = "Saved") => { try { setUser(await api<User>("/me", { method: "PATCH", body: changes })); toast(said); } catch (e) { toast((e as Error).message, true); } };
  const flip = (a: string) => save({ allergens: user.allergens.includes(a) ? user.allergens.filter((x) => x !== a) : [...user.allergens, a] });
  const city = places?.cities.find((c) => c.name === user.city);
  const here = () => {
    if (!navigator.geolocation) return toast("This browser can't share a location. Pick an area instead.", true);
    navigator.geolocation.getCurrentPosition((p) => save({ lat: p.coords.latitude, lng: p.coords.longitude }, "Location saved. Check the address line too."), () => toast("Location is off for this site. Pick an area instead.", true));
  };

  return (
    <div className="wrap pt-6">
      <h1 className="display text-5xl">Your profile</h1>
      <p className="mt-3 max-w-2xl text-lg text-aubergine-soft">Every search, cart and order is checked against this, whether you use Genie or another assistant.</p>

      <Part title="What you eat">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" role="radiogroup" aria-label="Diet">
          {DIETS.map(([v, t, d]) => <button key={v} role="radio" aria-checked={user.diet === v} onClick={() => save({ diet: v })} className={`rounded-lg border-2 p-4 text-left transition-colors ${user.diet === v ? "border-aubergine bg-aubergine text-steel" : "border-rim bg-steel hover:border-aubergine"}`}><span className="block text-lg font-bold">{t}</span><span className={user.diet === v ? "text-steel/80" : "text-aubergine-soft"}>{d}</span></button>)}
        </div>
      </Part>

      <Part title="Allergies" note="Dishes that list any of these can't be added to your cart.">
        <div className="flex flex-wrap gap-2.5">{(places?.tracked_allergens ?? []).map((a) => <button key={a} className="chip capitalize" aria-pressed={user.allergens.includes(a)} onClick={() => flip(a)}>{words(a)}</button>)}</div>
        {user.untracked_allergens.length > 0 && (
          <div className="mt-5 max-w-2xl border-l-4 border-chilli pl-4"><p>Menus here don't record {user.untracked_allergens.map(words).join(", ")}, so no dish can be confirmed safe and nothing can be ordered while it is on your profile. Ask restaurants directly.</p>
            <div className="mt-2 flex flex-wrap gap-2">{user.untracked_allergens.map((a) => <button key={a} className="chip" onClick={() => flip(a)}>Remove {words(a)}</button>)}</div></div>
        )}
        <form className="mt-5 flex max-w-md gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); if (other.trim()) void save({ allergens: [...user.allergens, other.trim()] }).then(() => setOther("")); }}>
          <input className="field" aria-label="Another allergy" placeholder="Something else, like sesame" value={other} onChange={(e) => setOther(e.target.value)} maxLength={40} /><button className="btn btn-line">Add</button>
        </form>
      </Part>

      <Part title="Usual budget" note="Genie leans towards dishes within this and tells you when an order goes over.">
        <form className="flex max-w-xs items-center gap-2" onSubmit={(e) => { e.preventDefault(); void save({ default_budget: budget ? Number(budget) : null }); }}>
          <span className="text-xl">₹</span><input className="field" type="number" min={1} max={100000} inputMode="numeric" aria-label="Budget per order in rupees" placeholder="No budget" value={budget} onChange={(e) => setBudget(e.target.value)} /><button className="btn btn-line">Save</button>
        </form>
      </Part>

      <Part title="Delivery address" id="address" note="Delivery times are worked out from this location.">
        <div className="grid max-w-2xl gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-1.5">City<select className="field" value={user.city} onChange={(e) => save({ city: e.target.value })}>{places?.cities.map((c) => <option key={c.name}>{c.name}</option>)}</select></label>
            <label className="grid gap-1.5">Area<select className="field" value={city?.localities.find((l) => l.lat === user.lat && l.lng === user.lng)?.name ?? ""} onChange={(e) => { const l = city!.localities.find((x) => x.name === e.target.value)!; void save({ lat: l.lat, lng: l.lng, address_line: `${l.name}, ${user.city}` }); }}><option value="" disabled>Your own location</option>{city?.localities.map((l) => <option key={l.name}>{l.name}</option>)}</select></label>
          </div>
          <form className="grid gap-1.5" onSubmit={(e) => { e.preventDefault(); void save({ address_line: address }); }}><label htmlFor="line">House, street and area</label><div className="flex gap-2"><input id="line" className="field" value={address} onChange={(e) => setAddress(e.target.value)} minLength={3} maxLength={240} required /><button className="btn btn-line">Save</button></div></form>
          <button className="link inline-flex w-fit items-center gap-1.5" onClick={here}><LocateFixed className="size-4" aria-hidden />Use my current location</button>
        </div>
      </Part>
      <Memory />
      <Connect />
    </div>
  );
}

function Part({ title, note, id, children }: { title: string; note?: string; id?: string; children: React.ReactNode }) {
  return <section id={id} className="mt-12 grid gap-x-12 gap-y-4 border-t-2 border-aubergine pt-6 lg:grid-cols-[17rem_1fr]"><div><h2 className="display text-3xl">{title}</h2>{note && <p className="mt-2 text-aubergine-soft">{note}</p>}</div><div className="min-w-0">{children}</div></section>;
}

function Memory() {
  const { user, setUser, toast } = useStore();
  const { data, reload } = useLoad(`${user?.memory_enabled}`, () => api<{ enabled: boolean; usuals: Usual[] }>("/memory"));
  return (
    <Part title="What Genie remembers" note="Only your past orders here, used for “my usual”.">
      {data?.enabled === false ? <p>Memory is off.</p> : data?.usuals.length ? <ul className="max-w-2xl">{data.usuals.map((u, i) => <li key={i} className="border-b border-rim py-2.5"><span className="font-semibold">{u.restaurant_name}</span>: {u.items.map((x) => `${x.quantity} × ${x.name}`).join(", ")} <span className="text-aubergine-soft">({u.times === 1 ? "once" : `${u.times} times`})</span></li>)}</ul> : <p>Nothing yet. It starts after your first order.</p>}
      <div className="mt-5 flex flex-wrap gap-3">
        <button className="btn btn-line" onClick={async () => { setUser(await api<User>("/me", { method: "PATCH", body: { memory_enabled: !user!.memory_enabled } })); }}>{user!.memory_enabled ? "Turn memory off" : "Turn memory on"}</button>
        {!!data?.usuals.length && <button className="btn btn-line" onClick={async () => { await api("/memory", { method: "DELETE" }); reload(); toast("Forgotten. Your order history is unchanged."); }}>Forget past orders</button>}
      </div>
    </Part>
  );
}

function Connect() {
  const { toast } = useStore();
  const [made, setMade] = useState<{ token: string; mcp_url: string } | null>(null);
  const { data, reload } = useLoad("tokens", () => api<{ id: string; label: string; expires_at: string }[]>("/tokens"));
  const create = async () => { try { setMade(await api("/tokens", { body: { label: "My assistant" } })); reload(); } catch (e) { toast((e as ApiError).message, true); } };
  const config = made && JSON.stringify({ mcpServers: { twiggy: { url: made.mcp_url, headers: { Authorization: `Bearer ${made.token}` } } } }, null, 2);
  return (
    <Part title="Use another assistant" id="connect" note="Order from any assistant that supports MCP. The same rules apply there.">
      <button className="btn btn-ink" onClick={create}>Create access token</button>
      {config && (
        <div className="mt-5 max-w-2xl"><p>Copy this now. The token is shown only once, and anyone who has it can use your cart.</p>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-aubergine p-4 text-[0.95rem] text-cardamom">{config}</pre>
          <button className="btn btn-line mt-3" onClick={() => navigator.clipboard.writeText(config).then(() => toast("Copied"), () => toast("Select the text and copy it yourself.", true))}>Copy settings</button></div>
      )}
      <ul className="mt-5 max-w-2xl">{data?.map((t) => <li key={t.id} className="flex items-center justify-between gap-4 border-b border-rim py-2.5"><span>{t.label} <span className="text-aubergine-soft">until {new Date(t.expires_at).toLocaleDateString("en-IN", { day: "numeric", month: "long" })}</span></span><button className="link" onClick={async () => { await api(`/tokens/${t.id}`, { method: "DELETE" }); reload(); toast("Access removed"); }}>Remove access</button></li>)}</ul>
    </Part>
  );
}
