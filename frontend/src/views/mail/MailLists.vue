<script setup lang="ts">
// Distribution lists: everyone of a group, department or the club (and their contacts); only allowed senders.
import { computed, nextTick, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { useStructure } from "./structure";
import type { Level, MailList, Role } from "./types";

interface Form {
  id: number | null;
  local: string;
  kind: Level;
  ref_id: number | null;
  roles: Role[];
  include_contacts: boolean;
  duty: boolean;
  allow_contacts: boolean;
  allow_board: boolean;
  allow_members: boolean;
  extra: string;
  description: string;
}

const ROLES: Role[] = ["participant", "coach", "helper"];
const { t } = useI18n();
const items = ref<MailList[]>([]);
const form = ref<Form | null>(null);
const formEl = ref<HTMLFormElement | null>(null);
const { departments, groups, loadStructure } = useStructure();
const { error, busy, run } = useAction();
const refs = computed(() => (form.value?.kind === "department" ? departments.value : groups.value));

onMounted(() =>
  run(async () => {
    await loadStructure();
    items.value = (await api.get<{ items: MailList[] }>("/mail/lists")).items;
  }),
);

function edit(x: MailList | null): void {
  form.value = x
    ? { ...x, roles: [...x.roles], extra: x.extra_senders.join("\n") }
    : {
        id: null,
        local: "",
        kind: "group",
        ref_id: null,
        roles: [...ROLES],
        include_contacts: true,
        duty: false,
        allow_contacts: true,
        allow_board: true,
        allow_members: false,
        extra: "",
        description: "",
      };
  void nextTick(() => formEl.value?.scrollIntoView({ behavior: "smooth", block: "center" }));
}

const save = () =>
  run(async () => {
    const f = form.value;
    if (!f) return;
    const body = {
      local: f.local,
      roles: f.roles,
      include_contacts: f.include_contacts,
      duty: f.duty,
      allow_contacts: f.allow_contacts,
      allow_board: f.allow_board,
      allow_members: f.allow_members,
      extra_senders: f.extra
        .split(/[\s,;]+/)
        .map((s) => s.trim())
        .filter(Boolean),
      description: f.description,
    };
    const answer =
      f.id === null
        ? await api.post<{ items: MailList[] }>("/mail/lists", { ...body, kind: f.kind, ref_id: f.kind === "club" ? null : f.ref_id })
        : await api.patch<{ items: MailList[] }>(`/mail/lists/${f.id}`, body);
    items.value = answer.items;
    form.value = null;
  });

const remove = (x: MailList) =>
  run(async () => {
    items.value = (await api.del<{ items: MailList[] }>(`/mail/lists/${x.id}`)).items;
  });
</script>

<template>
  <p class="muted">{{ t("mail.lists.intro") }}</p>
  <ErrorNote :error="error" />
  <div class="actions top">
    <button type="button" class="primary" @click="edit(null)">{{ t("mail.lists.add") }}</button>
  </div>

  <form v-if="form" ref="formEl" class="card stack" @submit.prevent="save">
    <h2>{{ form.id === null ? t("mail.lists.add") : form.local }}</h2>
    <div class="fields">
      <label class="field">
        <span>{{ t("mail.address") }}</span>
        <input v-model="form.local" required maxlength="64" pattern="[A-Za-z0-9][A-Za-z0-9._\-]*" autocapitalize="off" />
      </label>
      <label class="field">
        <span>{{ t("mail.lists.kind") }}</span>
        <select v-model="form.kind" :disabled="form.id !== null">
          <option value="group">{{ t("mail.level.group") }}</option>
          <option value="department">{{ t("mail.level.department") }}</option>
          <option value="club">{{ t("mail.level.club") }}</option>
        </select>
      </label>
      <label v-if="form.kind !== 'club'" class="field">
        <span>{{ t(`mail.level.${form.kind}`) }}</span>
        <select v-model="form.ref_id" required :disabled="form.id !== null">
          <option v-for="o in refs" :key="o.id" :value="o.id">{{ o.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("mail.description") }}</span>
        <input v-model="form.description" maxlength="200" />
      </label>
    </div>
    <fieldset v-if="form.kind === 'group'">
      <legend>{{ t("mail.lists.roles") }}</legend>
      <label v-for="r in ROLES" :key="r" class="check"><input v-model="form.roles" type="checkbox" :value="r" /> {{ t(`mail.role.${r}`) }}</label>
    </fieldset>
    <label class="check"><input v-model="form.include_contacts" type="checkbox" /> {{ t("mail.lists.includeContacts") }}</label>
    <label class="check"><input v-model="form.duty" type="checkbox" /> {{ t("mail.lists.duty") }}</label>
    <fieldset>
      <legend>{{ t("mail.lists.mayWrite") }}</legend>
      <label class="check"><input v-model="form.allow_contacts" type="checkbox" /> {{ t("mail.lists.allowContacts") }}</label>
      <label class="check"><input v-model="form.allow_board" type="checkbox" /> {{ t("mail.lists.allowBoard") }}</label>
      <label class="check"><input v-model="form.allow_members" type="checkbox" /> {{ t("mail.lists.allowMembers") }}</label>
      <label class="field">
        <span>{{ t("mail.lists.extra") }}</span>
        <textarea v-model="form.extra" rows="2" autocapitalize="off" />
      </label>
    </fieldset>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
    </div>
  </form>

  <div v-if="items.length" class="card">
    <table class="list">
      <thead>
        <tr>
          <th>{{ t("mail.address") }}</th>
          <th>{{ t("mail.lists.reaches") }}</th>
          <th>{{ t("mail.lists.senders") }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <tr v-for="x in items" :key="x.id">
          <td :data-label="t('mail.address')">
            <strong>{{ x.address }}</strong>
            <div class="muted">{{ x.kind === "club" ? t("mail.level.club") : x.ref_name }}</div>
          </td>
          <td :data-label="t('mail.lists.reaches')">
            {{ t("mail.lists.people", x.recipients) }}
            <span v-if="x.duty" class="tag">{{ t("mail.lists.dutyTag") }}</span>
            <p v-for="(w, i) in x.warnings" :key="i" class="warn">{{ w }}</p>
          </td>
          <td :data-label="t('mail.lists.senders')">
            <span v-if="x.senders.length">{{ x.senders.join(", ") }}</span>
            <span v-else class="bad">{{ t("mail.lists.noSenders") }}</span>
          </td>
          <td>
            <div class="row-actions">
              <button type="button" @click="edit(x)">{{ t("common.edit") }}</button>
              <DeleteButton :label="t('common.delete')" :question="t('mail.lists.confirmDelete', [x.address])" :busy="busy" @confirm="remove(x)" />
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-else class="muted">{{ t("mail.lists.none") }}</p>
</template>

<style scoped>
.top {
  margin: 0 0 12px;
}
form.card {
  margin-bottom: 12px;
}
fieldset {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px 12px;
}
fieldset .field {
  flex-basis: 100%;
}
.bad {
  color: var(--danger);
}
.warn {
  margin: 4px 0 0;
  font-size: 0.85rem;
  color: var(--warn);
}
.tag {
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 0.75rem;
  background: var(--accent-soft);
}
</style>
