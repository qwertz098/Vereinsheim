<script setup lang="ts">
// The calendar page (its address is the club's choice): a list from today (phone-first) or a month grid; per
// department; to subscribe on the phone (webcal link, QR code); every date has its own page, file and short link.
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import EventCard from "../../components/site/EventCard.vue";
import QrCode from "../../components/site/QrCode.vue";
import SiteOccupancy from "../../components/site/SiteOccupancy.vue";
import { todayIso } from "../../dates";
import { modules } from "../../modules";
import { iso, lastDay, monthTitle, weekdays } from "../../site/dates";
import { site } from "../../site/state";
import type { PublicEvent, PublicPage } from "../../site/types";
import { publicBase } from "../../theme";
import WbIcon from "../../components/WbIcon.vue";

defineProps<{ page: PublicPage }>();
const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const view = ref<"list" | "month">("list");
const today = todayIso();
const year = ref(Number(today.slice(0, 4)));
const month = ref(Number(today.slice(5, 7)));
const events = ref<PublicEvent[]>([]);
const error = ref<unknown>(null);
const showSubscribe = ref(false);
const department = computed(() => (typeof route.query.department === "string" ? route.query.department : ""));
const opened = computed(() => Number(route.query.event) || 0);
const departments = computed(() => (site.value?.menu ?? []).flatMap((m) => [m, ...m.children]).filter((m) => m.kind === "department"));
const feed = computed(() => `${publicBase()}/calendar.ics${department.value ? `?department=${encodeURIComponent(department.value)}` : ""}`);
const webcal = computed(() => feed.value.replace(/^https?:/, "webcal:"));

async function load(): Promise<void> {
  error.value = null;
  try {
    const range =
      view.value === "month"
        ? { start: iso(year.value, month.value, 1), end: iso(year.value, month.value, lastDay(year.value, month.value)) }
        : { start: today };
    events.value = (await api.get<{ items: PublicEvent[] }>("/public/homepage/events", { ...range, department: department.value })).items;
    if (opened.value) {
      await nextTick();
      document.getElementById(`event-${opened.value}`)?.scrollIntoView({ block: "center" });
    }
  } catch (err) {
    error.value = err;
  }
}

function moveMonth(by: number): void {
  const m = month.value - 1 + by;
  year.value += Math.floor(m / 12);
  month.value = ((m % 12) + 12) % 12 + 1;
}

const grid = computed(() => {
  const first = new Date(Date.UTC(year.value, month.value - 1, 1)).getUTCDay();
  const lead = (first + 6) % 7; // Monday first
  const days = lastDay(year.value, month.value);
  const cells: { day: number; iso: string; events: PublicEvent[] }[] = [];
  for (let i = 0; i < lead; i++) cells.push({ day: 0, iso: "", events: [] });
  for (let d = 1; d <= days; d++) {
    const day = iso(year.value, month.value, d);
    cells.push({ day: d, iso: day, events: events.value.filter((e) => e.start_date <= day && (e.end_date ?? e.start_date) >= day) });
  }
  return cells;
});
const chosenDay = ref("");
const dayEvents = computed(() => grid.value.find((c) => c.iso === chosenDay.value)?.events ?? []);

watch([view, year, month, department], load, { immediate: true });
</script>

