<script setup lang="ts">
// The occupancy of the facilities the club shows on its website (module "facilities", ticked per facility): a week
// of "occupied" and "closed", never who uses a hall; with a calendar feed per facility. Nothing shows while no
// facility is public or the module is off.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import { formatDay, todayIso } from "../../dates";
import { publicBase } from "../../theme";
import OccupancyCalendar from "../../views/facilities/OccupancyCalendar.vue";
import { addDays, mondayOf, type Slot } from "../../views/facilities/types";

interface PublicSlot {
  facility_id: number;
  day: string;
  end_day: string;
  start_time: string;
  end_time: string;
  closed: boolean;
}

const { t, locale } = useI18n();
const facilities = ref<{ id: number; name: string }[]>([]);
const facilityId = ref<number | null>(null);
const first = ref(mondayOf(todayIso()));
const slots = ref<Slot[]>([]);
const last = computed(() => addDays(first.value, 6));
const names = computed(() => Object.fromEntries(facilities.value.map((f) => [f.id, f.name])));
const feed = computed(() => (facilityId.value ? `${publicBase()}/api/v1/public/facilities/${facilityId.value}/occupancy.ics` : ""));

async function load(): Promise<void> {
  try {
    const out = await api.get<{ facilities: { id: number; name: string }[]; slots: PublicSlot[] }>("/public/facilities/occupancy", {
      first: first.value,
      ...(facilityId.value ? { facility_id: facilityId.value } : {}),
    });
    if (!facilities.value.length) facilities.value = out.facilities;
    if (facilityId.value === null && out.facilities.length) {
      facilityId.value = out.facilities[0]!.id;
      return; // the watch loads that facility's week
    }
    slots.value = out.slots.map((s, i) => ({
      key: `p${i}`, kind: s.closed ? "closure" : "booking", facility_id: s.facility_id, day: s.day, end_day: s.end_day,
      start_time: s.start_time, end_time: s.end_time, title: "", status: "approved", occupies: !s.closed, conflict: false,
    }));
  } catch {
    facilities.value = [];
  }
}
watch([facilityId, first], load);
onMounted(load);
</script>

<template>
  <section v-if="facilities.length" class="card stack occupancy">
    <h2>{{ t("facilities.publicTitle") }}</h2>
    <div class="bar">
      <label class="field">
        <span class="sr-only">{{ t("facilities.facility") }}</span>
        <select v-model="facilityId">
          <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.name }}</option>
        </select>
      </label>
      <div class="actions">
        <button type="button" :aria-label="t('facilities.earlier')" @click="first = addDays(first, -7)">‹</button>
        <span class="range">{{ formatDay(first, locale) }} – {{ formatDay(last, locale) }}</span>
        <button type="button" :aria-label="t('facilities.later')" @click="first = addDays(first, 7)">›</button>
      </div>
    </div>
    <OccupancyCalendar :slots="slots" :first="first" :last="last" mode="week" :names="names" :facility-id="facilityId" anonymous />
    <p v-if="feed" class="muted small"><a :href="feed">{{ t("facilities.publicFeed") }}</a></p>
  </section>
</template>

<style scoped>
.occupancy {
  margin-top: 16px;
}
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.range {
  align-self: center;
}
.small {
  font-size: 0.85rem;
}
</style>
