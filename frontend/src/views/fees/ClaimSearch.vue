<script setup lang="ts">
// Pick a claim by typing part of the payer's name (searched on the server, a few hits at a time): for bookings of a
// bank statement without a sure match. `payer` keeps the hits to one payer (the parts of a split booking).
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import { useLatest } from "../../composables";
import { formatDay } from "../../dates";
import { money } from "../../money";
import type { Claim } from "./payments";
import { periodLabel } from "./payments";

const props = defineProps<{ modelValue: number | null; label: string; initial?: string; payer?: number | null; returns?: boolean }>();
const emit = defineEmits<{ "update:modelValue": [number | null]; picked: [Claim | null] }>();
const { t, locale } = useI18n();
const query = ref("");
const hits = ref<Claim[]>([]);
const chosen = ref<string>(props.initial ?? "");
const day = (iso: string) => formatDay(iso, locale.value);
const search = useLatest(
  () =>
    api.get<{ items: Claim[] }>("/payments/claims", {
      state: "all",
      q: query.value.trim(),
      member_id: props.payer ?? undefined,
      limit: 15,
    }),
  (page) => {
    hits.value = page.items.filter((c) =>
      props.returns ? c.method === "sepa" && ["paid", "expected", "credit"].includes(c.state) : !["paid", "written_off", "carried"].includes(c.state),
    );
  },
);
watch(query, (q) => (q.trim() || props.payer ? search.soon() : (hits.value = [])));
watch(
  () => props.payer,
  () => props.payer && search.soon(),
  { immediate: true },
);
function pick(c: Claim | null): void {
  chosen.value = c ? `${c.payer_name} · ${periodLabel(c, day)} · ${money(c.open_cents, locale.value)}` : "";
  emit("update:modelValue", c?.item_id ?? null);
  emit("picked", c);
  hits.value = [];
  query.value = "";
}
</script>

<template>
  <div class="claim-search">
    <p v-if="modelValue && chosen" class="chosen">
      <span class="text">{{ chosen }}</span>
      <button type="button" class="link" @click="pick(null)">{{ t("common.change") }}</button>
    </p>
    <template v-else>
      <input v-model="query" type="search" :aria-label="label" :placeholder="t('payments.import.searchClaim')" />
      <ul v-if="hits.length" class="hits">
        <li v-for="c in hits" :key="c.item_id">
          <button type="button" class="link" @click="pick(c)">{{ c.payer_name }} · {{ periodLabel(c, day) }} · {{ money(c.open_cents, locale) }}</button>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.claim-search input {
  width: 100%;
  min-width: 0;
}
.hits {
  margin: 4px 0 0;
  padding: 0;
  list-style: none;
}
.chosen {
  margin: 0;
}
.text,
.hits button {
  overflow-wrap: anywhere;
  text-align: left;
}
button.link {
  border: 0;
  background: none;
  padding: 0 4px;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
