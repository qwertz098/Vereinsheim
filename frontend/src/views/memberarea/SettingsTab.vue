<script setup lang="ts">
// Settings of the members' area: the ways in, who may ask for a link, from which age, how long links work.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { AreaSettings } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const form = ref<AreaSettings | null>(null);
const saved = ref(false);
onMounted(() => run(async () => (form.value = await api.get<AreaSettings>("/memberarea/settings"))));
const save = () =>
  run(async () => {
    if (!form.value) return;
    const { mail_ready: _, ...change } = form.value;
    form.value = await api.patch<AreaSettings>("/memberarea/settings", { ...change, contact_email: change.contact_email.trim() });
    saved.value = true;
  });
</script>

<template>
  <form v-if="form" class="card stack" @submit.prevent="save" @input="saved = false">
    <ErrorNote :error="error" />
    <h2>{{ t("memberarea.settings.ways") }}</h2>
    <label class="check"><input v-model="form.link" type="checkbox" /> {{ t("memberarea.settings.link") }}</label>
    <label class="check"><input v-model="form.login" type="checkbox" /> {{ t("memberarea.settings.login") }}</label>
    <p class="muted">{{ t("memberarea.settings.waysHint") }}</p>
    <label class="check"><input v-model="form.self_service" type="checkbox" /> {{ t("memberarea.settings.selfService") }}</label>
    <p class="muted">{{ t("memberarea.settings.selfServiceHint") }}</p>
    <div class="fields">
      <label class="field"><span>{{ t("memberarea.settings.minAge") }}</span><input v-model.number="form.min_age" type="number" min="7" max="18" required /></label>
      <label class="field"><span>{{ t("memberarea.settings.linkDays") }}</span><input v-model.number="form.link_days" type="number" min="1" max="1825" required /></label>
    </div>
    <p class="muted">{{ t("memberarea.settings.minAgeHint") }}</p>
    <label class="check"><input v-model="form.proof" type="checkbox" /> {{ t("memberarea.settings.proof") }}</label>
    <label class="field"><span>{{ t("memberarea.settings.contactEmail") }}</span><input v-model="form.contact_email" type="email" maxlength="200" /></label>
    <p class="muted">{{ t("memberarea.settings.contactHint") }}</p>
    <div class="actions">
      <button type="submit" class="primary" :disabled="busy || !(form.link || form.login)">{{ t("common.save") }}</button>
      <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>
