<script setup lang="ts">
// A traffic light with its text: green valid, amber due, red expired or missing, grey otherwise.
import { computed } from "vue";

import { light } from "./types";

const props = defineProps<{ state: string; label: string }>();
const CLASSES = { green: "ok", amber: "warn", red: "bad", grey: "" } as const;
const colour = computed(() => light(props.state));
</script>

<template>
  <span class="state light" :class="CLASSES[colour]"><span class="dot" aria-hidden="true" />{{ label }}</span>
</template>

<style scoped>
.light {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  white-space: normal;
  overflow-wrap: anywhere;
}
.dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--muted);
}
.ok .dot {
  background: var(--ok);
}
.warn .dot {
  background: var(--warn);
}
.bad .dot {
  background: var(--danger);
}
</style>
