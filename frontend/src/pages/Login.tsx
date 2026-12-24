import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useStore } from "../lib/store";
import type { User } from "../lib/types";
import { DishImage } from "../ui/Dish";

export default function Login() {
  const { setUser, city, places } = useStore();
  const [params] = useSearchParams();
  const go = useNavigate();
  const [join, setJoin] = useState(params.has("new"));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // Only paths on this site, so a crafted link can't send people elsewhere after login.
  const asked = params.get("next") ?? "/";
  const next = /^\/(?![/\\])/.test(asked) ? asked : "/";

  const enter = async (path: string, body: object, to = next) => {
    setBusy(true); setError("");
    try { setUser(await api<User>(path, { body })); go(to, { replace: true }); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    if (join) void enter("/auth/signup", f, next === "/" ? "/profile" : next);
    else void enter("/auth/login", f);
  };
  return (
    <div className="wrap grid gap-12 pt-8 lg:grid-cols-[minmax(0,27rem)_1fr]">
      <div>
        <h1 className="display text-5xl">{join ? "Create your account" : "Log in"}</h1>
        <form onSubmit={submit} className="mt-7 grid gap-4">
          {join && <label className="grid gap-1.5">Your name<input name="name" required maxLength={80} autoComplete="name" className="field" /></label>}
          <label className="grid gap-1.5">Email<input name="email" type="email" required autoComplete="email" className="field" /></label>
          <label className="grid gap-1.5">Password<input name="password" type="password" required minLength={join ? 8 : 1} maxLength={128} autoComplete={join ? "new-password" : "current-password"} className="field" />{join && <span className="text-[0.95rem] text-aubergine-soft">At least 8 characters</span>}</label>
          {join && <label className="grid gap-1.5">City<select name="city" defaultValue={city} className="field">{places?.cities.map((c) => <option key={c.name}>{c.name}</option>)}</select></label>}
          {error && <p role="alert" className="border-l-4 border-chilli pl-3">{error}</p>}
          <button className="btn btn-ink mt-1 text-lg" disabled={busy}>{join ? "Create account" : "Log in"}</button>
        </form>
        <p className="mt-5">{join ? "Already have an account?" : "New here?"} <button className="link font-semibold" onClick={() => { setJoin(!join); setError(""); }}>{join ? "Log in" : "Create an account"}</button></p>
        <div className="mt-8 border-t border-rim pt-6"><p>Just looking? Use a guest account with no email. It lasts a week.</p><button className="btn btn-line mt-3" disabled={busy} onClick={() => enter("/auth/demo", { city })}>Continue as guest</button></div>
      </div>
      <DishImage name="Veg Thali" width={960} decorative eager className="hidden min-h-[34rem] rounded-lg lg:block" />
    </div>
  );
}