<template>
  <h1>{{ page.title }}</h1>
  <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
  <div v-if="page.html" class="prose" v-html="page.html" />
  <div class="toolbar">
    <div class="switch" role="group" :aria-label="t('site.view')">
      <button type="button" :class="{ primary: view === 'list' }" @click="view = 'list'">{{ t("site.list") }}</button>
      <button type="button" :class="{ primary: view === 'month' }" @click="view = 'month'">{{ t("site.month") }}</button>
    </div>
    <label v-if="departments.length" class="field">
      <span class="sr-only">{{ t("site.department") }}</span>
      <select :value="department" @change="router.replace({ query: { ...route.query, department: ($event.target as HTMLSelectElement).value || undefined } })">
        <option value="">{{ t("site.allDepartments") }}</option>
        <option v-for="d in departments" :key="d.path" :value="d.path">{{ d.title }}</option>
      </select>
    </label>
    <button type="button" :aria-expanded="showSubscribe" @click="showSubscribe = !showSubscribe">{{ t("site.subscribe") }}</button>
  </div>
  <section v-if="showSubscribe" class="card subscribe">
    <p>{{ t("site.subscribeHint") }}</p>
    <div class="subscribe-row">
      <QrCode :text="webcal" :label="t('site.subscribe')" :size="160" />
      <div class="stack">
        <a :href="webcal" class="button primary">{{ t("site.subscribeOpen") }}</a>
        <code class="feed">{{ feed }}</code>
      </div>
    </div>
  </section>
  <ErrorNote :error="error" />
  <template v-if="view === 'list'">
    <EventCard v-for="e in events" :key="e.id" :event="e" :open="e.id === opened" />
    <p v-if="!events.length" class="muted">{{ t("site.noDates") }}</p>
  </template>
  <template v-else>
    <div class="month-head">
      <button type="button" :aria-label="t('site.previousMonth')" @click="moveMonth(-1)"><WbIcon name="chevLeft" /></button>
      <h2>{{ monthTitle(year, month, locale) }}</h2>
      <button type="button" :aria-label="t('site.nextMonth')" @click="moveMonth(1)"><WbIcon name="chevRight" /></button>
    </div>
    <div class="grid">
      <span v-for="w in weekdays(locale)" :key="w" class="wd">{{ w }}</span>
      <button
        v-for="(c, i) in grid"
        :key="i"
        type="button"
        class="cell"
        :class="{ empty: !c.day, today: c.iso === today, has: c.events.length, chosen: c.iso === chosenDay }"
        :disabled="!c.day"
        @click="chosenDay = c.iso"
      >
        <span class="n">{{ c.day || "" }}</span>
        <span v-for="e in c.events.slice(0, 2)" :key="e.id" class="dot">{{ e.title }}</span>
        <span v-if="c.events.length > 2" class="more">+{{ c.events.length - 2 }}</span>
      </button>
    </div>
    <EventCard v-for="e in chosenDay ? dayEvents : events" :key="e.id" :event="e" :open="e.id === opened" />
    <p v-if="!events.length" class="muted">{{ t("site.noDatesMonth") }}</p>
  </template>
  <SiteOccupancy v-if="modules.facilities" />
</template>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
}
.switch {
  display: inline-flex;
}
.switch button:first-child {
  border-radius: var(--radius) 0 0 var(--radius);
}
.switch button:last-child {
  border-radius: 0 var(--radius) var(--radius) 0;
  margin-left: -1px;
}
.subscribe-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
}
.feed {
  display: block;
  word-break: break-all;
  font-size: 0.8rem;
}
.month-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.month-head h2 {
  flex: 1;
  text-align: center;
  margin: 0;
}
.grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 2px;
  margin: 10px 0 16px;
}
.wd {
  text-align: center;
  font-size: 0.75rem;
  color: var(--muted);
}
.cell {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: flex-start;
  gap: 2px;
  min-height: 64px;
  padding: 4px;
  white-space: normal;
  overflow: hidden;
}
.cell.empty {
  visibility: hidden;
}
.cell.today .n {
  color: var(--accent-text);
  font-weight: 700;
}
.cell.chosen {
  border-color: var(--accent);
}
.n {
  font-size: 0.85rem;
  text-align: left;
}
.dot {
  font-size: 0.7rem;
  background: var(--accent);
  color: var(--on-accent);
  border-radius: 3px;
  padding: 0 3px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.more {
  font-size: 0.7rem;
  color: var(--muted);
}
@media (max-width: 479px) {
  .cell {
    min-height: 44px;
  }
  .dot {
    font-size: 0;
    height: 6px;
    padding: 0;
  }
}
</style>
