<script setup lang="ts">
// The frame of every public page: club mark (its logo or the Vereinsheim mark in its colours) and name, language switch, the club's colour.
import { look } from "../theme";
import BrandMark from "./BrandMark.vue";
import LanguageSwitch from "./LanguageSwitch.vue";
import MadeWith from "./MadeWith.vue";
</script>

<template>
  <main class="public">
    <header>
      <BrandMark :size="44" />
      <strong class="name">{{ look.name || "Vereinsheim" }}</strong>
      <LanguageSwitch />
    </header>
    <slot />
    <MadeWith />
  </main>
</template>

<style scoped>
.public {
  max-width: 720px;
  margin: 0 auto;
  padding: 16px 16px 48px;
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
  font-size: 1.2rem;
}
</style>
