import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { CuisineIcon } from "../lib/cuisines";
import { DishImage } from "./Dish";

/** One real dish stands for each of the dataset's eight cuisines; the middle bowl opens all four Indian kitchens. */
const BOWLS: [cuisine: string, dish: string][] = [
  ["Biryani", "Hyderabadi Chicken Biryani"], ["South Indian", "Idli Sambar"], ["Street Food", "Pani Puri"], ["Seafood", "Prawn Curry"],
  ["Chinese", "Veg Hakka Noodles"], ["Healthy", "Quinoa Salad"], ["Desserts", "Gulab Jamun"], ["North Indian", "Dal Makhani"],
];

/**
 * The masala dabba: a steel spice box with a bowl for each kitchen. Pick a bowl to see who cooks it.
 * It arrives with a quarter turn, the bowls drop in one after another, then the box keeps turning very slowly
 * while each bowl turns back the other way so its label stays upright. Pointing at it or tabbing into it stops the turn.
 */
export function Dabba() {
  return (
    <motion.nav aria-label="Browse by cuisine" className="dabba spun relative mx-auto aspect-square overflow-clip w-full max-w-[36rem] rounded-full p-[4%] shadow-lift"
      initial={{ opacity: 0, scale: 0.86, rotate: -40 }} animate={{ opacity: 1, scale: 1, rotate: 0 }} transition={{ duration: 1.2, ease: [0.2, 0.8, 0.2, 1], delay: 0.15 }}>
      <div className="dabba-turn relative size-full rounded-full bg-[#d4dac9] shadow-[inset_0_10px_30px_rgb(42_18_48/0.35)]">
        <Bowl cuisine="Indian" label="All Indian" dish="Veg Thali" size={31} x={50} y={50} delay={1.25} />
        {BOWLS.map(([cuisine, dish], i) => {
          const t = (i / BOWLS.length) * Math.PI * 2 - Math.PI / 2;
          return <Bowl key={cuisine} cuisine={cuisine} dish={dish} size={25.5} x={50 + Math.cos(t) * 35.5} y={50 + Math.sin(t) * 35.5} delay={0.55 + i * 0.09} />;
        })}
      </div>
    </motion.nav>
  );
}

function Bowl({ cuisine, label, dish, size, x, y, delay }: { cuisine: string; label?: string; dish: string; size: number; x: number; y: number; delay: number }) {
  return (
    <motion.div className="absolute" style={{ width: `${size}%`, height: `${size}%`, left: `${x - size / 2}%`, top: `${y - size / 2}%` }}
      initial={{ scale: 0, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 320, damping: 15, delay }}
      whileHover={{ scale: 1.07, zIndex: 5 }} whileTap={{ scale: 0.98 }}>
      <div className="dabba-unturn size-full">
      <Link to={`/explore?cuisine=${encodeURIComponent(cuisine)}`} className="spun group block size-full rounded-full p-[5%] shadow-[0_8px_18px_-6px_rgb(42_18_48/0.6)] focus-visible:rounded-full">
        <span className="relative block size-full overflow-hidden rounded-full">
          <DishImage name={dish} width={320} eager decorative className="size-full rounded-full transition-transform duration-500 group-hover:scale-110" />
          <span className="absolute inset-0 rounded-full bg-[linear-gradient(transparent_35%,rgb(42_18_48/0.82)_88%)]" />
          <span className="absolute inset-x-0 bottom-[11%] flex flex-col items-center gap-[0.2em] px-1 text-center text-[clamp(0.62rem,2.4vw,0.98rem)] font-semibold leading-[1.05] text-steel lg:text-[clamp(0.7rem,1.15vw,0.98rem)]"><span className="scale-[0.8] sm:scale-90"><CuisineIcon cuisine={cuisine} size="sm" onDark /></span>{label ?? cuisine}</span>
        </span>
      </Link>
      </div>
    </motion.div>
  );
}
