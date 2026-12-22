<script setup lang="ts">
// Function addresses: vorstand@, kasse@, tennis@ … forwarded to whoever holds the role today.
import { computed, nextTick, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import type { MemberHit } from "../../types";
import { useStructure } from "./structure";
import type { FunctionAddress } from "./types";
import WbIcon from "../../components/WbIcon.vue";

interface Form {
  id: number | null;
  local: string;
  kind: FunctionAddress["kind"];
  ref_id: number | null;
  who: FunctionAddress["who"];
  members: { id: number; name: string }[];
  board: boolean;
  description: string;
}

const { t } = useI18n();
const items = ref<FunctionAddress[]>([]);
const form = ref<Form | null>(null);
// a warning that every address has stands once above the table; whom it is about stands in the row already
const general = (a: FunctionAddress) => a.warnings.map((w) => w.replace(` (${a.external.join(", ")})`, ""));
const shared = computed(() => (items.value.length > 1 ? general(items.value[0] as FunctionAddress).filter((w) => items.value.every((a) => general(a).includes(w))) : []));
const formEl = ref<HTMLFormElement | null>(null);
const { departments, groups, loadStructure } = useStructure();
const { error, busy, run } = useAction();
const refs = computed(() => (form.value?.kind === "department" ? departments.value : groups.value));

onMounted(() =>
  run(async () => {
    await loadStructure();
    items.value = (await api.get<{ items: FunctionAddress[] }>("/mail/addresses")).items;
  }),
);

function edit(a: FunctionAddress | null): void {
  form.value = a
    ? {
        id: a.id,
        local: a.local,
        kind: a.kind,
        ref_id: a.ref_id,
        who: a.who,
        members: a.member_ids.map((id, i) => ({ id, name: a.member_names[i] || `#${id}` })),
        board: a.board,
        description: a.description,
      }
    : { id: null, local: "", kind: "function", ref_id: null, who: "contact", members: [], board: false, description: "" };
  void nextTick(() => formEl.value?.scrollIntoView({ behavior: "smooth", block: "center" }));
}

function pick(m: MemberHit): void {
  form.value?.members.push({ id: m.id, name: `${m.first_name} ${m.last_name}` });
}

const save = () =>
  run(async () => {
    const f = form.value;
    if (!f) return;
    const common = { local: f.local, who: f.who, member_ids: f.members.map((m) => m.id), board: f.board, description: f.description };
    const answer =
      f.id === null
        ? await api.post<{ items: FunctionAddress[] }>("/mail/addresses", { ...common, kind: f.kind, ref_id: f.ref_id })
        : await api.patch<{ items: FunctionAddress[] }>(`/mail/addresses/${f.id}`, common);
    items.value = answer.items;
    form.value = null;
  });

const remove = (a: FunctionAddress) =>
  run(async () => {
    items.value = (await api.del<{ items: FunctionAddress[] }>(`/mail/addresses/${a.id}`)).items;
  });

const generate = () =>
  run(async () => {
    items.value = (await api.post<{ items: FunctionAddress[] }>("/mail/addresses/generate")).items;
  });

function target(a: FunctionAddress): string {
  if (a.kind === "function") return a.member_names.filter(Boolean).join(", ") || t("mail.addresses.nobody");
  const where = a.kind === "club" ? t("mail.level.club") : a.ref_name;
  return `${t(`mail.who.${a.who}`)} · ${where}`;
}
</script>

<template>
  <p class="muted">{{ t("mail.addresses.intro") }}</p>
  <ErrorNote :error="error" />
  <div class="actions top">
    <button type="button" class="primary" @click="edit(null)">{{ t("mail.addresses.add") }}</button>
    <button type="button" :disabled="busy" @click="generate">{{ t("mail.addresses.generate") }}</button>
  </div>

  <form v-if="form" ref="formEl" class="card stack" @submit.prevent="save">
    <h2>{{ form.id === null ? t("mail.addresses.add") : form.local }}</h2>
    <div class="fields">
      <label class="field">
        <span>{{ t("mail.address") }}</span>
        <input v-model="form.local" required maxlength="64" pattern="[A-Za-z0-9][A-Za-z0-9._\-]*" autocapitalize="off" />
      </label>
      <label class="field wide">
        <span>{{ t("mail.addresses.kind") }}</span>
        <select v-model="form.kind" :disabled="form.id !== null">
          <option value="function">{{ t("mail.level.function") }}</option>
          <option value="club">{{ t("mail.level.club") }}</option>
          <option value="department">{{ t("mail.level.department") }}</option>
          <option value="group">{{ t("mail.level.group") }}</option>
        </select>
      </label>
      <label v-if="form.kind === 'department' || form.kind === 'group'" class="field">
        <span>{{ t(`mail.level.${form.kind}`) }}</span>
        <select v-model="form.ref_id" required :disabled="form.id !== null">
          <option v-for="o in refs" :key="o.id" :value="o.id">{{ o.name }}</option>
        </select>
      </label>
      <label v-if="form.kind !== 'function'" class="field">
        <span>{{ t("mail.addresses.who") }}</span>
        <select v-model="form.who">
          <option value="contact">{{ t("mail.who.contact") }}</option>
          <option value="deputy">{{ t("mail.who.deputy") }}</option>
          <option value="both">{{ t("mail.who.both") }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("mail.description") }}</span>
        <input v-model="form.description" maxlength="200" />
      </label>
    </div>
    <div v-if="form.kind === 'function'" class="stack">
      <div class="chips">
        <span v-for="(m, i) in form.members" :key="m.id" class="chip">
          {{ m.name }}
          <button type="button" :aria-label="t('common.remove')" @click="form.members.splice(i, 1)"><WbIcon name="close" /></button>
        </span>
      </div>
      <MemberPicker :label="t('mail.addresses.holders')" :exclude="form.members.map((m) => m.id)" @pick="pick" />
    </div>
    <label class="check"><input v-model="form.board" type="checkbox" /> {{ t("mail.addresses.board") }}</label>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
    </div>
  </form>

  <p v-for="w in shared" :key="w" class="note warn all">{{ w }}</p>
  <div v-if="items.length" class="card">
    <table class="list">
      <thead>
        <tr>
          <th>{{ t("mail.address") }}</th>
          <th>{{ t("mail.addresses.reaches") }}</th>
          <th>{{ t("mail.addresses.goesTo") }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <tr v-for="a in items" :key="a.id">
          <td :data-label="t('mail.address')">
            <strong>{{ a.address }}</strong>
            <span v-if="a.board" class="tag">{{ t("mail.addresses.boardTag") }}</span>
            <div v-if="a.description" class="muted">{{ a.description }}</div>
          </td>
          <td :data-label="t('mail.addresses.reaches')">{{ target(a) }}</td>
          <td :data-label="t('mail.addresses.goesTo')">
            <span v-if="a.recipients.length">{{ a.recipients.join(", ") }}</span>
            <span v-else class="bad">{{ t("mail.addresses.nobody") }}</span>
            <p v-for="(w, i) in a.warnings.filter((_, n) => !shared.includes(general(a)[n] as string))" :key="i" class="warn">{{ w }}</p>
          </td>
          <td>
            <div class="row-actions">
              <button type="button" @click="edit(a)">{{ t("common.edit") }}</button>
              <DeleteButton :label="t('common.delete')" :question="t('mail.addresses.confirmDelete', [a.address])" :busy="busy" @confirm="remove(a)" />
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-else class="muted">{{ t("mail.addresses.none") }}</p>
</template>

<style scoped>
.top {
  margin: 0 0 12px;
}
form.card {
  margin-bottom: 12px;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 4px 2px 10px;
  border-radius: 999px;
  background: var(--accent-soft);
}
.chip button {
  min-height: 24px;
  padding: 0 6px;
  border: 0;
  background: transparent;
}
.tag {
  display: inline-block;
  white-space: nowrap;
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 0.75rem;
  background: var(--accent-soft);
}
.bad {
  color: var(--danger);
}
.note.all {
  color: var(--fg);
  font-size: inherit;
  margin: 0 0 12px;
}
.warn {
  margin: 4px 0 0;
  font-size: 0.85rem;
  color: var(--warn);
}
</style>
