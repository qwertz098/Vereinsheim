<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { me, type Role } from "../../session";

interface Token {
  id: number;
  name: string;
  user_login: string;
  roles: Role[];
  created_at: string;
  last_used_at: string | null;
}

const { t, d } = useI18n();
const tokens = ref<Token[]>([]);
const name = ref("");
const roles = ref<Role[]>([...(me.value?.roles ?? [])]);
const fresh = ref<string | null>(null);
const { error, busy, run } = useAction();

async function load(): Promise<void> {
  tokens.value = (await api.get<{ items: Token[] }>("/api-tokens")).items;
}

const create = () =>
  run(async () => {
    fresh.value = (await api.post<Token & { token: string }>("/api-tokens", { name: name.value, roles: roles.value })).token;
    name.value = "";
    await load();
  });
const remove = (tok: Token) =>
  run(async () => {
    await api.del(`/api-tokens/${tok.id}`);
    await load();
  });

onMounted(() => run(load));
</script>

<template>
  <div class="stack">
    <p class="muted">
      {{ t("settings.tokens.intro") }}
      <RouterLink :to="{ name: 'settings', params: { tab: 'api' } }">{{ t("settings.tabs.api") }}</RouterLink>
    </p>
    <ErrorNote :error="error" />
    <div v-if="fresh" class="note ok">
      <p>{{ t("settings.tokens.copyNow") }}</p>
      <code class="token">{{ fresh }}</code>
    </div>
    <div class="card">
      <p v-if="!tokens.length" class="muted">{{ t("settings.tokens.none") }}</p>
      <table v-else class="list">
        <thead>
          <tr>
            <th>{{ t("settings.tokens.name") }}</th>
            <th>{{ t("settings.tokens.owner") }}</th>
            <th>{{ t("roles.title") }}</th>
            <th>{{ t("settings.tokens.created") }}</th>
            <th>{{ t("settings.tokens.lastUsed") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="tok in tokens" :key="tok.id">
            <td :data-label="t('settings.tokens.name')">{{ tok.name }}</td>
            <td :data-label="t('settings.tokens.owner')">{{ tok.user_login }}</td>
            <td :data-label="t('roles.title')">{{ tok.roles.map((r) => t(`roles.${r}`)).join(", ") || t("roles.none") }}</td>
            <td :data-label="t('settings.tokens.created')" class="num">{{ d(new Date(tok.created_at), "date") }}</td>
            <td :data-label="t('settings.tokens.lastUsed')" class="num">
              {{ tok.last_used_at ? d(new Date(tok.last_used_at), "datetime") : "–" }}
            </td>
            <td><DeleteButton :label="t('common.delete')" :question="t('settings.tokens.confirmDelete', [tok.name])" :busy="busy" @confirm="remove(tok)" /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <form class="card actions" @submit.prevent="create">
      <label class="field grow">
        <span>{{ t("settings.tokens.name") }}</span>
        <input v-model="name" required maxlength="200" :placeholder="t('settings.tokens.namePlaceholder')" />
      </label>
      <fieldset v-if="(me?.roles.length ?? 0) > 1" class="token-roles">
        <legend>{{ t("settings.tokens.roles") }}</legend>
        <label v-for="r in me?.roles" :key="r" class="check"><input v-model="roles" type="checkbox" :value="r" /> {{ t(`roles.${r}`) }}</label>
      </fieldset>
      <button class="primary" type="submit" :disabled="busy">{{ t("settings.tokens.create") }}</button>
    </form>
  </div>
</template>

<style scoped>
.token-roles {
  border: 0;
  padding: 0;
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
}
.token-roles legend {
  font-size: 0.85em;
  color: var(--muted);
}
.token {
  display: block;
  word-break: break-all;
  user-select: all;
  font-family: ui-monospace, monospace;
}
.grow {
  flex: 1;
  min-width: 200px;
}
form.actions {
  align-items: flex-end;
  margin-top: 0;
}
</style>
