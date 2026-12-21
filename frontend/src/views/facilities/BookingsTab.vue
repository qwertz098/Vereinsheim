<script setup lang="ts">
// Bookings of the facilities: coaches' requests to decide first, then what is booked; a booking once or every
// (other) week, checked against trainings, other bookings, closures and opening hours before it is saved.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { loadFacilityNotices } from "./notices";
import type { Booking, Check, Facility, Option } from "./types";

interface Form {
  id: number | null;
  facility_id: number | null;
  title: string;
  kind: string;
  group_id: number | null;
  renter: string;
  contact: string;
  first_day: string;
  last_day: string;
  start_time: string;
  end_time: string;
  repeat: string;
  skip_closed: boolean;
  note: string;
}

const { t, locale } = useI18n();
const bookings = ref<Booking[]>([]);
const facilities = ref<Facility[]>([]);
const groups = ref<Option[]>([]);
const past = ref(false);
const form = ref<Form | null>(null);
const check = ref<Check | null>(null);
const allow = ref(false);
const decide = ref<{ id: number; reason: string; allow: boolean } | null>(null);
const skipping = ref<{ id: number; day: string } | null>(null);
const { error, busy, run } = useAction();
const KINDS = ["match", "event", "rental", "training", "other"];

const requests = computed(() => bookings.value.filter((b) => b.status === "requested"));
const others = computed(() => bookings.value.filter((b) => b.status !== "requested"));

const load = () =>
  run(async () => {
    const [b, f, o] = await Promise.all([
      api.get<{ items: Booking[] }>("/facilities/bookings", { past: past.value }),
      api.get<{ items: Facility[] }>("/facilities"),
      api.get<{ groups: Option[] }>("/facilities/options"),
    ]);
    bookings.value = b.items;
    facilities.value = f.items.filter((x) => x.active);
    groups.value = o.groups;
    await loadFacilityNotices();
  });

function newBooking(): void {
  check.value = null;
  allow.value = false;
  form.value = {
    id: null, facility_id: facilities.value[0]?.id ?? null, title: "", kind: "match", group_id: null, renter: "", contact: "",
    first_day: todayIso(), last_day: "", start_time: "18:00", end_time: "20:00", repeat: "none", skip_closed: true, note: "",
  };
}

function edit(b: Booking): void {
  check.value = null;
  allow.value = false;
  form.value = { ...b, last_day: b.repeat === "none" && b.last_day === b.first_day ? "" : b.last_day };
}

const body = () => {
  const f = form.value!;
  return { ...f, id: f.id ?? undefined, last_day: f.last_day || null, allow_conflicts: allow.value };
};

const doCheck = () =>
  run(async () => {
    const { allow_conflicts: _, ...rest } = body();
    check.value = await api.post<Check>("/facilities/bookings/check", rest);
  });

async function save(): Promise<void> {
  await run(async () => {
    try {
      await api.post("/facilities/bookings", body());
    } catch (err) {
      if (err instanceof ApiError && err.code === "fac_conflict") {
        const { allow_conflicts: _, ...rest } = body();
        check.value = await api.post<Check>("/facilities/bookings/check", rest);
      }
      throw err;
    }
    form.value = null;
    await load();
  });
}

const cancel = (b: Booking) =>
  run(async () => {
    await api.del(`/facilities/bookings/${b.id}`);
    await load();
  });

const answer = (id: number, approve: boolean) =>
  run(async () => {
    const d = decide.value;
    await api.post(`/facilities/bookings/${id}/decide`, { approve, reason: approve ? "" : (d?.reason ?? ""), allow_conflicts: d?.allow ?? false });
    decide.value = null;
    await load();
  });

const askCheck = (b: Booking) =>
  run(async () => {
    check.value = await api.post<Check>("/facilities/bookings/check", {
      id: b.id, facility_id: b.facility_id, title: b.title, kind: b.kind, group_id: b.group_id, first_day: b.first_day,
      last_day: b.last_day, start_time: b.start_time, end_time: b.end_time, repeat: b.repeat, skip_closed: b.skip_closed,
    });
    decide.value = { id: b.id, reason: "", allow: false };
  });

