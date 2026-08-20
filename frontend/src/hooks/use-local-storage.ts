"use client";

import { useCallback, useSyncExternalStore } from "react";

// Every localStorage-backed setting (role, curator name, catalog column visibility, ...)
// can be read by more than one mounted component at once (e.g. the sidebar and the
// Settings page both read the active role). Plain useState-per-instance can't see writes
// from a sibling instance, so this keeps one cached value + subscriber list per key and
// notifies every subscriber on write, via useSyncExternalStore.
const cache = new Map<string, string | null>();
const listeners = new Map<string, Set<() => void>>();

function readRaw(key: string): string | null {
  if (!cache.has(key)) {
    cache.set(key, typeof window === "undefined" ? null : window.localStorage.getItem(key));
  }
  return cache.get(key) ?? null;
}

function writeRaw(key: string, raw: string) {
  cache.set(key, raw);
  window.localStorage.setItem(key, raw);
  for (const listener of listeners.get(key) ?? []) listener();
}

function subscribe(key: string, listener: () => void) {
  let set = listeners.get(key);
  if (!set) {
    set = new Set();
    listeners.set(key, set);
  }
  set.add(listener);
  return () => set.delete(listener);
}

function getServerSnapshot(): null {
  return null;
}

export function useLocalStorageValue<T>(key: string, fallback: T, parse: (raw: string) => T, serialize: (value: T) => string) {
  const raw = useSyncExternalStore(
    (listener) => subscribe(key, listener),
    () => readRaw(key),
    getServerSnapshot,
  );

  const value = (() => {
    if (raw === null) return fallback;
    try {
      return parse(raw);
    } catch {
      return fallback;
    }
  })();

  const set = useCallback((next: T) => writeRaw(key, serialize(next)), [key, serialize]);

  return [value, set] as const;
}

export function useLocalStorageString(key: string, fallback: string) {
  return useLocalStorageValue(key, fallback, (raw) => raw, (v) => v);
}

export function useLocalStorageNumber(key: string, fallback: number) {
  return useLocalStorageValue(
    key,
    fallback,
    (raw) => {
      const parsed = Number(raw);
      return Number.isFinite(parsed) ? parsed : fallback;
    },
    (v) => String(v),
  );
}
