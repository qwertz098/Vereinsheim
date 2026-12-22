<script setup lang="ts">
// The Sports Badge's setting: whether coaches enter for their groups..
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";

const { t } = useI18n();
const { error, busy, run } = useAction();
const coaches = ref<boolean | null>(null);
const saved = ref(false);
interface Settings { coach_entries: boolean }
onMounted(() => run(async () => (coaches.value = (await api.get<Settings>("/badges/settings")).coach_entries)));
const save = () =>
  run(async () => {
    coaches.value = (await api.patch<Settings>("/badges/settings", { coach_entries: coaches.value })).coach_entries;
    saved.value = true;
  });
</script>

<template>
  <form v-if="coaches !== null" class="card stack" @submit.prevent="save" @input="saved = false">
    <ErrorNote :error="error" />
    <label class="check"><input v-model="coaches" type="checkbox" /> {{ t("badges.coachEntries") }}</label>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>
