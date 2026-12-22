// Whose page shows: chosen in WhoSelect, kept in the address (?person=), so going back and reloading stay with them.
import { computed, type WritableComputedRef } from "vue";
import { useRoute, useRouter } from "vue-router";

import type { PersonRef } from "./types";

export function useWho(people: () => PersonRef[]): WritableComputedRef<number> {
  const route = useRoute();
  const router = useRouter();
  return computed({
    get: () => people().find((p) => String(p.id) === route.query.person)?.id ?? people()[0]?.id ?? 0,
    set: (id: number) => void router.replace({ query: { person: id } }),
  });
}
