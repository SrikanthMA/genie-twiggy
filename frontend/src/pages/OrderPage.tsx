import { Link, useParams } from "react-router-dom";
import { rupees, tool } from "../lib/api";
import { useLoad } from "../lib/hooks";
import { useStore } from "../lib/store";
import type { Order } from "../lib/types";
import { DishImage } from "../ui/Dish";
import { OrderTracker } from "../ui/OrderTracker";
import { Empty } from "../ui/bits";

export default function OrderPage() {
  const { id } = useParams();
  const { user } = useStore();
  const { data: o, error } = useLoad(user ? `${id}` : null, () => tool<Order>("track_order", { order_id: id }));
  if (error || user === null) return <div className="wrap"><Empty title="Order not found">{error ?? "Log in with the account that placed it."} <Link className="link" to="/orders">Your orders</Link></Empty></div>;
  if (!o) return <div className="wrap py-10"><div className="skeleton h-12 w-72 rounded" /></div>;
  return (
    <div className="wrap grid gap-x-14 gap-y-10 pt-6 lg:grid-cols-[1.4fr_1fr]">
      <div><h1 className="display text-5xl">{o.restaurant_name}</h1><p className="mt-3 text-lg text-aubergine-soft">About {o.eta_minutes} minutes to {o.delivery_address}. This demo runs the clock faster than real life.</p><div className="mt-9"><OrderTracker order={o} /></div></div>
      <div className="self-start rounded-lg bg-steel p-6">
        <DishImage name={o.items[0].name} className="aspect-[16/9] rounded-md" />
        <ul className="mt-4">{o.items.map((i) => <li key={i.dish_id} className="flex justify-between gap-4 py-1.5"><span>{i.quantity} × {i.name}</span><span className="tabular-nums">{rupees(i.unit_price * i.quantity)}</span></li>)}</ul>
        <p className="mt-2 flex justify-between border-t-2 border-aubergine pt-3 text-xl font-bold"><span>Total</span><span>{rupees(o.total)}</span></p>
      </div>
    </div>
  );
}
