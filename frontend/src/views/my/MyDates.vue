<script setup lang="ts">
// The club's dates of the coming year, with those only members see.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import DateRow from "./DateRow.vue";
import type { MyDate } from "./types";

const { t } = useI18n();
const { error, run } = useAction();
const items = ref<MyDate[] | null>(null);
onMounted(() => run(async () => (items.value = (await api.get<{ items: MyDate[] }>("/public/my/dates")).items)));
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.tabs.dates") }}</h1>
    <ErrorNote :error="error" />
    <div v-for="d in items ?? []" :key="d.id" class="card"><DateRow :date="d" /></div>
    <p v-if="items && !items.length" class="muted">{{ t("my.noDates") }}</p>
  </div>
</template>
