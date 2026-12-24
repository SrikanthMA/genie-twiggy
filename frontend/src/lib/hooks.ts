import { useEffect, useState } from "react";

type Load<T> = { data: T | null; error: string | null; reload: () => void };

/** Fetch when `key` changes. Keeps the previous result on screen while the next one loads. */
export function useLoad<T>(key: string | null, load: () => Promise<T>): Load<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [n, setN] = useState(0);
  useEffect(() => {
    if (key === null) return;
    let live = true;
    load().then((d) => { if (live) { setData(d); setError(null); } }, (e: Error) => live && setError(e.message));
    return () => { live = false; };
    // `load` is described completely by `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, n]);
  return { data, error, reload: () => setN((x) => x + 1) };
}
