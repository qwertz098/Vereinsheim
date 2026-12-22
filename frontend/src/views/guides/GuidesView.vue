<script setup lang="ts">
// Guided procedures: what can be started, what is under way, what is finished.
import { computed, nextTick, onMounted, ref, useTemplateRef } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay } from "../../dates";
import { keepGuide } from "../../guides";
import PeopleForm from "./PeopleForm.vue";
import { type Guide, type GuideRow, type Kind, peopleText } from "./types";

const { t, locale } = useI18n();
const router = useRouter();
const { error, busy, run } = useAction();
const kinds = ref<Kind[]>([]);
const items = ref<GuideRow[]>([]);
const starting = ref<Kind | null>(null);
const underWay = computed(() => items.value.filter((g) => !g.finished_on));
const finished = computed(() => items.value.filter((g) => g.finished_on));
const heading = useTemplateRef<HTMLElement>("heading");
const formHeading = useTemplateRef<HTMLElement>("formHeading");
const setup = computed(() => items.value.find((g) => g.kind === "setup"));

async function load(): Promise<void> {
  const data = await api.get<{ kinds: Kind[]; items: GuideRow[] }>("/guides");
  kinds.value = data.kinds;
  items.value = data.items;
}
const people = useAction(); // its own errors, shown in the form
const start = (kind: Kind, sides: { leaving: number[]; joining: number[] } = { leaving: [], joining: [] }, form = false) =>
  (form ? people.run : run)(async () => {
    const g = await api.post<Guide>("/guides", { kind, ...sides });
    await router.push({ name: "guide", params: { id: g.id } });
  });
function choose(kind: Kind): void {
  if (kind === "setup") void start(kind);
  else {
    starting.value = kind;
    void nextTick(() => formHeading.value?.focus({ preventScroll: true }));
  }
}
const remove = (g: GuideRow) =>
  run(async () => {
    await api.del(`/guides/${g.id}`);
    await load();
  });
onMounted(() => {
  keepGuide(null);
  // after "Finish" the button is gone: go on from the heading
  if (document.activeElement === document.body) heading.value?.focus({ preventScroll: true });
  void run(load);
});
</script>

<template>
  <h1 ref="heading" tabindex="-1">{{ t("nav.guides") }}</h1>
  <p class="muted">{{ t("guides.intro") }}</p>
  <ErrorNote :error="error" />
  <section v-if="underWay.length" class="card">
    <h2>{{ t("guides.underWay") }}</h2>
    <ul class="runs">
      <li v-for="g in underWay" :key="g.id">
        <div class="what">
          <RouterLink :to="{ name: 'guide', params: { id: g.id } }">{{ t(`guides.kinds.${g.kind}.name`) }}</RouterLink>
          <span v-if="peopleText(g)">{{ peopleText(g) }}</span>
          <span class="muted small">{{ t("guides.startedBy", [formatDay(g.created_on, locale), g.created_by]) }}</span>
        </div>
        <span class="muted num">{{ t("guides.progress", [g.done ?? 0, g.steps_total ?? 0]) }}</span>
        <DeleteButton :label="t('common.delete')" :question="t('guides.confirmDelete')" :busy="busy" @confirm="remove(g)" />
      </li>
    </ul>
  </section>

  <h2>{{ t("guides.start") }}</h2>
  <div class="kinds">
    <section v-for="kind in kinds" :key="kind" class="card kind">
      <h3>{{ t(`guides.kinds.${kind}.name`) }}</h3>
      <p class="muted">{{ t(`guides.kinds.${kind}.text`) }}</p>
      <button type="button" :class="{ primary: starting !== kind }" :disabled="busy" @click="choose(kind)">
        {{ kind === "setup" && setup ? t("guides.open") : t("guides.begin") }}
      </button>
    </section>
  </div>
  <section v-if="starting" :key="starting" v-reveal="starting" class="card stack">
    <h2 ref="formHeading" tabindex="-1">{{ t(`guides.kinds.${starting}.name`) }}</h2>
    <PeopleForm :kind="starting" :submit="t('guides.begin')" :busy="people.busy.value" @save="(sides) => starting && start(starting, sides, true)" @cancel="starting = null" />
    <ErrorNote :error="people.error.value" />
  </section>

  <section v-if="finished.length" class="card after">
    <h2>{{ t("guides.finished") }}</h2>
    <ul class="runs">
      <li v-for="g in finished" :key="g.id">
        <div class="what">
          <RouterLink :to="{ name: 'guide', params: { id: g.id } }">{{ t(`guides.kinds.${g.kind}.name`) }}</RouterLink>
          <span v-if="peopleText(g)">{{ peopleText(g) }}</span>
        </div>
        <span class="muted">{{ t("guides.finishedOn", [formatDay(g.finished_on, locale)]) }}</span>
        <DeleteButton :label="t('common.delete')" :question="t('guides.confirmDelete')" :busy="busy" @confirm="remove(g)" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
h1:focus,
h2:focus {
  outline: none;
}
.kinds {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(240px, 100%), 1fr));
  gap: 12px;
}
.kind {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}
.kind h3,
.kind p {
  margin: 0;
}
.kind button {
  margin-top: auto;
}
.kinds + .card,
.after {
  margin-top: 16px;
}
.runs {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
}
.runs li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 16px;
  padding: 8px 0;
  border-top: 1px solid var(--line);
}
.what {
  flex: 1 1 240px;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.85rem;
}
</style>
