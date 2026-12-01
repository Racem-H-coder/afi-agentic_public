import { useEffect, useState } from "react";

/** Calls `load` on mount, then every `ms`. `down` is true when the last call failed. `load` must be stable. */
export function usePolling<T>(load: () => Promise<T>, ms = 30000) {
  const [data, setData] = useState<T | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    let alive = true;
    const ping = () =>
      load()
        .then((d) => alive && (setData(d), setDown(false)))
        .catch(() => alive && setDown(true));
    ping();
    const id = setInterval(ping, ms);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [load, ms]);
  return { data, down };
}
