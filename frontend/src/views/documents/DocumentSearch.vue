<script setup lang="ts">
// Finding the club's documents by their text (backend app/docslink/search.py): Docs has read the copies, the server
// answers with what this account may open, and what opens is the original here. The menu shows the page only then.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";

interface Kind {
  kind: string;
  items: { title: string; text: string; path: string }[];
  more: boolean;
  cut: boolean;
}

const { t } = useI18n();
const { error, busy, run } = useAction();
const q = ref("");
const found = ref<{ q: string; kinds: Kind[] } | null>(null);

const search = () =>
  run(async () => {
    const words = q.value.trim();
    found.value = null;
    const r = await api.post<{ kinds: Kind[] }>("/documents/search", { q: words });
    found.value = { q: words, kinds: r.kinds };
  });
</script>

<template>
  <h1>{{ t("documents.title") }}</h1>
  <div class="stack">
    <form class="card stack" role="search" @submit.prevent="search">
      <p class="muted">{{ t("documents.intro") }}</p>
      <label class="field">
        <span>{{ t("documents.words") }}</span>
        <input v-model="q" type="search" required minlength="2" maxlength="200" autocomplete="off" />
      </label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("documents.search") }}</button>
      </div>
    </form>
    <ErrorNote :error="error" />
    <div role="status" :class="{ empty: !found || found.kinds.length }">
      <p v-if="found && !found.kinds.length" class="card muted">{{ t("documents.none", { q: found.q }) }}</p>
    </div>
    <section v-for="k in found?.kinds" :key="k.kind" class="card stack">
      <h2>{{ t(`settings.docs.kinds.${k.kind}.name`) }}</h2>
      <ul class="hits">
        <li v-for="h in k.items" :key="h.path">
          <div>
            <strong>{{ h.title }}</strong>
            <span v-if="h.text" class="muted">{{ h.text }}</span>
          </div>
          <button type="button" :disabled="busy" :aria-label="t('documents.openNamed', { name: h.title })" @click="run(() => download(h.path))">{{ t("documents.open") }}</button>
        </li>
      </ul>
      <p v-if="k.more" class="muted">{{ t("documents.more") }}</p>
      <p v-if="k.cut" class="muted">{{ t("documents.cut") }}</p>
    </section>
  </div>
</template>

<style scoped>
.empty {
  display: contents;
}
.hits {
  list-style: none;
  margin: 0;
  padding: 0;
}
.hits li {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 10px 0;
}
.hits li + li {
  border-top: 1px solid var(--line);
}
.hits div {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow-wrap: anywhere;
}
.hits button {
  flex: none;
}
</style>
