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
