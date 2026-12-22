<script setup lang="ts">
// Who uses which facility: a week or a month of trainings (from the attendance plan), bookings, requests and
// closures for one facility (with the parts and halls that share a part with it) or for all, conflicts marked.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { conflictCount } from "./forms";
import OccupancyCalendar from "./OccupancyCalendar.vue";
import { addDays, mondayOf, type Facility, type Slot } from "./types";
import WbIcon from "../../components/WbIcon.vue";

const { t, locale } = useI18n();
const facilities = ref<Facility[]>([]);
const facilityId = ref<number | null>(null);
const mode = ref<"week" | "month">("week");
const anchor = ref(todayIso());
const slots = ref<Slot[]>([]);
const shownFacilities = ref<Facility[]>([]);
const { error, run } = useAction();

const first = computed(() => (mode.value === "week" ? mondayOf(anchor.value) : `${anchor.value.slice(0, 7)}-01`));
const last = computed(() => {
  if (mode.value === "week") return addDays(first.value, 6);
  const [y, m] = first.value.split("-").map(Number) as [number, number];
  return new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
});
const names = computed(() => Object.fromEntries([...facilities.value, ...shownFacilities.value].map((f) => [f.id, f.full_name])));
const conflicts = computed(() => conflictCount(slots.value));
const title = computed(() =>
  mode.value === "week"
    ? `${formatDay(first.value, locale.value)} – ${formatDay(last.value, locale.value)}`
    : new Intl.DateTimeFormat(locale.value, { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${first.value}T00:00:00Z`)),
);

const load = () =>
  run(async () => {
    const out = await api.get<{ facilities: Facility[]; slots: Slot[] }>("/facilities/occupancy", {
      ...(facilityId.value ? { facility_id: facilityId.value } : {}),
      first: first.value,
      last: last.value,
    });
    slots.value = out.slots;
    shownFacilities.value = out.facilities;
  });

function step(n: number): void {
  if (mode.value === "week") anchor.value = addDays(anchor.value, 7 * n);
  else {
    const [y, m] = first.value.split("-").map(Number) as [number, number];
    anchor.value = new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 10);
  }
}

watch([facilityId, mode, first], load);
onMounted(async () => {
  await run(async () => {
    facilities.value = (await api.get<{ items: Facility[] }>("/facilities")).items.filter((f) => f.active);
  });
  await load();
});
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="!facilities.length" class="muted">{{ t("facilities.none") }}</p>
    <div class="bar">
      <label class="field">
        <span>{{ t("facilities.facility") }}</span>
        <select v-model="facilityId">
          <option :value="null">{{ t("facilities.allFacilities") }}</option>
          <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
        </select>
      </label>
      <div class="actions mode" role="group" :aria-label="t('facilities.view')">
        <button type="button" :class="{ primary: mode === 'week' }" :aria-pressed="mode === 'week'" @click="mode = 'week'">{{ t("facilities.week") }}</button>
        <button type="button" :class="{ primary: mode === 'month' }" :aria-pressed="mode === 'month'" @click="mode = 'month'">{{ t("facilities.month") }}</button>
      </div>
      <div class="actions">
        <button type="button" :aria-label="t('facilities.earlier')" @click="step(-1)"><WbIcon name="chevLeft" /></button>
        <button type="button" @click="anchor = todayIso()">{{ t("facilities.today") }}</button>
        <button type="button" :aria-label="t('facilities.later')" @click="step(1)"><WbIcon name="chevRight" /></button>
      </div>
    </div>
    <h2>{{ title }}</h2>
    <p v-if="conflicts" class="note warn">{{ t("facilities.conflicts", [conflicts]) }}</p>
    <OccupancyCalendar :slots="slots" :first="first" :last="last" :mode="mode" :names="names" :facility-id="facilityId" />
    <p class="muted small legend">
      <span class="key training" /> {{ t("facilities.legendTraining") }} <span class="key booking" /> {{ t("facilities.legendBooking") }}
      <span class="key request" /> {{ t("facilities.legendRequest") }} <span class="key closure" /> {{ t("facilities.legendClosure") }}
    </p>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: end;
}
.bar .field {
  min-width: 200px;
  flex: 1;
  max-width: 420px;
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  align-items: center;
}
.key {
  display: inline-block;
  flex: none;
  width: 16px;
  height: 16px;
  margin-left: 8px;
  border-radius: 3px;
  background: var(--accent-soft);
  border-left: 3px solid var(--accent);
}
.key:first-child {
  margin-left: 0;
}
.key.training {
  background: color-mix(in srgb, var(--ok) 12%, transparent);
  border-left-color: var(--ok);
}
.key.request {
  background: transparent;
  border: 1px dashed var(--accent);
}
.key.closure {
  background: var(--panel2);
  border-left-color: var(--muted);
}
.small {
  font-size: 0.85rem;
}
</style>
