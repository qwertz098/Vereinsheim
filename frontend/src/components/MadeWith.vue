<script setup lang="ts">
// The "Made with Vereinsheim" line at the foot of administration and public pages, linking to the source code
// (AGPL-3.0). Left out while the club still shows Vereinsheim's own name and mark.
import { useI18n } from "vue-i18n";

import { isVereinsheim } from "../theme";

const SOURCE = "https://github.com/qwertz098/Vereinsheim";
const { t } = useI18n();
</script>

<template>
  <footer v-if="!isVereinsheim()" class="made-with muted">
    <a :href="SOURCE" rel="noopener" target="_blank">{{ t("brand.madeWith") }}</a>
  </footer>
</template>

<style scoped>
.made-with {
  text-align: center;
  font-size: 0.8rem;
  padding: 24px 16px 16px;
}
.made-with a {
  color: inherit;
}
</style>
