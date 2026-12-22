<script setup lang="ts">
// A week or a month of slots (trainings, bookings, requests, closures) as days: a week is seven columns on a wide
// screen and a list of days on a phone; a month is a grid of days with the first slots of each, and the day tapped
// opens its whole list below. Used by the administration, the coach's link and the website (without titles).
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { formatDay, todayIso } from "../../dates";
import { addDays, daysBetween, onDay, type Slot } from "./types";

const props = withDefaults(
  defineProps<{ slots: Slot[]; first: string; last: string; mode: "week" | "month"; names?: Record<number, string>; anonymous?: boolean; facilityId?: number | null }>(),
  { names: () => ({}), anonymous: false, facilityId: null },
);
const { t, locale } = useI18n();
const today = todayIso();
const days = computed(() => daysBetween(props.first, props.last));
const picked = ref<string | null>(null);
watch(
  () => [props.first, props.mode],
  () => (picked.value = null),
);

const weekday = (iso: string, style: "short" | "long" = "short") =>
  new Intl.DateTimeFormat(locale.value, { weekday: style, timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
const dayNo = (iso: string) => Number(iso.slice(8, 10));
const of = (day: string) =>
  props.slots
    .filter((s) => onDay(s, day))
    .toSorted((a, b) => (a.kind === "closure" ? -1 : b.kind === "closure" ? 1 : a.start_time.localeCompare(b.start_time)));

// the month grid starts on the Monday before the first and pads the end to full weeks
const lead = computed(() => (new Date(`${props.first}T00:00:00Z`).getUTCDay() + 6) % 7);

function label(s: Slot): string {
  if (s.kind === "closure") return props.anonymous ? t("facilities.closed") : s.title || t("facilities.closed");
  if (props.anonymous) return t("facilities.occupied");
  return s.title;
}
function where(s: Slot): string {
  return s.facility_id !== props.facilityId ? (props.names[s.facility_id] ?? "") : "";
}
function classes(s: Slot): Record<string, boolean> {
  return {
    closure: s.kind === "closure",
    training: s.kind === "training",
    booking: s.kind === "booking" && s.status === "approved",
    request: s.status === "requested",
    off: s.kind === "training" && !s.occupies,
    conflict: s.conflict,
    mine: !!s.mine,
  };
}
function status(s: Slot): string {
  if (s.status === "requested") return t("facilities.requested");
  if (s.kind === "training" && !s.occupies) return t("facilities.cancelled");
  return "";
}
</script>

<template>
  <div v-if="mode === 'week'" class="week">
    <section v-for="d in days" :key="d" class="day" :class="{ today: d === today }">
      <h3>{{ weekday(d) }} <span class="muted">{{ formatDay(d, locale) }}</span></h3>
      <p v-if="!of(d).length" class="muted small">{{ t("facilities.free") }}</p>
      <div v-for="s in of(d)" :key="s.key + d" class="slot" :class="classes(s)" :data-kind="s.kind">
        <span v-if="s.kind !== 'closure'" class="time num">{{ s.start_time }}–{{ s.end_time }}</span>
        <span class="title">{{ label(s) }}</span>
        <span v-if="where(s)" class="muted small where">{{ where(s) }}</span>
        <span v-if="status(s)" class="small tag">{{ status(s) }}</span>
        <span v-if="s.conflict && !anonymous" class="small warn" :title="t('facilities.conflictHint')">⚠ {{ t("facilities.conflict") }}</span>
      </div>
    </section>
  </div>
  <div v-else class="month-wrap">
    <div class="month">
      <span v-for="n in 7" :key="`h${n}`" class="head muted small">{{ weekday(addDays("2024-01-01", n - 1)) }}</span>
      <span v-for="n in lead" :key="`l${n}`" />
      <button
        v-for="d in days"
        :key="d"
        type="button"
        class="cell"
        :class="{ today: d === today, picked: d === picked, closed: of(d).some((s) => s.kind === 'closure') }"
        :aria-label="`${formatDay(d, locale)}: ${of(d).length}`"
        @click="picked = picked === d ? null : d"
      >
        <span class="no">{{ dayNo(d) }}</span>
        <span class="dots">
          <i v-for="s in of(d).slice(0, 6)" :key="s.key" :class="classes(s)" />
        </span>
        <span class="peek">
          <span v-for="s in of(d).slice(0, 3)" :key="s.key" class="line" :class="classes(s)">{{ s.kind === "closure" ? "" : s.start_time }} {{ label(s) }}</span>
          <span v-if="of(d).length > 3" class="muted">+{{ of(d).length - 3 }}</span>
        </span>
      </button>
    </div>
    <section v-if="picked" class="day picked-day">
      <h3>{{ weekday(picked, "long") }} {{ formatDay(picked, locale) }}</h3>
      <p v-if="!of(picked).length" class="muted small">{{ t("facilities.free") }}</p>
      <div v-for="s in of(picked)" :key="s.key" class="slot" :class="classes(s)">
        <span v-if="s.kind !== 'closure'" class="time num">{{ s.start_time }}–{{ s.end_time }}</span>
        <span class="title">{{ label(s) }}</span>
        <span v-if="where(s)" class="muted small where">{{ where(s) }}</span>
        <span v-if="status(s)" class="small tag">{{ status(s) }}</span>
        <span v-if="s.conflict && !anonymous" class="small warn">⚠ {{ t("facilities.conflict") }}</span>
      </div>
    </section>
    <p v-else class="muted small">{{ t("facilities.tapDay") }}</p>
  </div>
</template>

<style scoped>
.week {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 6px;
}
@media (max-width: 900px) {
  .week {
    grid-template-columns: minmax(0, 1fr);
  }
}
.day {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
  padding: 6px;
  display: grid;
  gap: 4px;
  align-content: start;
  min-width: 0;
}
.day.today {
  border-color: var(--accent);
}
.day h3 {
  font-size: 0.9rem;
  margin: 0;
}
.slot {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 6px;
  align-items: baseline;
  border-left: 3px solid var(--accent);
  background: var(--accent-soft);
  border-radius: 4px;
  padding: 3px 6px;
  font-size: 0.85rem;
  min-width: 0;
  overflow-wrap: anywhere;
}
.slot.training {
  border-left-color: var(--ok);
  background: color-mix(in srgb, var(--ok) 12%, transparent);
}
.slot.request {
  border-left-style: dashed;
  background: transparent;
}
.slot.closure {
  border-left-color: var(--muted);
  background: var(--panel2);
}
.slot.off {
  opacity: 0.6;
  text-decoration: line-through;
}
.slot.conflict {
  border-left-color: var(--warn);
}
.slot.mine {
  font-weight: 600;
}
.title {
  min-width: 0;
}
.warn {
  color: var(--warn);
}
.tag {
  border: 1px solid var(--line);
  border-radius: 4px;
  padding: 0 4px;
}
.small {
  font-size: 0.8rem;
}
.month-wrap {
  display: grid;
  gap: 8px;
}
.month {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 3px;
}
.month .head {
  text-align: center;
}
.cell {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  justify-items: start;
  gap: 2px;
  min-height: 84px;
  min-width: 0;
  padding: 4px;
  text-align: left;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--panel);
  overflow: hidden;
}
.cell.today {
  border-color: var(--accent);
}
.cell.picked {
  outline: 2px solid var(--accent);
}
.cell.closed {
  background: var(--panel2);
}
.no {
  font-weight: 600;
  font-size: 0.85rem;
}
.dots {
  display: none;
  gap: 2px;
  flex-wrap: wrap;
}
.dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
}
.dots i.training {
  background: var(--ok);
}
.dots i.closure {
  background: var(--muted);
}
.dots i.conflict {
  background: var(--warn);
}
.peek {
  display: grid;
  gap: 1px;
  max-width: 100%;
  font-size: 0.72rem;
  min-width: 0;
}
.peek .line {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.peek .line.conflict {
  color: var(--warn);
}
@media (max-width: 700px) {
  .cell {
    min-height: 48px;
  }
  .dots {
    display: flex;
  }
  .peek {
    display: none;
  }
}
</style>
