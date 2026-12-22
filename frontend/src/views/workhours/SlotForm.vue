<script setup lang="ts">
// A shift of a task, new or changed: what, day, times, helpers needed, hours counted per helper (empty: its length)
// and a lead of its own.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { hm, parseHours, shiftMinutes } from "./hours";
import type { Slot, Task } from "./types";

const props = defineProps<{ task: Task; slotToChange?: Slot }>();
const emit = defineEmits<{ saved: []; cancel: [] }>();
const { t } = useI18n();
const { error, busy, run } = useAction();

function start() {
  const s = props.slotToChange;
  if (!s) return { label: "", day: props.task.day, start_time: "10:00", end_time: "12:00", needed: 2, hours: "", lead_member_id: null as number | null, lead_name: "" };
  // the counted hours are shown only where they differ from the shift's length, so they follow new times
  const hours = s.minutes === shiftMinutes(s.start_time, s.end_time) ? "" : hm(s.minutes);
  return { label: s.label, day: s.day, start_time: s.start_time, end_time: s.end_time, needed: s.needed, hours, lead_member_id: s.lead_member_id, lead_name: s.lead_name };
}
const form = ref(start());
watch(
  () => [props.task.id, props.task.day],
  () => (form.value = start()),
);
const minutes = computed(() => (form.value.hours.trim() ? parseHours(form.value.hours) : undefined));
const save = () =>
  run(async () => {
    const { hours: _, lead_name: __, ...f } = form.value;
    const body = { ...f, minutes: minutes.value ?? null };
    if (props.slotToChange) await api.patch<Slot>(`/workhours/slots/${props.slotToChange.id}`, body);
    else await api.post<Slot>("/workhours/slots", { task_id: props.task.id, ...body });
    form.value = start();
    emit("saved");
  });
</script>

<template>
  <form class="card stack" @submit.prevent="save">
    <h3>{{ slotToChange ? t("workhours.slots.change") : t("workhours.slots.new") }}</h3>
    <ErrorNote :error="error" />
    <div class="fields">
      <label class="field"><span>{{ t("workhours.slots.label") }}</span><input v-model="form.label" maxlength="200" /></label>
      <label class="field"><span>{{ t("workhours.tasks.day") }}</span><input v-model="form.day" type="date" :min="task.day" :max="task.end_day ?? task.day" required /></label>
      <label class="field"><span>{{ t("workhours.slots.from") }}</span><input v-model="form.start_time" type="time" required /></label>
      <label class="field"><span>{{ t("workhours.slots.to") }}</span><input v-model="form.end_time" type="time" required /></label>
      <label class="field"><span>{{ t("workhours.slots.needed") }}</span><input v-model.number="form.needed" type="number" min="1" max="500" required /></label>
      <label class="field">
        <span>{{ t("workhours.slots.counts") }}</span>
        <input v-model="form.hours" inputmode="decimal" :placeholder="t('workhours.slots.countsDefault')" :aria-invalid="minutes === null" />
      </label>
    </div>
    <MemberPicker :label="t('workhours.slots.lead')" @pick="(form.lead_member_id = $event.id), (form.lead_name = `${$event.first_name} ${$event.last_name}`)" />
    <p v-if="form.lead_member_id" class="muted">
      {{ t("workhours.tasks.leadIs", [form.lead_name]) }}
      <button type="button" @click="form.lead_member_id = null">{{ t("common.remove") }}</button>
    </p>
    <div class="actions">
      <button type="submit" class="primary" :disabled="busy || minutes === null">{{ slotToChange ? t("common.save") : t("workhours.slots.addShift") }}</button>
      <button v-if="slotToChange" type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </form>
</template>
