<script setup lang="ts">
// After a shift its lead says who helped (their hours are booked with the shift's day) and who did not come; used by
// the administration, the helper link and the coach link. Changes are sent per shift.
import { reactive } from "vue";
import { useI18n } from "vue-i18n";

import { formatDay } from "../../dates";
import { hm } from "./hours";
import type { ShiftToConfirm } from "./types";

defineProps<{ shifts: ShiftToConfirm[]; busy: boolean }>();
const emit = defineEmits<{ confirm: [slotId: number, outcomes: Record<number, string>] }>();
const { t, locale } = useI18n();
const chosen = reactive<Record<number, string>>({});

function pick(signupId: number, outcome: string): void {
  chosen[signupId] = outcome;
}
function current(id: number, stored: string): string {
  return chosen[id] ?? stored;
}
function send(shift: ShiftToConfirm): void {
  const outcomes: Record<number, string> = {};
  for (const s of shift.slot.signups) {
    if (s.state === "signed" && chosen[s.id] !== undefined && chosen[s.id] !== s.outcome) outcomes[s.id] = chosen[s.id] as string;
  }
  if (Object.keys(outcomes).length) emit("confirm", shift.slot.id, outcomes);
}
function pending(shift: ShiftToConfirm): boolean {
  return shift.slot.signups.some((s) => s.state === "signed" && chosen[s.id] !== undefined && chosen[s.id] !== s.outcome);
}
defineExpose({ reset: () => Object.keys(chosen).forEach((k) => delete chosen[Number(k)]) });
</script>

<template>
  <p v-if="!shifts.length" class="muted">{{ t("workhours.confirm.none") }}</p>
  <section v-for="shift in shifts" :key="shift.slot.id" class="card stack shift">
    <h3 class="wrap">
      {{ shift.task_name }}<template v-if="shift.slot.label"> · {{ shift.slot.label }}</template>
    </h3>
    <p class="muted small">
      {{ formatDay(shift.slot.day, locale) }}, {{ shift.slot.start_time }}–{{ shift.slot.end_time }} · {{ t("workhours.confirm.counts", [hm(shift.slot.minutes)]) }}
    </p>
    <ul class="people">
      <li v-for="s in shift.slot.signups.filter((x) => x.state === 'signed')" :key="s.id">
        <span class="wrap name">{{ s.name }}</span>
        <span class="choices" role="group" :aria-label="s.name">
          <button type="button" :class="{ on: current(s.id, s.outcome) === 'done' }" :aria-pressed="current(s.id, s.outcome) === 'done'" @click="pick(s.id, 'done')">
            {{ t("workhours.confirm.done") }}
          </button>
          <button type="button" :class="{ on: current(s.id, s.outcome) === 'absent' }" :aria-pressed="current(s.id, s.outcome) === 'absent'" @click="pick(s.id, 'absent')">
            {{ t("workhours.confirm.absent") }}
          </button>
          <button v-if="current(s.id, s.outcome)" type="button" :aria-label="t('workhours.confirm.undo', [s.name])" @click="pick(s.id, '')">↺</button>
        </span>
      </li>
      <li v-if="!shift.slot.signups.some((x) => x.state === 'signed')" class="muted">{{ t("workhours.confirm.nobody") }}</li>
    </ul>
    <div class="actions">
      <button type="button" class="primary" :disabled="busy || !pending(shift)" @click="send(shift)">{{ t("workhours.confirm.save") }}</button>
    </div>
  </section>
</template>

<style scoped>
.people {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 8px;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
}
.name {
  min-width: 0;
  flex: 1 1 10em;
}
.choices {
  display: flex;
  gap: 4px;
}
.choices button.on {
  background: var(--accent);
  color: var(--on-accent);
  border-color: var(--accent);
}
.wrap {
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
</style>
