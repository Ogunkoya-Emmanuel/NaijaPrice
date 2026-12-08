// Price watchlist, saved in this browser (no account needed).
// "Tell me when beans drops below N1,300" - checked every time the dashboard opens.
import { useCallback, useEffect, useState } from "react";

export interface WatchItem {
  commodity_id: number;
  name: string;
  unit?: string;
  target: number; // alert when the price is at or below this
  created: string;
}

const KEY = "naijaprice_watchlist";
const EVENT = "naijaprice-watchlist-change";

function read(): WatchItem[] {
  try {
    const raw = localStorage.getItem(KEY);
    const list = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function write(list: WatchItem[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    /* storage blocked (private mode) - watchlist just won't persist */
  }
  window.dispatchEvent(new Event(EVENT));
}

export function useWatchlist() {
  const [items, setItems] = useState<WatchItem[]>(read);

  useEffect(() => {
    const sync = () => setItems(read());
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", sync); // other tabs
    return () => {
      window.removeEventListener(EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const add = useCallback((item: Omit<WatchItem, "created">) => {
    const others = read().filter((w) => w.commodity_id !== item.commodity_id);
    write([...others, { ...item, created: new Date().toISOString() }]);
  }, []);

  const remove = useCallback((commodityId: number) => {
    write(read().filter((w) => w.commodity_id !== commodityId));
  }, []);

  return { items, add, remove, get: (id: number) => items.find((w) => w.commodity_id === id) };
}
