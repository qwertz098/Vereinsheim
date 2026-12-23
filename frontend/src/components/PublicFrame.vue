<script setup lang="ts">
// The frame of every public page: club mark (its logo or the Vereinsheim mark in its colours) and name, language
// switch, the club's colour, and the page footer. `heading`: the club's name is the page's heading (home page).
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import { formsUnderstood, understandForms } from "../demo";
import { fullName, look } from "../theme";
import BrandMark from "./BrandMark.vue";
import LanguageSwitch from "./LanguageSwitch.vue";
import MadeWith from "./MadeWith.vue";
import TermsLinks from "./TermsLinks.vue";

defineProps<{ heading?: boolean }>();
const wide = ref(false);
const { t } = useI18n();
</script>

<template>
  <div class="public">
    <header>
      <BrandMark :size="heading ? 48 : 44" @wide="wide = $event" />
      <component :is="heading ? 'h1' : 'strong'" class="name" :class="{ 'name-beside-wide': wide }">
        {{ fullName() }}
      </component>
      <LanguageSwitch />
    </header>
    <main>
      <!-- the demo's public forms: nobody may take its domain for a club that asks for real data -->
      <div v-if="look.demo && !heading && !formsUnderstood" class="card stack demo-forms" role="alertdialog">
        <h2>{{ t("demo.formsTitle") }}</h2>
        <p>{{ t("demo.formsText") }}</p>
        <button type="button" class="primary" @click="understandForms">{{ t("demo.formsOk") }}</button>
      </div>
      <slot v-else />
    </main>
    <TermsLinks />
    <MadeWith />
  </div>
</template>

<style scoped>
.public {
  max-width: 720px;
  margin: 0 auto;
  padding: 16px 16px 24px;
}
header {
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 4px solid var(--accent);
  padding-bottom: 12px;
  margin-bottom: 16px;
}
.name {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-size: 1.2rem;
  overflow-wrap: anywhere;
}
h1.name {
  font-size: 1.45rem;
}
main {
  padding-bottom: 24px;
}
@media print {
  .lang,
  .terms-links,
  .made-with {
    display: none;
  }
  .public {
    max-width: none;
    padding: 0;
  }
}
.demo-forms {
  border: 2px solid var(--warn);
}
</style>
