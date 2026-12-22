<script setup lang="ts">
// Settings of the attendance lists: days back coaches may enter, own sessions of coaches (and how many per group and
// day), club duty messages of coaches, messages of helpers, and the consent topic that
// opens phone and e-mail in the coaches' address book (chosen by whoever manages consents).
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";

interface Settings {
  back_days: number;
  coach_sessions: boolean;
  coach_sessions_per_day: number;
  coach_duty: boolean;
  helper_messages: boolean;
  member_absence: boolean;
  coach_consents: boolean;
  contact_topic: string | null;
  contact_ok: boolean;
  choices: { topic: string; title: string }[];
}

const { t } = useI18n();
const s = ref<Settings | null>(null);
const { error, busy, done, run } = useAction();
const load = () =>
  run(async () => {
    s.value = await api.get<Settings>("/attendance/settings");
  }).then(() => {
    done.value = false; // "Saved." only after saving, not after loading
  });
const save = () =>
  run(async () => {
    if (!s.value) return;
    const { back_days, coach_sessions, coach_sessions_per_day, coach_duty, helper_messages, member_absence, coach_consents } = s.value;
    s.value = await api.patch<Settings>("/attendance/settings", { back_days, coach_sessions, coach_sessions_per_day, coach_duty, helper_messages, member_absence, coach_consents });
  });
const setTopic = (topic: string | null) =>
  run(async () => {
    s.value = await api.patch<Settings>("/attendance/settings/topic", { contact_topic: topic });
  });
const fromTemplate = () =>
  run(async () => {
    s.value = await api.post<Settings>("/attendance/settings/topic/from-template", {});
  });
onMounted(load);
</script>

<template>
  <div v-if="s" class="stack">
    <ErrorNote :error="error" />
    <form class="card stack" @submit.prevent="save">
      <h2>{{ t("attendance.settingsTitle") }}</h2>
      <label class="field days"><span>{{ t("attendance.backDays") }}</span><input v-model.number="s.back_days" type="number" min="0" max="60" /></label>
      <label class="check"><input v-model="s.coach_sessions" type="checkbox" /> {{ t("attendance.coachSessions") }}</label>
      <label v-if="s.coach_sessions" class="field days"><span>{{ t("attendance.coachSessionsPerDay") }}</span><input v-model.number="s.coach_sessions_per_day" type="number" min="1" max="10" /></label>
      <label class="check"><input v-model="s.coach_duty" type="checkbox" /> {{ t("attendance.coachDuty") }}</label>
      <label class="check"><input v-model="s.helper_messages" type="checkbox" /> {{ t("attendance.helperMessages") }}</label>
      <label class="check"><input v-model="s.member_absence" type="checkbox" /> {{ t("attendance.memberAbsence") }}</label>
      <label class="check"><input v-model="s.coach_consents" type="checkbox" /> {{ t("attendance.coachConsents") }}</label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="done" class="muted">{{ t("common.saved") }}</span>
      </div>
    </form>
    <section class="card stack">
      <h2>{{ t("attendance.bookTitle") }}</h2>
      <p class="muted">{{ t("attendance.bookIntro") }}</p>
      <p v-if="!s.contact_ok" class="note warn">{{ t("attendance.bookNoTopic") }}</p>
      <template v-if="can('members')">
        <label class="field">
          <span>{{ t("attendance.topic") }}</span>
          <select :value="s.contact_topic ?? ''" @change="setTopic(($event.target as HTMLSelectElement).value || null)">
            <option value="">{{ t("attendance.noTopic") }}</option>
            <option v-for="c in s.choices" :key="c.topic" :value="c.topic">{{ c.title }}</option>
          </select>
        </label>
        <div v-if="!s.contact_ok" class="actions"><button type="button" :disabled="busy" @click="fromTemplate">{{ t("attendance.fromTemplate") }}</button></div>
      </template>
    </section>
  </div>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.days {
  max-width: 260px;
}
</style>
