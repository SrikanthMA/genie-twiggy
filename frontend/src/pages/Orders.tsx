import { Link } from "react-router-dom";
import { api, rupees } from "../lib/api";
import { useLoad } from "../lib/hooks";
import { useStore } from "../lib/store";
import type { Order } from "../lib/types";
import { DishImage } from "../ui/Dish";
import { statusText } from "../ui/OrderTracker";
import { Empty } from "../ui/bits";

export default function Orders() {
  const { user } = useStore();
  const { data, error, reload } = useLoad(user ? user.id : null, () => api<Order[]>("/orders"));
  if (user === null) return <div className="wrap"><Empty title="Log in to see your orders"><Link className="btn btn-ink mt-2" to="/login?next=/orders">Log in</Link></Empty></div>;
  return (
    <div className="wrap pt-6">
      <h1 className="display text-5xl">Your orders</h1>
      {error && <p className="mt-6">{error} <button className="link" onClick={reload}>Try again</button></p>}
      {data?.length === 0 && <Empty title="No orders yet">Tell Genie what you feel like and your first order will show here. <br /><Link className="btn btn-saffron mt-5" to="/genie">Ask Genie</Link></Empty>}
      <ul className="mt-8">
        {data?.map((o) => (
          <li key={o.order_id}><Link to={`/orders/${o.order_id}`} className="group flex items-center gap-5 border-t border-rim py-5">
            <DishImage name={o.items[0].name} width={320} decorative className="size-20 shrink-0 rounded-lg" />
            <span className="min-w-0 flex-1"><span className="block text-xl font-bold group-hover:underline">{o.restaurant_name}</span><span className="block truncate text-aubergine-soft">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</span><span>{statusText[o.status]}</span></span>
            <span className="text-right"><span className="block text-xl font-bold">{rupees(o.total)}</span><span className="text-aubergine-soft">{new Date(o.placed_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</span></span>
          </Link></li>
        ))}
      </ul>
    </div>
  );
}
