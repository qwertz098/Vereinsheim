<script setup lang="ts">
// The halls in the coach's link: a facility's week (groups, bookings, closures; the own group and requests marked),
// a booking request for one of the own groups, checked before it is sent, and the own requests with their answer.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import OccupancyCalendar from "../facilities/OccupancyCalendar.vue";
import { addDays, mondayOf, type Booking, type Check, type Facility, type Slot } from "../facilities/types";
import type { CoachAuth, CoachStart } from "./types";

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const facilities = ref<Facility[]>([]);
const requests = ref<Booking[]>([]);
const requestDays = ref(180);
const facilityId = ref<number | null>(null);
const first = ref(mondayOf(props.start.today));
const slots = ref<Slot[]>([]);
const form = ref<{ title: string; kind: string; group_id: number; first_day: string; last_day: string; start_time: string; end_time: string; repeat: string; note: string } | null>(null);
const check = ref<Check | null>(null);
const sent = ref(false);

const post = <T,>(path: string, body: Record<string, unknown> = {}) => api.post<T>(`/public/coach/${path}`, { ...props.auth, ...body });
const names = computed(() => Object.fromEntries(facilities.value.map((f) => [f.id, f.full_name])));
const last = computed(() => addDays(first.value, 6));
const maxDay = computed(() => addDays(props.start.today, requestDays.value));

const loadList = () =>
  run(async () => {
    const out = await post<{ facilities: Facility[]; requests: Booking[]; request_days: number }>("facilities");
    facilities.value = out.facilities;
    requests.value = out.requests;
    requestDays.value = out.request_days;
    if (facilityId.value === null) facilityId.value = out.facilities[0]?.id ?? null;
  });
const loadWeek = () =>
  run(async () => {
    if (facilityId.value === null) return;
    slots.value = (await post<{ slots: Slot[] }>("facilities/week", { facility_id: facilityId.value, first: first.value })).slots;
  });

watch([facilityId, first], loadWeek);
onMounted(async () => {
  await loadList();
  await loadWeek();
});

function newRequest(): void {
  check.value = null;
  sent.value = false;
  form.value = {
    title: "", kind: "training", group_id: props.start.groups[0]?.id ?? 0, first_day: addDays(props.start.today, 1), last_day: "",
    start_time: "17:00", end_time: "18:30", repeat: "none", note: "",
  };
}
const body = () => ({ ...form.value!, facility_id: facilityId.value, last_day: form.value!.last_day || null });
const doCheck = () =>
  run(async () => {
    check.value = await post<Check>("facilities/check", body());
  });
const send = () =>
  run(async () => {
    await post("facilities/requests", body());
    form.value = null;
    check.value = null;
    sent.value = true;
    await loadList();
    await loadWeek();
  });
const withdraw = (b: Booking) =>
  run(async () => {
    await post("facilities/requests/withdraw", { id: b.id });
    await loadList();
    await loadWeek();
  });
