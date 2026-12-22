<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { loadModules, modules } from "../../modules";
import { loadMe } from "../../session";

const { t } = useI18n();
const { error, run } = useAction();
const ready = ref(false);

onMounted(async () => {
  await run(loadModules);
  ready.value = true;
});

const toggle = (key: string, on: boolean) =>
  run(async () => {
    Object.assign(modules, await api.patch<Record<string, boolean>>("/club/modules", { [key]: on }));
    await loadMe(); // whether there are documents to search depends on the modules
  });
</script>

<template>
  <div class="card stack">
    <p class="muted">{{ t("settings.modules.intro") }}</p>
    <ErrorNote :error="error" />
    <template v-if="ready">
      <label v-for="(on, key) in modules" :key="key" class="module">
        <input type="checkbox" :checked="on" @change="toggle(key, ($event.target as HTMLInputElement).checked)" />
        <span>
          <strong>{{ t(`modules.${key}.name`) }}</strong>
          <span class="muted">{{ t(`modules.${key}.text`) }}</span>
        </span>
      </label>
    </template>
  </div>
</template>

<style scoped>
.module {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}
.module input {
  margin-top: 4px;
}
.module span {
  display: flex;
  flex-direction: column;
}
</style>
