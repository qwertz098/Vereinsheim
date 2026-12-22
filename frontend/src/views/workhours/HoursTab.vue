<script setup lang="ts">
// Hours of a year: booked by the board, from confirmed shifts, or reported by members through their helper link
// (they count once confirmed). Hours of a closed year stay as they are.
import { computed, nextTick, onMounted, ref, useTemplateRef, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import type { MemberHit } from "../../types";
import { hm, parseHours } from "./hours";
import type { Booking } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const year = ref(new Date().getFullYear());
const state = ref<"" | "booked" | "proposed">("");
const q = ref("");
const items = ref<Booking[]>([]);
const total = ref(0);
const blank = () => ({ id: 0, member_id: 0, name: "", day: todayIso(), hours: "", note: "" }); // id: the hours to change
const form = ref(blank());
const formBox = useTemplateRef<HTMLFormElement>("formBox");
const minutes = computed(() => parseHours(form.value.hours));
const years = computed(() => {
  const now = new Date().getFullYear();
  return [now, now - 1, now - 2, now - 3];
});

async function load(): Promise<void> {
  const r = await api.get<{ items: Booking[]; total: number }>("/workhours/bookings", { year: year.value, ...(state.value ? { state: state.value } : {}), ...(q.value ? { q: q.value } : {}) });
  items.value = r.items;
  total.value = r.total;
}
onMounted(() => run(load));
watch([year, state], () => run(load));

function pick(m: MemberHit): void {
  form.value.member_id = m.id;
  form.value.name = `${m.first_name} ${m.last_name}`;
}
const save = () =>
  run(async () => {
    const f = form.value;
    const body = { day: f.day, minutes: minutes.value, note: f.note };
    if (f.id) await api.patch(`/workhours/bookings/${f.id}`, body);
    else await api.post("/workhours/bookings", { member_id: f.member_id, ...body });
    form.value = f.id ? blank() : { ...f, hours: "", note: "" }; // the next hours of the same person and day
    await load();
  });
function edit(b: Booking): void {
  form.value = { id: b.id, member_id: b.member_id, name: b.name, day: b.day, hours: hm(b.minutes), note: b.note };
  void nextTick(() => formBox.value?.scrollIntoView({ block: "center" }));
}
const confirmHours = (b: Booking) =>
  run(async () => {
    await api.post(`/workhours/bookings/${b.id}/confirm`);
    await load();
  });
const remove = (b: Booking) =>
  run(async () => {
    await api.del(`/workhours/bookings/${b.id}`);
    await load();
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="fields">
      <label class="field">
        <span>{{ t("workhours.yearLabel") }}</span>
        <select v-model.number="year">
          <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("workhours.hours.show") }}</span>
        <select v-model="state">
          <option value="">{{ t("workhours.hours.all") }}</option>
          <option value="proposed">{{ t("workhours.hours.proposed") }}</option>
          <option value="booked">{{ t("workhours.hours.booked") }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("common.search") }}</span>
        <input v-model="q" type="search" @keydown.enter.prevent="run(load)" @change="run(load)" />
      </label>
    </div>
    <section class="card">
      <p class="muted">{{ t("workhours.hours.total", [hm(total)]) }}</p>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("workhours.hours.day") }}</th>
            <th>{{ t("workhours.hours.who") }}</th>
            <th>{{ t("workhours.hours.what") }}</th>
            <th>{{ t("workhours.hours.time") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="b in items" :key="b.id">
            <td>{{ formatDay(b.day, locale) }}</td>
            <td :data-label="t('workhours.hours.who')" class="wrap">{{ b.name }}</td>
            <td :data-label="t('workhours.hours.what')" class="wrap">
              {{ [b.task_name, b.note].filter(Boolean).join(" · ") || "–" }}
              <span v-if="b.state === 'proposed'" class="muted small"> ({{ t("workhours.hours.reported") }})</span>
            </td>
            <td :data-label="t('workhours.hours.time')" class="num">{{ hm(b.minutes) }}</td>
            <td>
              <div class="row-actions">
                <button v-if="b.state === 'proposed'" type="button" class="primary" :disabled="busy" @click="confirmHours(b)">{{ t("workhours.hours.confirm") }}</button>
                <span v-if="b.from_shift" class="muted small">{{ t("workhours.hours.fromShift") }}</span>
                <template v-else>
                  <button type="button" :aria-label="t('workhours.hours.editOf', [b.name])" @click="edit(b)">{{ t("common.edit") }}</button>
                  <DeleteButton :label="t('common.delete')" :question="t('workhours.hours.deleteQuestion', [hm(b.minutes), b.name])" :busy="busy" @confirm="remove(b)" />
                </template>
              </div>
            </td>
          </tr>
          <tr v-if="!items.length">
            <td colspan="5" class="muted">{{ t("workhours.hours.none") }}</td>
          </tr>
        </tbody>
      </table>
    </section>
    <form ref="formBox" class="card stack" @submit.prevent="save">
      <h2>{{ form.id ? t("workhours.hours.change") : t("workhours.hours.add") }}</h2>
      <MemberPicker v-if="!form.id" :label="t('workhours.hours.who')" @pick="pick" />
      <p v-if="form.member_id" class="muted">{{ form.name }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("workhours.hours.day") }}</span><input v-model="form.day" type="date" :max="todayIso()" required /></label>
        <label class="field">
          <span>{{ t("workhours.hours.time") }}</span>
          <input v-model="form.hours" inputmode="decimal" required :placeholder="t('workhours.hours.timeHint')" :aria-invalid="form.hours !== '' && minutes === null" />
        </label>
        <label class="field"><span>{{ t("workhours.hours.what") }}</span><input v-model="form.note" maxlength="500" /></label>
      </div>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy || !form.member_id || !minutes">{{ form.id ? t("common.save") : t("workhours.hours.book") }}</button>
        <button v-if="form.id" type="button" @click="form = blank()">{{ t("common.cancel") }}</button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.small {
  font-size: 0.88rem;
}
.num {
  font-variant-numeric: tabular-nums;
}
.wrap {
  overflow-wrap: anywhere;
}
.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
  align-items: center;
}
</style>
