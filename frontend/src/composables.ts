// Small shared pieces of the pages.
import { ref } from "vue";

/** Busy, error and "saved" state around an action; `run` returns the action's result, or undefined on error (check
 * `error` when the action itself returns nothing). */
export function useAction() {
  const busy = ref(false);
  const error = ref<unknown>(null);
  const done = ref(false);
  async function run<T>(work: () => Promise<T>): Promise<T | undefined> {
    busy.value = true;
    error.value = null;
    done.value = false;
    try {
      const result = await work();
      done.value = true;
      return result;
    } catch (err) {
      error.value = err;
      return undefined;
    } finally {
      busy.value = false;
    }
  }
  return { busy, error, done, run };
}

/** The keys of `next` whose values differ from `before`: send only what changed. */
export function changed<T extends object>(before: T, next: T): Partial<T> {
  const out: Partial<T> = {};
  for (const key of Object.keys(next) as (keyof T)[]) {
    if (JSON.stringify(next[key]) !== JSON.stringify(before[key])) out[key] = next[key];
  }
  return out;
}

/** Runs `load` a short pause after the last call, and keeps only the newest answer (a late older one is dropped):
 * search as you type with one request per pause. */
export function useLatest<T>(load: () => Promise<T>, apply: (value: T) => void, pause = 180) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let asked = 0;
  const error = ref<unknown>(null);
  async function now(): Promise<void> {
    const mine = ++asked;
    try {
      const value = await load();
      if (mine === asked) {
        error.value = null;
        apply(value);
      }
    } catch (err) {
      if (mine === asked) error.value = err;
    }
  }
  function soon(): void {
    clearTimeout(timer);
    timer = setTimeout(() => void now(), pause);
  }
  return { now, soon, error };
}
