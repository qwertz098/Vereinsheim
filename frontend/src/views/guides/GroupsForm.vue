<script setup lang="ts">
// The groups of a coach in one go: those a new coach leads from a day on, or those one coach hands over to another. The
// server changes both people at once or nothing (guide_groups); a missing proof for groups with minors is asked about
// first, as on the member's page.
import { computed, nextTick, onMounted, reactive, ref, useTemplateRef, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { modules } from "../../modules";
import type { Structure } from "../../types";
import type { Guide } from "./types";

type Role = "coach" | "helper";
const props = defineProps<{ guide: Guide }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const change = computed(() => props.guide.kind === "coach_change");
const joining = computed(() => props.guide.joining[0] ?? null);
const leaving = computed(() => props.guide.leaving[0] ?? null);

interface Choice {
  group_id: number;
  name: string;
  about: string;
}
const structure = ref<Structure | null>(null);
const given = computed(() => new Map(props.guide.given.map((g) => [g.group_id, g])));
// done in this run already: can be done again to correct the days
function aboutGiven(g: Guide["given"][number]): string {
  if (g.last_day && !g.first_day) return t("guides.groups.givenNobody", [formatDay(g.last_day, locale.value)]);
  return t(g.last_day ? "guides.groups.given" : "guides.groups.assigned", [formatDay(g.first_day, locale.value)]);
}
function about(id: number, department: string): string {
  const g = given.value.get(id);
  return [department, g ? aboutGiven(g) : ""].filter(Boolean).join(", ");
}
const choices = computed<Choice[]>(() => {
  if (change.value) {
    const still = props.guide.leads.map((g) => ({
      group_id: g.group_id, name: g.name,
      about: [t(`members.roles.${g.role}`), g.until ? t("guides.groups.until", [formatDay(g.until, locale.value)]) : ""].filter(Boolean).join(", "),
    }));
    return [...still, ...props.guide.given.map((g) => ({ group_id: g.group_id, name: g.name, about: aboutGiven(g) }))];
  }
  const s = structure.value;
  if (!s) return [];
  return [...s.items.flatMap((d) => d.groups.map((g) => ({ group_id: g.id, name: g.name, about: about(g.id, d.name) }))),
    ...s.groups_without_department.map((g) => ({ group_id: g.id, name: g.name, about: about(g.id, "") }))];
});
const picked = reactive<Record<number, Role>>({});
const chosen = computed(() => choices.value.filter((c) => picked[c.group_id]).map((c) => ({ group_id: c.group_id, role: picked[c.group_id] as Role })));
/** The days a group was given with in this run, "" if it was not yet. */
const daysOf = (id: number) => {
  const g = given.value.get(id);
  return g ? [g.last_day, g.first_day, g.afterwards].join() : "";
};
function toggle(id: number, on: boolean): void {
  const before = given.value.get(id);
  // the form has one set of days: groups with other ones are done one after another
  if (on) for (const other of Object.keys(picked).map(Number)) if (daysOf(other) !== daysOf(id)) delete picked[other];
  if (on) picked[id] = before?.role ?? props.guide.leads.find((g) => g.group_id === id)?.role ?? "coach";
  else delete picked[id];
  if (!on || !before) return;
  // to correct: starts from what was entered
  if (before.last_day) form.last_day = before.last_day;
  form.first_day = before.first_day ?? dayAfter(form.last_day);
  form.afterwards = before.afterwards;
}

function dayAfter(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return "";
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}
const leftOn = computed(() => leaving.value?.left_on ?? "");
const lastDay = leftOn.value && leftOn.value < todayIso() ? leftOn.value : todayIso();
const form = reactive({ last_day: lastDay, first_day: change.value ? dayAfter(lastDay) : todayIso(), afterwards: "none", contact: true });
// the one begins the day after the other ends, until somebody chooses another day
// (at once, so that toggle() can set both)
watch(() => form.last_day, (day, before) => {
  if (day && form.first_day === dayAfter(before)) form.first_day = dayAfter(day);
}, { flush: "sync" });
// whoever leaves the club on that day is nothing in the group afterwards
const stays = computed(() => !leftOn.value || form.last_day < leftOn.value);
watch(stays, (on) => {
  if (!on) form.afterwards = "none";
});

const warning = ref<string[]>([]);
const saved = ref(false);
const note = useTemplateRef<HTMLElement>("note");
watch([picked, form], () => {
  warning.value = [];
  saved.value = false;
});
async function send(checked = false): Promise<void> {
  if (!checked && joining.value && modules.qualifications) {
    const check = await run(() =>
      api.post<{ mode: string; groups: string[] }>("/qualifications/lead-check", { member_id: joining.value?.member_id, groups: chosen.value }),
    );
    if (!check) return;
    if (check.mode === "warn" && check.groups.length) {
      warning.value = check.groups;
      return;
    }
  }
  const body = {
    groups: chosen.value,
    ...(joining.value ? { first_day: form.first_day, contact: form.contact } : {}),
    ...(leaving.value ? { last_day: form.last_day, afterwards: stays.value ? form.afterwards : "none" } : {}),
  };
  if ((await run(() => api.post(`/guides/${props.guide.id}/groups`, body))) === undefined) return;
  for (const g of chosen.value) delete picked[g.group_id];
  // the watcher above runs first and clears it
  setTimeout(async () => {
    saved.value = true;
    await nextTick();
    note.value?.focus({ preventScroll: true });
  });
}
onMounted(() => {
  if (!change.value) void run(async () => (structure.value = await api.get<Structure>("/departments")));
});
</script>

<template>
  <form class="card stack" @submit.prevent="send()">
    <p v-if="saved" ref="note" tabindex="-1" class="note ok" role="status">{{ t("guides.groups.saved") }}</p>
    <p v-if="change && !guide.leads.length" class="muted">{{ t("guides.groups.allGiven") }}</p>
    <p v-if="!choices.length && !change && structure" class="muted">{{ t("guides.groups.none") }}</p>
    <template v-if="choices.length">
      <fieldset>
        <legend>{{ t(change ? "guides.groups.which" : "guides.groups.leads") }}</legend>
        <div v-for="c in choices" :key="c.group_id" class="choice">
          <label class="check">
            <input type="checkbox" :checked="!!picked[c.group_id]" @change="toggle(c.group_id, ($event.target as HTMLInputElement).checked)" />
            <span>{{ c.name }} <span v-if="c.about" class="muted">({{ c.about }})</span></span>
          </label>
          <select v-if="picked[c.group_id] && joining" v-model="picked[c.group_id]" :aria-label="t('guides.groups.roleIn', [c.name])">
            <option value="coach">{{ t("members.roles.coach") }}</option>
            <option value="helper">{{ t("members.roles.helper") }}</option>
          </select>
        </div>
      </fieldset>
      <div class="fields">
        <label v-if="leaving" class="field"><span>{{ t("guides.groups.lastDay", [leaving.name]) }}</span><input v-model="form.last_day" type="date" required /></label>
        <label v-if="joining" class="field"><span>{{ t("guides.groups.firstDay", [joining.name]) }}</span><input v-model="form.first_day" type="date" required /></label>
        <label v-if="leaving && stays" class="field">
          <span>{{ t("guides.groups.then", [leaving.name]) }}</span>
          <select v-model="form.afterwards">
            <option value="none">{{ t("guides.groups.thenNone") }}</option>
            <option value="participant">{{ t("members.roles.participant") }}</option>
            <option value="helper">{{ t("members.roles.helper") }}</option>
          </select>
        </label>
      </div>
      <label v-if="joining" class="check">
        <input v-model="form.contact" type="checkbox" />
        <span>{{ leaving ? t("guides.groups.contactOver", [joining.name, leaving.name]) : t("guides.groups.contactNew", [joining.name]) }}</span>
      </label>
      <p v-if="!joining" class="note warn">{{ t("guides.groups.nobody") }}</p>
      <ConfirmBox v-if="warning.length" :text="t('guides.groups.noProof', [joining?.name ?? '', warning.join(', ')])" :yes="t('guides.groups.anyway')" :busy="busy" @yes="send(true)" @no="warning = []" />
      <div v-else class="actions">
        <button class="primary" type="submit" :disabled="busy || !chosen.length">{{ t(change ? "guides.groups.handOver" : "guides.groups.assign") }}</button>
      </div>
    </template>
    <ErrorNote :error="error" />
  </form>
</template>

<style scoped>
.choice select {
  width: auto;
}
fieldset {
  border: 0;
  min-width: 0;
  margin: 0;
  padding: 0;
}
legend {
  padding: 0;
  margin-bottom: 4px;
  font-weight: 600;
}
/* long names of people and groups */
.field > span,
.check > span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.choice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
  min-height: 40px;
}
</style>
