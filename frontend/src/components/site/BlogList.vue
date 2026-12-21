<script setup lang="ts">
// A blog: the newest posts first, ten at a time; of one page (`page`, its address) or of the whole website.
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import type { PostsPage } from "../../site/types";
import ErrorNote from "../ErrorNote.vue";
import PostCards from "./PostCards.vue";

const props = defineProps<{ page?: string; first?: PostsPage | null }>();
const { t } = useI18n();
const items = ref(props.first?.items ?? []);
const total = ref(props.first?.total ?? 0);
const error = ref<unknown>(null);
const busy = ref(false);

async function more(reset = false): Promise<void> {
  busy.value = true;
  try {
    const res = await api.get<PostsPage>("/public/homepage/posts", { page: props.page, offset: reset ? 0 : items.value.length, limit: 10 });
    items.value = reset ? res.items : [...items.value, ...res.items];
    total.value = res.total;
  } catch (err) {
    error.value = err;
  } finally {
    busy.value = false;
  }
}

watch(
  () => [props.page, props.first] as const,
  () => {
    if (props.first) {
      items.value = props.first.items;
      total.value = props.first.total;
    } else void more(true);
  },
  { immediate: true },
);
</script>

<template>
  <div class="stack">
    <PostCards :posts="items" />
    <p v-if="!items.length && !busy" class="muted">{{ t("site.noPosts") }}</p>
    <ErrorNote :error="error" />
    <div v-if="items.length < total" class="actions">
      <button type="button" :disabled="busy" @click="more()">{{ t("site.morePosts") }}</button>
    </div>
  </div>
</template>
