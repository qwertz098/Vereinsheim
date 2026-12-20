<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { type Me, me } from "../../session";

const { t, d } = useI18n();
const users = ref<Me[]>([]);
const { error, busy, run } = useAction();
const blank = { login: "", name: "", email: "", password: "", repeat: "" };
const form = reactive({ ...blank });
const editing = ref<Me | null>(null);
const edit = reactive({ name: "", email: "", password: "", repeat: "" });
const mismatch = ref(false);

async function load(): Promise<void> {
  users.value = (await api.get<{ items: Me[] }>("/admin-users")).items;
}

const act = (work: () => Promise<unknown>) =>
  run(async () => {
    await work();
    await load();
  });

async function add(): Promise<void> {
  mismatch.value = form.password !== form.repeat;
  if (mismatch.value) return;
  await act(() => api.post("/admin-users", { login: form.login, name: form.name, email: form.email, password: form.password }));
  if (!error.value) Object.assign(form, blank);
}

function startEdit(u: Me): void {
  editing.value = u;
  Object.assign(edit, { name: u.name, email: u.email, password: "", repeat: "" });
  mismatch.value = false;
}

async function saveEdit(): Promise<void> {
  if (!editing.value) return;
  mismatch.value = edit.password !== edit.repeat;
  if (mismatch.value) return;
  const body: Record<string, string> = { name: edit.name, email: edit.email };
  if (edit.password) body.password = edit.password;
  const id = editing.value.id;
  await act(() => api.patch(`/admin-users/${id}`, body));
  if (!error.value) editing.value = null;
}

const toggle = (u: Me) => act(() => api.patch(`/admin-users/${u.id}`, { disabled: !u.disabled }));
const remove = (u: Me) =>
  act(async () => {
    if (confirm(t("settings.admins.confirmDelete", [u.login]))) await api.del(`/admin-users/${u.id}`);
  });

onMounted(() => run(load));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="card">
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("settings.admins.login") }}</th>
            <th>{{ t("settings.admins.name") }}</th>
            <th>{{ t("settings.admins.email") }}</th>
            <th>{{ t("settings.admins.since") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in users" :key="u.id" :class="{ muted: u.disabled }">
            <td :data-label="t('settings.admins.login')">
              {{ u.login }}
              <span v-if="u.disabled">({{ t("settings.admins.disabled") }})</span>
            </td>
            <td :data-label="t('settings.admins.name')">{{ u.name }}</td>
            <td :data-label="t('settings.admins.email')">{{ u.email }}</td>
            <td :data-label="t('settings.admins.since')" class="num">{{ d(new Date(u.created_at), "date") }}</td>
            <td class="row-actions">
              <RouterLink v-if="u.id === me?.id" :to="{ name: 'settings', params: { tab: 'account' } }">
                {{ t("settings.tabs.account") }}
              </RouterLink>
              <template v-else>
                <button type="button" @click="startEdit(u)">{{ t("common.edit") }}</button>
                <button type="button" @click="toggle(u)">
                  {{ u.disabled ? t("settings.admins.enable") : t("settings.admins.disable") }}
                </button>
                <button type="button" class="danger" @click="remove(u)">{{ t("common.delete") }}</button>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <form v-if="editing" class="card stack" @submit.prevent="saveEdit">
      <h2>{{ t("settings.admins.editTitle", [editing.login]) }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("settings.admins.name") }}</span><input v-model="edit.name" maxlength="200" /></label>
        <label class="field"><span>{{ t("settings.admins.email") }}</span><input v-model="edit.email" type="email" /></label>
        <label class="field">
          <span>{{ t("settings.admins.newPassword") }}</span>
          <input v-model="edit.password" type="password" autocomplete="new-password" minlength="10" />
        </label>
        <label class="field">
          <span>{{ t("common.repeatPassword") }}</span>
          <input v-model="edit.repeat" type="password" autocomplete="new-password" />
        </label>
      </div>
      <p class="muted">{{ t("settings.admins.newPasswordHint") }}</p>
      <p v-if="mismatch" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="editing = null">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <form class="card stack" @submit.prevent="add">
      <h2>{{ t("settings.admins.add") }}</h2>
      <p class="muted">{{ t("settings.admins.equalRights") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("settings.admins.login") }}</span><input v-model="form.login" required maxlength="200" /></label>
        <label class="field"><span>{{ t("settings.admins.name") }}</span><input v-model="form.name" maxlength="200" /></label>
        <label class="field"><span>{{ t("settings.admins.email") }}</span><input v-model="form.email" type="email" /></label>
        <label class="field">
          <span>{{ t("settings.admins.password") }}</span>
          <input v-model="form.password" type="password" autocomplete="new-password" minlength="10" required />
        </label>
        <label class="field">
          <span>{{ t("common.repeatPassword") }}</span>
          <input v-model="form.repeat" type="password" autocomplete="new-password" required />
        </label>
      </div>
      <p v-if="mismatch && !editing" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.add") }}</button></div>
    </form>
  </div>
</template>

<style scoped>
.row-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
</style>
