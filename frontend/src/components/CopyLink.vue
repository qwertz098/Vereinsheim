<script setup lang="ts">
// A link shown once (sign-up or cancellation link) with a button that copies it.
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

const props = defineProps<{ link: string; intro: string }>();
const { t } = useI18n();
const copied = ref(false);
watch(() => props.link, () => (copied.value = false));

async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(props.link);
    copied.value = true;
  } catch {
    copied.value = false; // no clipboard (insecure context): the link can still be selected by hand
  }
}
</script>

<template>
  <div class="note ok">
    <p>{{ intro }}</p>
    <code class="link">{{ link }}</code>
    <div class="actions"><button type="button" @click="copy">{{ copied ? t("portal.copied") : t("portal.copy") }}</button></div>
  </div>
</template>

<style scoped>
code.link {
  display: block;
  word-break: break-all;
  user-select: all;
}
</style>
