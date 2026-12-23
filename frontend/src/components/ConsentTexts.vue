<script setup lang="ts">
// The consent texts of a public page, each with a yes/no choice; required ones must be agreed. `spoken`: a coach enters
// what somebody says, and may leave texts open.
import { useI18n } from "vue-i18n";

export interface PublicText {
  id: number;
  topic: string;
  required: boolean;
  title: string;
  body: string;
  html: string;
  agreed: boolean | null;
}

defineProps<{ texts: PublicText[]; answers: Record<number, boolean | null>; spoken?: boolean }>();
const { t } = useI18n();

function termsLink(text: PublicText): string {
  const body = text.body.trim();
  return /^(https:\/\/\S+|\/(?![/\\])\S*)$/.test(body) ? body : "/terms/terms";
}
</script>

<template>
  <section v-for="text in texts" :key="text.id" class="card stack text">
    <h2>{{ text.title }} <span v-if="text.required" class="muted req">({{ t("consents.required") }})</span></h2>
    <!-- the club's terms of use (topic "terms"): Markdown or a link, shown on a page of their own -->
    <p v-if="text.topic === 'terms'">
      <a :href="termsLink(text)" target="_blank" rel="noopener">{{ t("terms.read") }}</a>
    </p>
    <details v-else>
      <summary>{{ t("consents.read") }}</summary>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
      <div class="prose body" v-html="text.html" />
    </details>
    <div class="choice" role="radiogroup" :aria-label="text.title">
      <label class="check"><input v-model="answers[text.id]" type="radio" :name="`t${text.id}`" :value="true" :required="!spoken" /> {{ t(spoken ? "coachApp.consent.yes" : "consents.yes") }}</label>
      <label v-if="!text.required" class="check"><input v-model="answers[text.id]" type="radio" :name="`t${text.id}`" :value="false" /> {{ t(spoken ? "coachApp.consent.no" : "consents.no") }}</label>
    </div>
  </section>
</template>

<style scoped>
.body {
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