const when = (b: Booking) =>
  b.repeat === "none"
    ? b.first_day === b.last_day
      ? formatDay(b.first_day, locale.value)
      : `${formatDay(b.first_day, locale.value)} – ${formatDay(b.last_day, locale.value)}`
    : t(`facilities.repeat.${b.repeat}Until`, [formatDay(b.first_day, locale.value), formatDay(b.last_day, locale.value)]);

const skip = (undo: boolean, id: number, day: string) =>
  run(async () => {
    await api.post(`/facilities/bookings/${id}/skip`, { day, undo });
    skipping.value = null;
    await load();
  });

const facilityName = (id: number | null) => facilities.value.find((f) => f.id === id)?.full_name ?? "";

onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="requests.length" class="card stack">
      <h2>{{ t("facilities.requestsTitle") }}</h2>
      <div v-for="b in requests" :key="b.id" class="row">
        <span class="grow">
          <strong>{{ b.title }}</strong> · {{ b.facility_name }} · {{ when(b) }} {{ b.start_time }}–{{ b.end_time }}
          <br /><small class="muted">{{ t("facilities.askedBy", [b.requested_by || "–", b.group_name || "–"]) }}<template v-if="b.note"> · {{ b.note }}</template></small>
        </span>
        <template v-if="decide?.id === b.id">
          <div class="stack decide">
            <ul v-if="check?.conflicts.length" class="conflicts">
              <li v-for="(c, i) in check.conflicts" :key="i">{{ formatDay(c.day, locale) }} · {{ t(`facilities.reason.${c.reason}`) }}<template v-if="c.title"> · {{ c.title }}</template><template v-if="c.start_time"> {{ c.start_time }}–{{ c.end_time }}</template></li>
            </ul>
            <p v-else class="muted small">{{ t("facilities.noConflicts") }}</p>
            <label v-if="check?.conflicts.length" class="check"><input v-model="decide.allow" type="checkbox" /> {{ t("facilities.allowConflicts") }}</label>
            <label class="field"><span>{{ t("facilities.declineReason") }}</span><input v-model="decide.reason" maxlength="200" /></label>
            <div class="actions">
              <button type="button" class="primary" :disabled="busy" @click="answer(b.id, true)">{{ t("facilities.approve") }}</button>
              <button type="button" class="danger" :disabled="busy" @click="answer(b.id, false)">{{ t("facilities.decline") }}</button>
              <button type="button" @click="decide = null">{{ t("common.cancel") }}</button>
            </div>
          </div>
        </template>
        <button v-else type="button" class="primary" @click="askCheck(b)">{{ t("facilities.decide") }}</button>
      </div>
    </section>
    <div class="actions">
      <button type="button" class="primary" :disabled="!facilities.length" @click="newBooking">{{ t("facilities.newBooking") }}</button>
      <label class="check"><input v-model="past" type="checkbox" @change="load" /> {{ t("facilities.showPast") }}</label>
    </div>
    <p v-if="!facilities.length" class="muted">{{ t("facilities.none") }}</p>
    <form v-if="form" class="card stack" @submit.prevent="save">
      <h2>{{ form.id ? t("facilities.editBooking") : t("facilities.newBooking") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("facilities.facility") }}</span>
          <select v-model="form.facility_id" required>
            <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("facilities.kind") }}</span>
          <select v-model="form.kind"><option v-for="k in KINDS" :key="k" :value="k">{{ t(`facilities.kinds.${k}`) }}</option></select>
        </label>
      </div>
      <label class="field"><span>{{ t("facilities.title") }}</span><input v-model="form.title" required maxlength="120" /></label>
      <div class="fields">
        <label class="field">
          <span>{{ t("facilities.group") }}</span>
          <select v-model="form.group_id">
            <option :value="null">–</option>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("facilities.renter") }}</span><input v-model="form.renter" maxlength="200" /></label>
        <label class="field"><span>{{ t("facilities.contact") }}</span><input v-model="form.contact" maxlength="300" /></label>
      </div>
      <div class="fields">
        <label class="field">
          <span>{{ t("facilities.repeatLabel") }}</span>
          <select v-model="form.repeat">
            <option value="none">{{ t("facilities.repeat.none") }}</option>
            <option value="weekly">{{ t("facilities.repeat.weekly") }}</option>
            <option value="biweekly">{{ t("facilities.repeat.biweekly") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("facilities.firstDay") }}</span><input v-model="form.first_day" type="date" required /></label>
        <label class="field"><span>{{ form.repeat === "none" ? t("facilities.lastDayOptional") : t("facilities.lastDay") }}</span><input v-model="form.last_day" type="date" :required="form.repeat !== 'none'" /></label>
        <label class="field"><span>{{ t("coachApp.from") }}</span><input v-model="form.start_time" type="time" required /></label>
        <label class="field"><span>{{ t("coachApp.to") }}</span><input v-model="form.end_time" type="time" required /></label>
      </div>
      <label v-if="form.repeat !== 'none'" class="check"><input v-model="form.skip_closed" type="checkbox" /> {{ t("facilities.skipClosed") }}</label>
      <label class="field"><span>{{ t("facilities.note") }}</span><textarea v-model="form.note" rows="2" maxlength="2000" /></label>
      <div v-if="check" class="note" :class="{ warn: check.conflicts.length }">
        <p>{{ t("facilities.checkDays", [check.days]) }}</p>
        <ul v-if="check.conflicts.length" class="conflicts">
          <li v-for="(c, i) in check.conflicts" :key="i">{{ formatDay(c.day, locale) }} · {{ t(`facilities.reason.${c.reason}`) }}<template v-if="c.title"> · {{ c.title }}</template><template v-if="c.facility_id && c.facility_id !== form.facility_id"> ({{ facilityName(c.facility_id) }})</template><template v-if="c.start_time"> {{ c.start_time }}–{{ c.end_time }}</template></li>
        </ul>
        <p v-else>{{ t("facilities.noConflicts") }}</p>
        <label v-if="check.conflicts.length" class="check"><input v-model="allow" type="checkbox" /> {{ t("facilities.allowConflicts") }}</label>
      </div>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" :disabled="busy || !form.facility_id" @click="doCheck">{{ t("facilities.check") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <section class="card stack">
      <h2>{{ t("facilities.bookingsTitle") }}</h2>
      <p v-if="!others.length" class="muted">{{ t("facilities.noBookings") }}</p>
      <div v-for="b in others" :key="b.id" class="row" :class="{ gone: b.status !== 'approved' }">
        <span class="grow">
          <strong>{{ b.title }}</strong> · {{ b.facility_name }} · {{ when(b) }} {{ b.start_time }}–{{ b.end_time }}
          <span v-if="b.status !== 'approved'" class="tag">{{ t(`facilities.status.${b.status}`) }}</span>
          <br />
          <small class="muted">
            {{ t(`facilities.kinds.${b.kind}`) }}<template v-if="b.group_name"> · {{ b.group_name }}</template><template v-if="b.renter"> · {{ b.renter }}</template><template v-if="b.contact"> · {{ b.contact }}</template><template v-if="b.requested_by"> · {{ t("facilities.askedByShort", [b.requested_by]) }}</template><template v-if="b.reason"> · {{ b.reason }}</template>
          </small>
        </span>
        <template v-if="b.status === 'approved'">
          <button v-if="b.repeat !== 'none'" type="button" @click="skipping = { id: b.id, day: '' }">{{ t("facilities.takeOutDay") }}</button>
          <button type="button" @click="edit(b)">{{ t("common.edit") }}</button>
          <button type="button" class="danger" @click="cancel(b)">{{ t("facilities.cancelBooking") }}</button>
        </template>
        <form v-if="skipping?.id === b.id" class="skip" @submit.prevent="skip(false, b.id, skipping.day)">
          <label class="field"><span>{{ t("facilities.dayOut") }}</span><input v-model="skipping.day" type="date" :min="b.first_day" :max="b.last_day" required /></label>
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ t("facilities.takeOutDay") }}</button>
            <button type="button" @click="skipping = null">{{ t("common.cancel") }}</button>
          </div>
        </form>
        <p v-if="b.skipped.length" class="skipped small muted">
          {{ t("facilities.daysOut") }}
          <button v-for="d in b.skipped" :key="d" type="button" class="link" :title="t('facilities.takeBackIn')" @click="skip(true, b.id, d)">{{ formatDay(d, locale) }} ↺</button>
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.row.gone {
  opacity: 0.65;
}
.grow {
  flex: 1;
  min-width: 200px;
  overflow-wrap: anywhere;
}
.decide,
.skip,
.skipped {
  flex-basis: 100%;
}
.skipped button {
  margin-left: 6px;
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
.small {
  font-size: 0.85rem;
}
</style>
