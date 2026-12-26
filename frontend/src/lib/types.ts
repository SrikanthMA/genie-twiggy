export type Dish = {
  id: string; name: string; veg_type: "veg" | "egg" | "nonveg"; jain_friendly: boolean; spice_level: number;
  allergens: string[]; price: number; prep_minutes: number; eta_minutes: number; rating: number; compatible: boolean; conflicts: string[];
};
export type Restaurant = {
  id: string; name: string; city: string; cuisine: string; rating: number; is_open: boolean; open_hours: string;
  price_band: number; distance_km: number; eta_minutes: number; description: string; description_filtered: boolean;
  delivers: boolean;
};
export type Hit = Restaurant & { price_from: number; matching_dish_count: number; dishes: Dish[] };
export type Search = { city: string; count: number; restaurants: Hit[]; excluded_for_safety: number; excluded_reasons: string[]; note: string | null };
export type Menu = { restaurant: Restaurant; dishes: Dish[]; note: string | null };
export type CartLine = {
  dish_id: string; name: string; veg_type: Dish["veg_type"]; spice_level: number; unit_price: number; quantity: number;
  line_total: number; added_by: Record<string, number>;
};
export type Cart = {
  restaurant_id: string | null; restaurant_name: string | null; items: CartLine[]; item_count: number; total: number;
  eta_minutes: number | null; budget: number | null; over_budget: boolean; extra_allergens: string[]; group_code: string | null; message: string | null;
};
export type Preview = {
  confirmation_id: string; expires_at: string; expires_in_seconds: number; cart: Cart; total: number; eta_minutes: number;
  delivery_address: string; warnings: string[]; requires_high_value_approval: boolean; requires_budget_approval?: boolean;
};
export type Status = "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
export type Order = {
  order_id: string; status: Status; restaurant_id: string; restaurant_name: string;
  items: { dish_id: string; name: string; unit_price: number; quantity: number }[]; total: number; eta_minutes: number;
  delivery_address: string; placed_at: string; timeline: { status: Status; at: string }[]; can_cancel: boolean;
};
export type User = {
  id: string; email: string | null; name: string; diet: string; allergens: string[]; untracked_allergens: string[];
  default_budget: number | null; city: string; address_line: string; lat: number; lng: number; memory_enabled: boolean;
};
export type Option = {
  dish_id: string; name: string; price: number; spice_level: number; veg_type: Dish["veg_type"]; eta_minutes: number;
  rating: number; restaurant_id: string; restaurant_name: string; reason: string; distance_km: number;
};
export type Usual = { restaurant_id: string; restaurant_name: string; times: number; items: { dish_id: string; name: string; quantity: number }[] };
export type Card =
  | { kind: "options"; data: Option[] }
  | { kind: "preview"; data: Preview }
  | { kind: "high_value"; data: { total: number; confirmation_id: string; budget?: number } }
  | { kind: "order"; data: Order }
  | { kind: "all"; data: { query: string; total: number; restaurants: number; max_price: number | null; groups: { name: string; items: Option[] }[] } };
export type Trace = { name: string; args: Record<string, unknown>; ok: boolean; ms: number; summary: string };
export type Places = { cities: { name: string; localities: { name: string; lat: number; lng: number }[] }[]; cuisines: string[]; tracked_allergens: string[]; cuisines_by_city?: Record<string, string[]> };
