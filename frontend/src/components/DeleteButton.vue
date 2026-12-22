<script setup lang="ts">
// A button that asks first (ConfirmBox takes its place): a red one to delete, with `tone` also another step that
// cannot be taken back ("" plain, "primary", or "link": a red step that looks like a link). `yes` names the step in
// the question when the button's own label does not fit there, `no` the way back when "Cancel" could mean the step. Where the item can change under it, give it a :key.
// `spoken` is the button's name for screen readers where rows carry the same label.
import { ref } from "vue";

import ConfirmBox from "./ConfirmBox.vue";

withDefaults(defineProps<{ label: string; question: string; yes?: string; no?: string; tone?: "danger" | "primary" | "link" | ""; busy?: boolean; spoken?: string }>(), {
  tone: "danger",
  spoken: undefined,
  yes: undefined,
  no: undefined,
});
const emit = defineEmits<{ confirm: [] }>();
const asking = ref(false);
function sure(): void {
  asking.value = false;
  emit("confirm");
}
</script>

<template>
  <button v-if="!asking" type="button" :class="tone" :disabled="busy" :aria-label="spoken" @click="asking = true">{{ label }}</button>
  <ConfirmBox v-else :text="question" :yes="yes ?? label" :no="no" :danger="tone === 'danger' || tone === 'link'" :busy="busy" @yes="sure" @no="asking = false" />
</template>
