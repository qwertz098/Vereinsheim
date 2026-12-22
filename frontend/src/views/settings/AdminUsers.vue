<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { loadMe, type Me, me, ROLES, type Role } from "../../session";

const { t, d } = useI18n();
const users = ref<Me[]>([]);
const { error, busy, run } = useAction();
const blank = { login: "", name: "", email: "", password: "", repeat: "", roles: [] as Role[] };
const form = reactive({ ...blank, roles: [] as Role[] });
const editing = ref<Me | null>(null);
const edit = reactive({ name: "", email: "", password: "", repeat: "", roles: [] as Role[] });
const roleNames = (roles: Role[]) => roles.map((r) => t(`roles.${r}`)).join(", ") || t("roles.none");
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
  await act(() =>
    api.post("/admin-users", { login: form.login, name: form.name, email: form.email, password: form.password, roles: form.roles }),
  );
  if (!error.value) Object.assign(form, { ...blank, roles: [] });
}

function startEdit(u: Me): void {
  editing.value = u;
  Object.assign(edit, { name: u.name, email: u.email, password: "", repeat: "", roles: [...u.roles] });
  mismatch.value = false;
}

async function saveEdit(): Promise<void> {
  if (!editing.value) return;
  mismatch.value = edit.password !== edit.repeat;
  if (mismatch.value) return;
  const body: Record<string, unknown> = { name: edit.name, email: edit.email, roles: edit.roles };
  if (edit.password) body.password = edit.password;
  const id = editing.value.id;
  await act(() => api.patch(`/admin-users/${id}`, body));
  if (error.value) return;
  editing.value = null;
  if (id === me.value?.id) await loadMe(); // own roles: what the app shows changes at once
}

const toggle = (u: Me) => act(() => api.patch(`/admin-users/${u.id}`, { disabled: !u.disabled }));
const remove = (u: Me) =>
  act(() => api.del(`/admin-users/${u.id}`));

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
            <th>{{ t("roles.title") }}</th>
            <th>{{ t("settings.admins.since") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in users" :key="u.id" :class="{ muted: u.disabled }">
            <td :data-label="t('settings.admins.login')" class="long">
              {{ u.login }}
              <span v-if="u.disabled">({{ t("settings.admins.disabled") }})</span>
            </td>
            <td :data-label="t('settings.admins.name')">{{ u.name }}</td>
            <td :data-label="t('settings.admins.email')" class="long">{{ u.email }}</td>
            <td :data-label="t('roles.title')">{{ roleNames(u.roles) }}</td>
            <td :data-label="t('settings.admins.since')" class="num">{{ d(new Date(u.created_at), "date") }}</td>
            <td>
              <div class="row-actions">
                <template v-if="u.id === me?.id">
                  <button type="button" @click="startEdit(u)">{{ t("roles.editOwn") }}</button>
                  <RouterLink class="button" :to="{ name: 'settings', params: { tab: 'account' } }">{{ t("settings.tabs.account") }}</RouterLink>
                </template>
                <template v-else>
                  <button type="button" @click="startEdit(u)">{{ t("common.edit") }}</button>
                  <button type="button" @click="toggle(u)">
                    {{ u.disabled ? t("settings.admins.enable") : t("settings.admins.disable") }}
                  </button>
                  <DeleteButton :label="t('common.delete')" :question="t('settings.admins.confirmDelete', [u.login])" :busy="busy" @confirm="remove(u)" />
                </template>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <form v-if="editing" v-reveal="editing.id" class="card stack" @submit.prevent="saveEdit">
      <h2>{{ t("settings.admins.editTitle", [editing.login]) }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("settings.admins.name") }}</span><input v-model="edit.name" maxlength="200" /></label>
        <label class="field"><span>{{ t("settings.admins.email") }}</span><input v-model="edit.email" type="email" /></label>
        <label v-if="editing.id !== me?.id" class="field">
          <span>{{ t("settings.admins.newPassword") }}</span>
          <input v-model="edit.password" type="password" autocomplete="new-password" minlength="10" />
        </label>
        <label v-if="editing.id !== me?.id" class="field">
          <span>{{ t("common.repeatPassword") }}</span>
          <input v-model="edit.repeat" type="password" autocomplete="new-password" />
        </label>
      </div>
      <p v-if="editing.id !== me?.id" class="muted">{{ t("settings.admins.newPasswordHint") }}</p>
      <fieldset class="roles">
        <legend>{{ t("roles.title") }}</legend>
        <label v-for="r in ROLES" :key="r" class="check">
          <input v-model="edit.roles" type="checkbox" :value="r" /> <span><strong>{{ t(`roles.${r}`) }}</strong> – {{ t(`roles.about.${r}`) }}</span>
        </label>
      </fieldset>
      <p v-if="mismatch" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="editing = null">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <form class="card stack" @submit.prevent="add">
      <h2>{{ t("settings.admins.add") }}</h2>
      <p class="muted">{{ t("roles.intro") }}</p>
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
      <fieldset class="roles">
        <legend>{{ t("roles.title") }}</legend>
        <label v-for="r in ROLES" :key="r" class="check">
          <input v-model="form.roles" type="checkbox" :value="r" /> <span><strong>{{ t(`roles.${r}`) }}</strong> – {{ t(`roles.about.${r}`) }}</span>
        </label>
      </fieldset>
      <p v-if="mismatch && !editing" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.add") }}</button></div>
    </form>
  </div>
</template>

<style scoped>
/* addresses have no place to break: they give way in a narrow place, but not down to single letters */
.long {
  overflow-wrap: anywhere;
  min-width: 13ch;
}
.roles {
  border: 0;
  padding: 0;
  margin: 12px 0 0;
  display: grid;
  gap: 6px;
}
.roles legend {
  font-weight: 600;
  margin-bottom: 4px;
}
</style>
