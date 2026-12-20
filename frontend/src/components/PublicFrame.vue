<script setup lang="ts">
// The frame of every public page: club mark (its logo or the Vereinsheim mark in its colours) and name, language
// switch, the club's colour, and the page footer. `heading`: the club's name is the page's heading (home page).
import { ref } from "vue";

import { fullName } from "../theme";
import BrandMark from "./BrandMark.vue";
import LanguageSwitch from "./LanguageSwitch.vue";
import MadeWith from "./MadeWith.vue";

defineProps<{ heading?: boolean }>();
const wide = ref(false);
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
      <slot />
    </main>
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
</style>
