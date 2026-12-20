<script setup lang="ts">
// One icon of the suite's set (Konventionen bausteine/wb-icons), drawn 1:1 on its 24 px grid.
import { computed } from "vue";

const props = defineProps<{ name: string; big?: boolean }>();
const svg = computed(() => window.wbIcon(props.name, props.big ? "wb-big" : undefined));
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html: the markup comes from the bundled icon set, never from data -->
  <span class="icon" v-html="svg" />
</template>

<style scoped>
.icon {
  display: inline-flex;
}
</style>
