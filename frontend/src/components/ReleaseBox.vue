<script setup lang="ts">
// A fee run or a message that waits before it goes out (releases.ts): who asked, until when, and the buttons to
// release it or take it back. The page asks the server and hands in what came back; "refresh" when the grace period is over.
import { onBeforeUnmount, watch } from "vue";
import { useI18n } from "vue-i18n";

import { duration, type Release } from "../releases";
import { look } from "../theme";
import DeleteButton from "./DeleteButton.vue";

const props = defineProps<{ release: Release; what: "run" | "message"; may: boolean; question: string; busy?: boolean }>();
const emit = defineEmits<{ approve: []; withdraw: []; refresh: [] }>();
const { t, d } = useI18n();

const when = (iso: string | null) => (iso ? d(new Date(iso), "datetime") : "");
function name(actor: string): string {
  if (actor.startsWith("token:")) return t("releases.token", [actor.slice(6)]);
  return actor.replace(/^admin:/, "");
}

// the server looks every half minute: ask again shortly after the end, then now and then
let timer: ReturnType<typeof setTimeout> | undefined;
watch(
  () => props.release,
  (r) => {
    clearTimeout(timer);
    if (r.state !== "counting" || !r.due_at) return;
    const left = new Date(r.due_at).getTime() - Date.now();
    timer = setTimeout(() => emit("refresh"), Math.max(left, 0) + 10_000);
  },
  { immediate: true },
);
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <section class="note warn stack" data-test="release">
    <div class="head">
      <strong>{{ release.state === "counting" ? t(`releases.${what}.counting`, [when(release.due_at)]) : t(`releases.${what}.waiting`) }}</strong>
    </div>
    <p v-if="release.error">{{ release.error }}</p>
    <p>{{ t(`releases.${what}.nothingYet`) }}</p>
    <p v-if="release.state === 'waiting' && release.way === 'both'">{{ t("releases.thenDelay", [duration(release.minutes)]) }}</p>
    <p v-if="!look.local" class="small">
      {{ t("releases.askedBy", [name(release.created_by), when(release.created_at)]) }}
      <template v-if="release.approved_at">{{ t("releases.approvedBy", [name(release.approved_by), when(release.approved_at)]) }}</template>
    </p>
    <p v-if="release.other_person">{{ t("releases.otherPerson") }}</p>
    <div v-if="may" class="actions">
      <DeleteButton v-if="release.may_approve" :key="release.id" :label="t('releases.approve')" :question="question" tone="primary" :busy="busy" @confirm="emit('approve')" />
      <button type="button" :disabled="busy" @click="emit('withdraw')">{{ t("releases.withdraw") }}</button>
    </div>
  </section>
</template>

<style scoped>
p {
  margin: 0;
}
</style>
