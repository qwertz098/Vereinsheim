<script setup lang="ts">
// Entering for one person: results per area with the points of the official table, proofs of swimming and (the board)
// badges given. The page passes its API; what the server answers goes up with `changed`.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import StandingCard from "./StandingCard.vue";
import { AREAS, LEVELS, type Area, type BadgeApi, type Level, type Result, type Standing, type Suggestion } from "./types";

const props = defineProps<{ standing: Standing; api: BadgeApi; suggestions: Suggestion[]; today: string }>();
const emit = defineEmits<{ changed: [Standing]; close: [] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
// a year gone by gets its last day as a start, not today (which belongs to another year)
const start = computed(() => (props.today.startsWith(String(props.standing.year)) ? props.today : `${props.standing.year}-12-31`));
const empty = (area: Area = "endurance") => ({ id: undefined as number | undefined, day: start.value, area, discipline: "", result: "", points: 1 });
const form = ref<ReturnType<typeof empty> | null>(null);
const swim = ref<{ day: string; how: string } | null>(null);
const level = ref<Level>(props.standing.award ?? props.standing.level ?? "bronze");
const awardYear = ref(props.standing.year); // also badges of long ago: they count too
// what the points are enough for now, not when the person was opened
watch(() => props.standing, (s) => (level.value = s.award ?? s.level ?? "bronze"));
const names = computed(() => props.suggestions.find((s) => s.area === form.value?.area)?.names ?? []);

async function act(work: () => Promise<Standing>): Promise<void> {
  const got = await run(work);
  if (!got) return;
  form.value = null;
  swim.value = null;
  emit("changed", got);
}
const edit = (area: Area, r: Result) => (form.value = { id: r.id, day: r.day, area, discipline: r.discipline, result: r.result, points: r.points });
const save = () => form.value && act(() => props.api.saveResult({ ...form.value!, member_id: props.standing.member_id }));
const saveSwim = () => swim.value && act(() => props.api.saveSwim({ ...swim.value!, member_id: props.standing.member_id }));
</script>

<template>
  <section class="card stack editor">
    <div class="title-row">
      <h2>{{ standing.name }} · {{ standing.year }}</h2>
      <button type="button" @click="emit('close')">{{ t("common.close") }}</button>
    </div>
    <p v-if="standing.age !== null" class="muted">{{ t("badges.age", [standing.age, standing.year]) }}</p>
    <p v-else class="note warn">{{ t("badges.noBirthDate") }}</p>
    <ErrorNote :error="error" />
    <StandingCard :standing="standing" />

    <h3>{{ t("badges.results") }}</h3>
    <template v-for="a in standing.areas" :key="a.area">
      <div v-for="r in a.results" :key="r.id" class="row">
        <span class="what">{{ t(`badges.areas.${a.area}`) }} · {{ [r.discipline, r.result].filter(Boolean).join(": ") }} <span class="muted">({{ formatDay(r.day, locale) }}, {{ r.points ? t("badges.points", r.points) : t("badges.notYet") }})</span></span>
        <div class="row-actions">
          <button type="button" :disabled="busy" @click="edit(a.area, r)">{{ t("common.edit") }}</button>
          <DeleteButton :key="r.id" :label="t('common.delete')" :question="t('badges.deleteResult', [r.discipline])" :busy="busy" @confirm="act(() => api.deleteResult(r.id))" />
        </div>
      </div>
    </template>
    <form v-if="form" class="stack inline-box" @submit.prevent="save">
      <div class="fields">
        <label class="field"><span>{{ t("badges.area") }}</span>
          <select v-model="form.area"><option v-for="a in AREAS" :key="a" :value="a">{{ t(`badges.areas.${a}`) }}</option></select>
        </label>
        <label class="field"><span>{{ t("badges.discipline") }}</span>
          <input v-model.trim="form.discipline" list="badge-disciplines" maxlength="200" required autocomplete="off" />
          <datalist id="badge-disciplines"><option v-for="n in names" :key="n" :value="n" /></datalist>
        </label>
        <label class="field"><span>{{ t("badges.result") }}</span><input v-model.trim="form.result" maxlength="60" /></label>
        <label class="field"><span>{{ t("badges.reached") }}</span>
          <select v-model.number="form.points">
            <option :value="0">{{ t("badges.notYet") }}</option>
            <option v-for="(l, i) in LEVELS" :key="l" :value="i + 1">{{ t(`badges.levels.${l}`) }} ({{ t("badges.points", i + 1) }})</option>
          </select>
        </label>
        <label class="field"><span>{{ t("badges.day") }}</span><input v-model="form.day" type="date" :min="`${standing.year}-01-01`" :max="start" required /></label>
      </div>
      <p class="muted">{{ t("badges.tableHint") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <div v-else class="actions"><button type="button" @click="form = empty(standing.areas.find((a) => !a.points)?.area)">{{ t("badges.addResult") }}</button></div>

    <h3>{{ t("badges.swimming") }}</h3>
    <div v-for="w in standing.swims" :key="w.id" class="row">
      <span class="what">{{ [formatDay(w.day, locale), w.how, t("badges.swimUntil", [w.until])].filter(Boolean).join(" · ") }}</span>
      <div class="row-actions"><DeleteButton :key="w.id" :label="t('common.delete')" :question="t('badges.deleteSwim')" :busy="busy" @confirm="act(() => api.deleteSwim(w.id))" /></div>
    </div>
    <form v-if="swim" class="stack inline-box" @submit.prevent="saveSwim">
      <div class="fields">
        <label class="field"><span>{{ t("badges.day") }}</span><input v-model="swim.day" type="date" :max="today" required /></label>
        <label class="field"><span>{{ t("badges.how") }}</span><input v-model.trim="swim.how" maxlength="120" :placeholder="t('badges.howHint')" /></label>
      </div>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="swim = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <div v-else class="actions"><button type="button" @click="swim = { day: start, how: '' }">{{ t("badges.addSwim") }}</button></div>

    <template v-if="api.saveAward">
      <h3>{{ t("badges.awards") }}</h3>
      <div v-for="a in standing.awards" :key="a.id" class="row">
        <span class="what">{{ a.year }}: {{ t(`badges.levels.${a.level}`) }}</span>
        <div v-if="api.deleteAward" class="row-actions"><DeleteButton :key="a.id" :label="t('common.delete')" :question="t('badges.deleteAward', [a.year])" :busy="busy" @confirm="act(() => api.deleteAward!(a.id))" /></div>
      </div>
      <p class="muted">{{ t("badges.awardHint") }}</p>
      <p v-if="!standing.ready && !standing.award" class="note warn">{{ t("badges.notReady", [standing.year]) }}</p>
      <form class="fields" @submit.prevent="act(() => api.saveAward!({ member_id: standing.member_id, year: awardYear, level }))">
        <label class="field"><span>{{ t("badges.badge") }}</span>
          <select v-model="level"><option v-for="l in LEVELS" :key="l" :value="l">{{ t(`badges.levels.${l}`) }}</option></select>
        </label>
        <label class="field"><span>{{ t("badges.year") }}</span><input v-model.number="awardYear" type="number" min="1950" :max="today.slice(0, 4)" required /></label>
        <button type="submit" :disabled="busy">{{ t("badges.give") }}</button>
      </form>
    </template>
  </section>
</template>

<style scoped>
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px 12px;
}
.what {
  flex: 1 1 220px;
  min-width: 0;
  overflow-wrap: anywhere;
}
h2 {
  overflow-wrap: anywhere;
  min-width: 0;
}
</style>
