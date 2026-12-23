<script setup lang="ts">
// The log of sent messages, newest first, a page at a time.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { audienceText, stateText } from "./texts";
import type { Message } from "./types";

const { t, d } = useI18n();
const PAGE = 50;
const items = ref<Message[]>([]);
const total = ref(0);
const offset = ref(0);
const loaded = ref(false);
const { error, busy, run } = useAction();
const range = computed(() => ({ from: offset.value + 1, to: offset.value + items.value.length, total: total.value }));

async function load(at: number): Promise<void> {
  await run(async () => {
    const page = await api.get<{ total: number; items: Message[] }>("/messages", { limit: PAGE, offset: at });
    items.value = page.items;
    total.value = page.total;
    offset.value = at;
  });
  loaded.value = true;
}

onMounted(() => load(0));
</script>

<template>
  <ErrorNote :error="error" />
  <p v-if="loaded && !items.length" class="muted">{{ t("messages.log.empty") }}</p>
  <div v-else-if="items.length" class="card">
    <table class="list">
      <thead>
        <tr>
          <th>{{ t("messages.log.when") }}</th>
          <th>{{ t("messages.subject") }}</th>
          <th>{{ t("messages.log.to") }}</th>
          <th>{{ t("messages.log.channels") }}</th>
          <th>{{ t("messages.log.state") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in items" :key="m.id">
          <td class="when">
            <RouterLink :to="{ name: 'message', params: { id: m.id } }">{{ d(new Date(m.created_at), "datetime") }}</RouterLink>
          </td>
          <td :data-label="t('messages.subject')" class="wrap">{{ m.subject || "–" }}</td>
          <td :data-label="t('messages.log.to')">{{ audienceText(m) }}</td>
          <td :data-label="t('messages.log.channels')">{{ m.channels.map((c) => t(`messages.channels.${c}`)).join(", ") }}</td>
          <td :data-label="t('messages.log.state')">{{ stateText(m) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div v-if="total > PAGE" class="actions pager">
    <button type="button" :disabled="busy || offset === 0" @click="load(Math.max(0, offset - PAGE))">{{ t("messages.log.newer") }}</button>
    <span class="muted num">{{ t("messages.log.range", range) }}</span>
    <button type="button" :disabled="busy || offset + PAGE >= total" @click="load(offset + PAGE)">{{ t("messages.log.older") }}</button>
  </div>
</template>

<style scoped>
.when {
  white-space: nowrap;
}
.pager {
  align-items: center;
  margin-top: 12px;
}
</style>