const when = (b: Booking) =>
  b.repeat === "none" ? formatDay(b.first_day, locale.value) : t(`facilities.repeat.${b.repeat}Until`, [formatDay(b.first_day, locale.value), formatDay(b.last_day, locale.value)]);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="!facilities.length" class="muted">{{ t("facilities.none") }}</p>
    <template v-else>
      <label class="field">
        <span>{{ t("facilities.facility") }}</span>
        <select v-model="facilityId">
          <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
        </select>
      </label>
      <div class="actions">
        <button type="button" :aria-label="t('facilities.earlier')" @click="first = addDays(first, -7)">‹</button>
        <span class="range">{{ formatDay(first, locale) }} – {{ formatDay(last, locale) }}</span>
        <button type="button" :aria-label="t('facilities.later')" @click="first = addDays(first, 7)">›</button>
      </div>
      <OccupancyCalendar :slots="slots" :first="first" :last="last" mode="week" :names="names" :facility-id="facilityId" />
      <div class="actions"><button type="button" class="primary" @click="newRequest">{{ t("facilities.askForHall") }}</button></div>
      <p v-if="sent" class="note">{{ t("facilities.requestSent") }}</p>
      <form v-if="form" class="card stack" @submit.prevent="send">
        <h2>{{ t("facilities.requestFor", [names[facilityId ?? 0] ?? ""]) }}</h2>
        <label class="field">
          <span>{{ t("facilities.group") }}</span>
          <select v-model="form.group_id"><option v-for="g in start.groups" :key="g.id" :value="g.id">{{ g.name }}</option></select>
        </label>
        <label class="field"><span>{{ t("facilities.title") }}</span><input v-model="form.title" required maxlength="120" /></label>
        <label class="field">
          <span>{{ t("facilities.kind") }}</span>
          <select v-model="form.kind"><option v-for="k in ['training', 'match', 'event', 'other']" :key="k" :value="k">{{ t(`facilities.kinds.${k}`) }}</option></select>
        </label>
        <label class="field">
          <span>{{ t("facilities.repeatLabel") }}</span>
          <select v-model="form.repeat">
            <option value="none">{{ t("facilities.repeat.none") }}</option>
            <option value="weekly">{{ t("facilities.repeat.weekly") }}</option>
            <option value="biweekly">{{ t("facilities.repeat.biweekly") }}</option>
          </select>
        </label>
        <div class="fields">
          <label class="field"><span>{{ t("facilities.firstDay") }}</span><input v-model="form.first_day" type="date" :min="start.today" :max="maxDay" required /></label>
          <label v-if="form.repeat !== 'none'" class="field"><span>{{ t("facilities.lastDay") }}</span><input v-model="form.last_day" type="date" :min="form.first_day" required /></label>
        </div>
        <div class="fields">
          <label class="field"><span>{{ t("coachApp.from") }}</span><input v-model="form.start_time" type="time" required /></label>
          <label class="field"><span>{{ t("coachApp.to") }}</span><input v-model="form.end_time" type="time" required /></label>
        </div>
        <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="form.note" maxlength="2000" /></label>
        <div v-if="check" class="note" :class="{ warn: check.conflicts.length }">
          <p>{{ t("facilities.checkDays", [check.days]) }}</p>
          <ul v-if="check.conflicts.length" class="conflicts">
            <li v-for="(c, i) in check.conflicts" :key="i">{{ formatDay(c.day, locale) }} · {{ t(`facilities.reason.${c.reason}`) }}<template v-if="c.title"> · {{ c.title }}</template><template v-if="c.start_time"> {{ c.start_time }}–{{ c.end_time }}</template></li>
          </ul>
          <p v-else>{{ t("facilities.noConflicts") }}</p>
        </div>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("facilities.sendRequest") }}</button>
          <button type="button" :disabled="busy" @click="doCheck">{{ t("facilities.check") }}</button>
          <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <section class="stack">
        <h2>{{ t("facilities.myRequests") }}</h2>
        <p v-if="!requests.length" class="muted">{{ t("facilities.noRequests") }}</p>
        <div v-for="b in requests" :key="b.id" class="row">
          <span class="grow">
            <strong>{{ b.title }}</strong> · {{ b.facility_name }} · {{ when(b) }} {{ b.start_time }}–{{ b.end_time }}
            <span class="tag" :class="b.status">{{ t(`facilities.status.${b.status}`) }}</span>
            <small v-if="b.reason" class="muted"> · {{ b.reason }}</small>
          </span>
          <button v-if="b.status === 'requested'" type="button" @click="withdraw(b)">{{ t("facilities.withdraw") }}</button>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.range {
  align-self: center;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.grow {
  flex: 1;
  min-width: 180px;
  overflow-wrap: anywhere;
}
.conflicts {
  margin: 0;
  padding-left: 18px;
}
.tag {
  border: 1px solid var(--line);
  border-radius: 4px;
  padding: 0 4px;
  font-size: 0.8rem;
}
.tag.declined {
  color: var(--warn);
  border-color: var(--warn);
}
</style>
