<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { type Me, me } from "../../session";

const { t, d } = useI18n();
const users = ref<Me[]>([]);
const error = ref<unknown>(null);
const form = reactive({ login: "", name: "", email: "", password: "" });

async function load(): Promise<void> {
  users.value = (await api.get<{ items: Me[] }>("/admin-users")).items;
}

async function guarded(work: () => Promise<unknown>): Promise<void> {
  error.value = null;
  try {
    await work();
    await load();
  } catch (err) {
    error.value = err;
  }
}

const add = () =>
  guarded(async () => {
    await api.post("/admin-users", form);
    Object.assign(form, { login: "", name: "", email: "", password: "" });
  });
const toggle = (u: Me) => guarded(() => api.patch(`/admin-users/${u.id}`, { disabled: !u.disabled }));
const remove = (u: Me) =>
  guarded(async () => {
    if (confirm(t("settings.admins.confirmDelete", [u.login]))) await api.del(`/admin-users/${u.id}`);
  });
const resetPassword = (u: Me) =>
  guarded(async () => {
    const password = prompt(t("settings.admins.newPasswordFor", [u.login]));
    if (password) await api.patch(`/admin-users/${u.id}`, { password });
  });

onMounted(() => guarded(async () => undefined));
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
            <td>
              {{ u.login }}
              <span v-if="u.disabled">({{ t("settings.admins.disabled") }})</span>
            </td>
            <td>{{ u.name }}</td>
            <td>{{ u.email }}</td>
            <td class="num">{{ d(new Date(u.created_at), "date") }}</td>
            <td class="row-actions">
              <button type="button" @click="resetPassword(u)">{{ t("settings.admins.setPassword") }}</button>
              <button v-if="u.id !== me?.id" type="button" @click="toggle(u)">
                {{ u.disabled ? t("settings.admins.enable") : t("settings.admins.disable") }}
              </button>
              <button v-if="u.id !== me?.id" type="button" class="danger" @click="remove(u)">
                {{ t("common.delete") }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <form class="card stack" @submit.prevent="add">
      <h2>{{ t("settings.admins.add") }}</h2>
      <p class="muted">{{ t("settings.admins.equalRights") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("settings.admins.login") }}</span><input v-model="form.login" required /></label>
        <label class="field"><span>{{ t("settings.admins.name") }}</span><input v-model="form.name" /></label>
        <label class="field"><span>{{ t("settings.admins.email") }}</span><input v-model="form.email" type="email" /></label>
        <label class="field">
          <span>{{ t("settings.admins.password") }}</span>
          <input v-model="form.password" type="password" autocomplete="new-password" minlength="10" required />
        </label>
      </div>
      <div class="actions"><button class="primary" type="submit">{{ t("common.add") }}</button></div>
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
