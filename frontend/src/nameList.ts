// A list of names in a text field, one per line: the shipped keys stand there in the reader's language, as everywhere
// else in the app, and become the keys again when they are saved; the club's own names stay as written.
import { ref, type Ref, watch } from "vue";

const fold = (name: string) => name.toLowerCase();

export function useNameList(keys: readonly string[], label: (value: string) => string, locale: Ref<string>) {
  const text = ref("");
  let shown = new Map<string, string>(); // as shown (without regard to case) → key

  /** Put stored values into the field. */
  function show(stored: readonly string[]): void {
    shown = new Map(keys.map((key) => [fold(label(key)), key]));
    text.value = stored.map(label).join("\n");
  }
  /** What the field says now, as it is stored: each name once, empty lines left out. */
  function values(): string[] {
    const names = text.value.split("\n").map((line) => line.trim()).filter(Boolean);
    return [...new Set(names.map((name) => shown.get(fold(name)) ?? name))];
  }
  watch(locale, () => show(values())); // the language changed while the page is open: what is typed stays
  return { text, show, values };
}
