<script setup lang="ts">
// The consent texts of a public page, each with a yes/no choice; required ones must be agreed.
import { useI18n } from "vue-i18n";

export interface PublicText {
  id: number;
  topic: string;
  required: boolean;
  title: string;
  body: string;
  agreed: boolean | null;
}

defineProps<{ texts: PublicText[]; answers: Record<number, boolean | null> }>();
const { t } = useI18n();
</script>

<template>
  <section v-for="text in texts" :key="text.id" class="card stack text">
    <h2>{{ text.title }} <span v-if="text.required" class="muted req">({{ t("consents.required") }})</span></h2>
    <details>
      <summary>{{ t("consents.read") }}</summary>
      <div class="body">{{ text.body }}</div>
    </details>
    <div class="choice" role="radiogroup" :aria-label="text.title">
      <label class="check"><input v-model="answers[text.id]" type="radio" :name="`t${text.id}`" :value="true" required /> {{ t("consents.yes") }}</label>
      <label v-if="!text.required" class="check"><input v-model="answers[text.id]" type="radio" :name="`t${text.id}`" :value="false" /> {{ t("consents.no") }}</label>
    </div>
  </section>
</template>

<style scoped>
.body {
  white-space: pre-wrap;
  margin-top: 8px;
  max-height: 50vh;
  overflow-y: auto;
}
.choice {
  display: flex;
  gap: 24px;
  flex-wrap: wrap;
}
.req {
  font-size: 0.85rem;
  font-weight: 400;
}
.text + .text {
  margin-top: 12px;
}
</style>
