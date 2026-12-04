import { useCallback, useSyncExternalStore } from "react";
import { ApiError } from "@/api/client";
import type { TextOrigin, TextStreamEvent } from "@/api/types";
import { errorMessage } from "@/lib/errorMessage";

/** Un texto del LLM que llega a trozos (la explicación o el sustento), con sus cifras si tiene. */
export type LiveText<Facts> = {
  text: string;
  facts: Facts | null;
  origin: TextOrigin | null;
  /** Todavía llegan trozos (o se espera el respaldo sin streaming). */
  writing: boolean;
  error: string | null;
};

/** De dónde sale el texto: el stream y, si el stream falla, el endpoint sin streaming. */
export type LiveTextSource<Facts> = {
  stream: (onEvent: (event: TextStreamEvent<Facts>) => void, signal: AbortSignal) => Promise<void>;
  fallback: () => Promise<{ text: string; origin: TextOrigin; facts: Facts | null }>;
};

// Errores en los que pedirlo sin streaming daría lo mismo: sesión, permisos o datos inválidos.
const FINAL_STATUSES = new Set([400, 401, 403, 413, 422]);

class Entry<Facts> {
  state: LiveText<Facts> = { text: "", facts: null, origin: null, writing: true, error: null };
  readonly controller = new AbortController();
  /** El asesor ya lo abrió: al volver se muestra sin pedirlo de nuevo. */
  opened = false;

  constructor(private readonly notify: () => void) {}

  set(patch: Partial<LiveText<Facts>>) {
    this.state = { ...this.state, ...patch };
    this.notify();
  }
}

/**
 * Textos del LLM recordados por llave (el mismo cuerpo que se envía), para no pedir dos veces lo
 * mismo: la precarga y la pantalla que lo muestra comparten el mismo stream. Se recuerdan hasta
 * `maxEntries` textos terminados; uno que falló no se recuerda, para poder reintentarlo.
 */
export class LiveTexts<Facts> {
  private readonly entries = new Map<string, Entry<Facts>>();
  private readonly listeners = new Map<string, Set<() => void>>();

  constructor(private readonly maxEntries: number) {}

  /** Arranca el texto si no existe (o si falló); si ya está en camino o listo, no hace nada. */
  start(key: string, source: () => LiveTextSource<Facts>) {
    const known = this.entries.get(key);
    if (known && !known.state.error) return;
    const entry = new Entry<Facts>(() => this.notify(key));
    this.entries.set(key, entry);
    this.evict();
    this.notify(key);
    void this.run(entry, source());
  }

  /** Cancela un texto que todavía se está escribiendo (p. ej. si cambió la solicitud). */
  cancel(key: string) {
    const entry = this.entries.get(key);
    if (!entry?.state.writing) return;
    entry.controller.abort();
    this.entries.delete(key);
    this.notify(key);
  }

  markOpened(key: string) {
    const entry = this.entries.get(key);
    if (entry) entry.opened = true;
  }

  isOpened(key: string) {
    return this.entries.get(key)?.opened ?? false;
  }

  subscribe(key: string, listener: () => void) {
    const listeners = this.listeners.get(key) ?? new Set();
    listeners.add(listener);
    this.listeners.set(key, listeners);
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) this.listeners.delete(key);
    };
  }

  get(key: string): LiveText<Facts> | undefined {
    return this.entries.get(key)?.state;
  }

  private notify(key: string) {
    this.listeners.get(key)?.forEach((listener) => listener());
  }

  private evict() {
    for (const [key, entry] of this.entries) {
      if (this.entries.size <= this.maxEntries) return;
      // Solo se olvidan textos terminados que nadie está mirando.
      if (!entry.state.writing && !this.listeners.has(key)) this.entries.delete(key);
    }
  }

  private async run(entry: Entry<Facts>, source: LiveTextSource<Facts>) {
    const { signal } = entry.controller;
    let finished = false;
    const onEvent = (event: TextStreamEvent<Facts>) => {
      if (signal.aborted) return;
      switch (event.event) {
        case "facts":
          entry.set({ facts: event.data });
          break;
        case "delta":
          entry.set({ text: entry.state.text + event.data.text });
          break;
        case "replace":
          entry.set({ text: event.data.text });
          break;
        case "done":
          finished = true;
          entry.set({ text: event.data.text, origin: event.data.origin, writing: false });
          break;
      }
    };
    try {
      await source.stream(onEvent, signal);
      if (finished) return;
    } catch (error) {
      if (signal.aborted || finished) return;
      if (error instanceof ApiError && FINAL_STATUSES.has(error.status)) {
        entry.set({ writing: false, error: errorMessage(error) });
        return;
      }
    }
    // El stream falló o se cortó antes de `done`: se pide como antes, sin streaming.
    try {
      const result = await source.fallback();
      if (!signal.aborted) entry.set({ ...result, writing: false, error: null });
    } catch (error) {
      if (!signal.aborted) entry.set({ writing: false, error: errorMessage(error) });
    }
  }
}

/** El estado del texto de `key` (o `undefined` si todavía no arrancó), al día con cada trozo. */
export function useLiveText<Facts>(texts: LiveTexts<Facts>, key: string) {
  const subscribe = useCallback(
    (listener: () => void) => texts.subscribe(key, listener),
    [texts, key],
  );
  return useSyncExternalStore(subscribe, () => texts.get(key));
}
