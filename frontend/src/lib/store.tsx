import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, api, tool } from "./api";
import type { Cart, Places, User } from "./types";

type Toast = { id: number; text: string; bad?: boolean };
type Store = {
  user: User | null | undefined; // undefined while we find out
  setUser: (u: User | null) => void;
  city: string;
  setCity: (c: string) => void;
  places: Places | null;
  cart: Cart | null;
  setCart: (c: Cart) => void;
  refreshCart: () => Promise<void>;
  /** Change the cart through the add_to_cart MCP tool. Returns false if it was refused. */
  changeCart: (args: { dish_id: string; quantity?: number; mode?: "add" | "set"; replace_cart?: boolean }) => Promise<boolean>;
  replaceAsk: { dish_id: string; message: string } | null;
  setReplaceAsk: (a: Store["replaceAsk"]) => void;
  toasts: Toast[];
  toast: (text: string, bad?: boolean) => void;
};

const Ctx = createContext<Store>(null!);
export const useStore = () => useContext(Ctx);

const remembered = () => { try { return localStorage.getItem("city") ?? "Bengaluru"; } catch { return "Bengaluru"; } };

export function StoreProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null | undefined>(undefined);
  const [visitorCity, setVisitorCity] = useState(remembered);
  const [places, setPlaces] = useState<Places | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [replaceAsk, setReplaceAsk] = useState<Store["replaceAsk"]>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback((text: string, bad = false) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, text, bad }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), bad ? 6500 : 3200);
  }, []);

  const refreshCart = useCallback(async () => {
    try { setCart(await tool<Cart>("view_cart")); } catch { /* the panel keeps its last known state */ }
  }, []);

  const setUser = useCallback((u: User | null) => {
    setUserState(u);
    if (u) void refreshCart();
    else setCart(null);
  }, [refreshCart]);

  useEffect(() => {
    api<User>("/me").then(setUser, () => setUserState(null));
    api<Places>("/cities").then(setPlaces, () => {});
  }, [setUser]);

  const setCity = useCallback((c: string) => {
    setVisitorCity(c);
    try { localStorage.setItem("city", c); } catch { /* private mode */ }
  }, []);

  const changeCart = useCallback<Store["changeCart"]>(async (args) => {
    try {
      const next = await tool<Cart>("add_to_cart", args);
      setCart(next);
      if (next.message && args.mode !== "set") toast(next.message);
      return true;
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "DIFFERENT_RESTAURANT") {
        const current = cart?.restaurant_name ?? "another restaurant";
        setReplaceAsk({ dish_id: args.dish_id, message: `Your cart has dishes from ${current}. One order comes from one restaurant.` });
      } else toast(err.message, true);
      return false;
    }
  }, [cart, toast]);

  const value = useMemo<Store>(() => ({
    user, setUser, city: user?.city ?? visitorCity, setCity, places, cart, setCart, refreshCart, changeCart, replaceAsk, setReplaceAsk, toasts, toast,
  }), [user, setUser, visitorCity, setCity, places, cart, refreshCart, changeCart, replaceAsk, toasts, toast]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
