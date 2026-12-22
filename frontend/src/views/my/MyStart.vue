<script setup lang="ts">
// The start of the members' area: whose data is here, what is next, short blocks of other modules (parts.ts), and the
// hint that a password can be chosen.
import { defineAsyncComponent } from "vue";
import { useI18n } from "vue-i18n";

import DateRow from "./DateRow.vue";
import { PARTS } from "./parts";
import type { Start } from "./types";

const props = defineProps<{ start: Start }>();
const { t } = useI18n();
const blocks = Object.entries(props.start.parts).flatMap(([key, ids]) => {
  const block = PARTS[key]?.block;
  return block ? [{ key, is: defineAsyncComponent(block), people: props.start.people.filter((p) => ids.includes(p.id)) }] : [];
});
</script>

<template>
  <div class="stack">
    <h1 class="wrap">{{ t("my.hello", [start.first_name]) }}</h1>
    <component :is="b.is" v-for="b in blocks" :key="b.key" :people="b.people" />
    <section v-if="start.dates" class="card stack">
      <h2>{{ t("my.nextDates") }}</h2>
      <DateRow v-for="d in start.next_dates" :key="d.id" :date="d" short />
      <p v-if="!start.next_dates.length" class="muted">{{ t("my.noDates") }}</p>
      <RouterLink v-else :to="{ name: 'my', params: { tab: 'dates' } }">{{ t("my.allDates") }}</RouterLink>
    </section>
    <section class="card stack">
      <h2>{{ t("my.people") }}</h2>
      <ul class="people">
        <li v-for="p in start.people" :key="p.id">
          <span class="wrap">{{ p.first_name }} {{ p.last_name }}<span v-if="p.me && start.people.length > 1" class="muted"> ({{ t("my.me") }})</span></span>
          <RouterLink :to="{ name: 'my', params: { tab: 'data' }, query: { person: p.id } }">{{ t("my.show") }}</RouterLink>
        </li>
      </ul>
    </section>
    <p v-if="start.can_login && !start.password" class="note">
      {{ t("my.pickPassword") }} <RouterLink :to="{ name: 'my', params: { tab: 'access' } }">{{ t("my.choosePassword") }}</RouterLink>
    </p>
  </div>
</template>

<style scoped>
.people {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 2px 16px;
}
.wrap {
  overflow-wrap: anywhere;
  min-width: 0;
}
</style>
