<script setup lang="ts">
// One icon of the suite's set (Konventionen bausteine/wb-icons), drawn 1:1 on its 24 px grid and kept on whole pixels (snap.ts).
import { computed, onBeforeUnmount, onMounted, useTemplateRef } from "vue";

import { keepSharp } from "../snap";

const props = defineProps<{ name: string; big?: boolean }>();
const svg = computed(() => window.wbIcon(props.name, props.big ? "wb-big" : undefined));
const box = useTemplateRef<HTMLElement>("box");
let release: (() => void) | undefined;
onMounted(() => {
  if (box.value) release = keepSharp(box.value);
});
onBeforeUnmount(() => release?.());
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html: the markup comes from the bundled icon set, never from data -->
  <span ref="box" class="icon" v-html="svg" />
</template>

<style scoped>
.icon {
  display: inline-flex;
}
</style>
