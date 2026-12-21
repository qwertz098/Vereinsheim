<script setup lang="ts">
// The parts of a plan or template: in their phases, each an exercise of the library or free text, with minutes and a
// note; add from the library (search as you type), add a free part, move, remove. Shared by plans, templates and the
// coach's link.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { useLatest } from "../../composables";
import { categoryLabel, phaseLabel } from "./labels";
import type { Exercise, ItemInput } from "./types";

const props = defineProps<{ items: ItemInput[]; phases: string[]; search: (q: string) => Promise<Exercise[]>; disabled?: boolean }>();
const emit = defineEmits<{ "update:items": [ItemInput[]]; show: [number] }>();
const { t } = useI18n();
const phase = ref(props.phases[1] ?? props.phases[0] ?? "");
const q = ref("");
const found = ref<Exercise[]>([]);
const free = ref("");
const finder = useLatest(() => props.search(q.value), (v) => (found.value = v));
const total = computed(() => props.items.reduce((sum, i) => sum + (Number(i.minutes) || 0), 0));
const phases = computed(() => [...new Set([...props.phases, ...props.items.map((i) => i.phase)])]);

function put(next: ItemInput[]): void {
  emit("update:items", next);
}
/** New parts go after the last part of their phase (the list stays in phase order). */
function insert(item: ItemInput): void {
  const next = [...props.items];
  const order = phases.value;
  let at = next.length;
  for (let i = next.length - 1; i >= 0; i--) {
    const p = next[i];
    if (p && order.indexOf(p.phase) <= order.indexOf(item.phase)) {
      at = i + 1;
      break;
    }
    at = i;
  }
  next.splice(at, 0, item);
  put(next);
}
function addExercise(e: Exercise): void {
  insert({ phase: phase.value, exercise_id: e.id, title: e.title, minutes: e.minutes ?? 10, note: "" });
}
function addFree(): void {
  if (!free.value.trim()) return;
  insert({ phase: phase.value, exercise_id: null, title: free.value.trim(), minutes: 10, note: "" });
  free.value = "";
}
function change(index: number, patch: Partial<ItemInput>): void {
  put(props.items.map((i, n) => (n === index ? { ...i, ...patch } : i)));
}
function move(index: number, by: number): void {
  const next = [...props.items];
  const [item] = next.splice(index, 1);
  if (!item) return;
  next.splice(Math.max(0, Math.min(next.length, index + by)), 0, item);
  put(next);
}
function remove(index: number): void {
  put(props.items.filter((_, n) => n !== index));
}
</script>

<template>
  <div class="stack">
    <p v-if="!items.length" class="muted">{{ t("training.noParts") }}</p>
    <ol class="parts">
      <li v-for="(item, n) in items" :key="n" class="part">
        <div class="head">
          <span class="phase">{{ phaseLabel(t, item.phase) }}</span>
          <button v-if="item.exercise_id" type="button" class="link title" :disabled="disabled" @click="emit('show', item.exercise_id)">{{ item.title }}</button>
          <input v-else class="title-input" :value="item.title" :aria-label="t('training.partTitle')" maxlength="200" :disabled="disabled" @input="change(n, { title: ($event.target as HTMLInputElement).value })" />
        </div>
        <div class="row">
          <label class="field minutes">
            <span>{{ t("training.minutes") }}</span>
            <input type="number" min="0" max="600" :value="item.minutes" :disabled="disabled" @input="change(n, { minutes: Number(($event.target as HTMLInputElement).value) || 0 })" />
          </label>
          <label class="field part-note">
            <span>{{ t("training.partNote") }}</span>
            <input :value="item.note" maxlength="1000" :disabled="disabled" @input="change(n, { note: ($event.target as HTMLInputElement).value })" />
          </label>
          <div v-if="!disabled" class="tools">
            <button type="button" :aria-label="t('training.up', [item.title])" :disabled="n === 0" @click="move(n, -1)">↑</button>
            <button type="button" :aria-label="t('training.down', [item.title])" :disabled="n === items.length - 1" @click="move(n, 1)">↓</button>
            <button type="button" class="danger" :aria-label="t('training.removePart', [item.title])" @click="remove(n)">✕</button>
          </div>
        </div>
      </li>
    </ol>
    <p class="muted">{{ t("training.totalMinutes", [total]) }}</p>
    <div v-if="!disabled" class="card stack add">
      <label class="field">
        <span>{{ t("training.addTo") }}</span>
        <select v-model="phase">
          <option v-for="p in phases" :key="p" :value="p">{{ phaseLabel(t, p) }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("training.findExercise") }}</span>
        <input v-model="q" type="search" maxlength="100" @input="finder.soon()" @focus="finder.now()" />
      </label>
      <ul v-if="found.length" class="found">
        <li v-for="e in found.slice(0, 12)" :key="e.id">
          <button type="button" class="pick" :aria-label="t('training.addExercise', [e.title])" @click="addExercise(e)">
            <strong>{{ e.title }}</strong>
            <span class="muted">{{ [categoryLabel(t, e.category), e.minutes ? t("training.minutesShort", [e.minutes]) : ""].filter(Boolean).join(" · ") }}</span>
          </button>
        </li>
      </ul>
      <form class="free" @submit.prevent="addFree">
        <label class="field">
          <span>{{ t("training.freePart") }}</span>
          <input v-model="free" maxlength="200" />
        </label>
        <button type="submit" :disabled="!free.trim()">{{ t("training.addFree") }}</button>
      </form>
    </div>
  </div>
</template>

<style scoped>
.parts {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.part {
  border-bottom: 1px solid var(--line);
  padding-bottom: 8px;
}
.head {
  display: flex;
  gap: 8px;
  align-items: baseline;
  flex-wrap: wrap;
  min-width: 0;
}
.phase {
  font-size: 0.8rem;
  color: var(--muted);
  text-transform: uppercase;
}
.title,
.head strong {
  overflow-wrap: anywhere;
  text-align: left;
  white-space: normal;
  min-width: 0;
}
.title-input {
  flex: 1 1 12em;
  min-width: 0;
}
.row {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: flex-end;
}
.minutes {
  width: 6em;
}
.part-note {
  flex: 1 1 10em;
  min-width: 0;
}
.tools {
  display: flex;
  gap: 4px;
}
.found {
  list-style: none;
  margin: 0;
  padding: 0;
}
.pick {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  white-space: normal;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: none;
}
.pick strong {
  overflow-wrap: anywhere;
}
.free {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  flex-wrap: wrap;
}
.free .field {
  flex: 1 1 12em;
  min-width: 0;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
