<script setup lang="ts">
// The frame of every public page: club logo and name, language switch, the club's colour.
import { look } from "../theme";
import LanguageSwitch from "./LanguageSwitch.vue";
</script>

<template>
  <main class="public">
    <header>
      <img v-if="look.logo_url" :src="look.logo_url" alt="" class="logo" />
      <strong class="name">{{ look.name || "Vereinsheim" }}</strong>
      <LanguageSwitch />
    </header>
    <slot />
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
.logo {
  height: 44px;
  width: auto;
}
</style>
