<script setup lang="ts">
// Consent texts somebody on the coach's list has not answered: the coach tells them about each and enters what they
// say (backend/app/attendance/consent.py). Needs the network: an answer is not kept on the phone.
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ConsentTexts, { type PublicText } from "../../components/ConsentTexts.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { CoachAuth } from "./types";

interface OpenConsents {
  name: string;
  minor: boolean;
  texts: PublicText[];
}

const props = defineProps<{ auth: CoachAuth; groupId: number; memberId: number }>();
const emit = defineEmits<{ done: []; close: [] }>();
const { t } = useI18n();
const found = ref<OpenConsents | null>(null);
const answers = reactive<Record<number, boolean | null>>({});
const answeredBy = ref("");
const { error, busy, run } = useAction();
const who = () => ({ ...props.auth, group_id: props.groupId, member_id: props.memberId });
const given = computed(() => Object.fromEntries(Object.entries(answers).filter(([, v]) => v !== null)));

/** What is still open; nothing: the list's mark goes. */
function show(open: OpenConsents): void {
  found.value = open;
  for (const key of Object.keys(answers)) delete answers[Number(key)];
  if (!open.texts.length) emit("done");
}

const load = () =>
  run(async () => {
    show(await api.post<OpenConsents>("/public/coach/consents", who()));
  });

async function save(): Promise<void> {
  await run(async () => {
    show(await api.post<OpenConsents>("/public/coach/consents/record", { ...who(), answers: given.value, answered_by: answeredBy.value }));
  });
  const refused = error.value;
  if (refused instanceof ApiError && refused.code === "att_consent_changed") {
    await load();
    error.value ??= refused; // say why the texts changed
  }
}

onMounted(load);
</script>

<template>
  <form class="stack" @submit.prevent="save">
    <ErrorNote :error="error" />
    <template v-if="found">
      <p class="muted">{{ t("coachApp.consent.intro", [found.name]) }}</p>
      <ConsentTexts :texts="found.texts" :answers="answers" spoken />
      <label class="field">
        <span>{{ t(found.minor ? "coachApp.consent.guardian" : "coachApp.consent.other") }}</span>
        <input v-model="answeredBy" maxlength="200" autocomplete="off" :required="found.minor" />
      </label>
    </template>
    <div class="actions">
      <button v-if="found" class="primary" type="submit" :disabled="busy || !Object.keys(given).length">{{ t("coachApp.consent.save") }}</button>
      <button type="button" @click="emit('close')">{{ t("common.close") }}</button>
    </div>
  </form>
</template>
