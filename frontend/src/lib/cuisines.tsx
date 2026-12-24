import { CakeSlice, CookingPot, Fish, Flame, Leaf, Salad, Sandwich, Soup, Wheat, type LucideIcon } from "lucide-react";

/** How cuisines are shown. The dataset's cuisine on each restaurant stays as it is; "Indian" groups four of them. */
export const INDIAN = ["North Indian", "South Indian", "Biryani", "Street Food"];
export const TOP = ["Indian", "Chinese", "Seafood", "Healthy", "Desserts"];

const ICONS: Record<string, [LucideIcon, string]> = {
  Indian: [Flame, "#b3261e"],
  "North Indian": [Wheat, "#b5672f"],
  "South Indian": [Leaf, "#3f5e2b"],
  Biryani: [CookingPot, "#8f3a1c"],
  "Street Food": [Sandwich, "#c27c0e"],
  Chinese: [Soup, "#a8432b"],
  Seafood: [Fish, "#2e6f8e"],
  Healthy: [Salad, "#3f7a2b"],
  Desserts: [CakeSlice, "#a2456e"],
};

/** A small round badge with the cuisine's icon, in a colour of its own. */
export function CuisineIcon({ cuisine, size = "md", onDark = false }: { cuisine: string; size?: "sm" | "md"; onDark?: boolean }) {
  const found = ICONS[cuisine];
  if (!found) return null;
  const [Icon, colour] = found;
  const box = size === "sm" ? "size-6" : "size-7";
  return (
    <span className={`inline-grid ${box} shrink-0 place-items-center rounded-full`} style={{ backgroundColor: onDark ? "#f6f8f2" : `${colour}1f`, color: colour }} aria-hidden>
      <Icon className={size === "sm" ? "size-3.5" : "size-4"} strokeWidth={2.2} />
    </span>
  );
}
