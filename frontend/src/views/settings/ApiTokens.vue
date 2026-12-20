<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";

interface Token {
  id: number;
  name: string;
  user_login: string;
  created_at: string;
  last_used_at: string | null;
}

const { t, d } = useI18n();
const tokens = ref<Token[]>([]);
const name = ref("");
const fresh = ref<string | null>(null);
const error = ref<unknown>(null);

async function load(): Promise<void> {
  tokens.value = (await api.get<{ items: Token[] }>("/api-tokens")).items;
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

const create = () =>
  guarded(async () => {
    fresh.value = (await api.post<Token & { token: string }>("/api-tokens", { name: name.value })).token;
    name.value = "";
  });
const remove = (tok: Token) =>
  guarded(async () => {
    if (confirm(t("settings.tokens.confirmDelete", [tok.name]))) await api.del(`/api-tokens/${tok.id}`);
  });

onMounted(() => guarded(async () => undefined));
</script>

<template>
  <div class="stack">
    <p class="muted">
      {{ t("settings.tokens.intro") }}
      <a href="/api/docs" target="_blank" rel="noopener">{{ t("settings.tokens.reference") }}</a>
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
            <th>{{ t("settings.tokens.created") }}</th>
            <th>{{ t("settings.tokens.lastUsed") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="tok in tokens" :key="tok.id">
            <td>{{ tok.name }}</td>
            <td>{{ tok.user_login }}</td>
            <td class="num">{{ d(new Date(tok.created_at), "date") }}</td>
            <td class="num">{{ tok.last_used_at ? d(new Date(tok.last_used_at), "datetime") : "–" }}</td>
            <td><button type="button" class="danger" @click="remove(tok)">{{ t("common.delete") }}</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <form class="card actions" @submit.prevent="create">
      <label class="field grow">
        <span>{{ t("settings.tokens.name") }}</span>
        <input v-model="name" required :placeholder="t('settings.tokens.namePlaceholder')" />
      </label>
      <button class="primary" type="submit">{{ t("settings.tokens.create") }}</button>
    </form>
  </div>
</template>

<style scoped>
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
