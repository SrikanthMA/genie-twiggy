import { PHOTOS } from "../ui/Dish";

export default function Credits() {
  return (
    <div className="wrap pt-6">
      <h1 className="display text-5xl">Photo credits</h1>
      <p className="mt-4 max-w-2xl text-lg">Photos come from Wikimedia Commons under open licences. They show the kind of dish, not the plate a restaurant will send. Paneer Biryani uses a photo of a vegetable biryani.</p>
      <ul className="mt-8 grid gap-x-10 sm:grid-cols-2">
        {Object.entries(PHOTOS).map(([dish, p]) => <li key={dish} className="border-t border-rim py-2.5"><a className="link font-semibold" href={`https://commons.wikimedia.org/wiki/File:${encodeURIComponent(p.file)}`}>{dish}</a><span className="block text-aubergine-soft">{p.by}, {p.licence}</span></li>)}
      </ul>
    </div>
  );
}
