<script setup lang="ts">
// Settings of honours: which anniversaries and birthdays are listed, the consent topic for congratulations in public,
// and the certificate (title, text with placeholders, signature lines, place).
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import { numbers, type HonourSettings } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const saved = ref(false);
const current = ref<HonourSettings | null>(null);
const form = ref({ milestones: "", birthdays: "", yearly_from: "" as number | "", count_paused: true, certificate_title: "", certificate_text: "", certificate_text_birthday: "", certificate_text_other: "", signers: "", place: "" });
const placeholders = computed(() => (current.value?.placeholders ?? []).map((p) => `{${p}}`).join(", "));

function take(s: HonourSettings): void {
  current.value = s;
  form.value = {
    milestones: s.milestones.join(", "), birthdays: s.birthdays.join(", "), yearly_from: s.yearly_from ?? "",
    count_paused: s.count_paused,
    certificate_title: s.certificate_title, certificate_text: s.certificate_text,
    certificate_text_birthday: s.certificate_text_birthday, certificate_text_other: s.certificate_text_other, signers: s.signers.join("\n"), place: s.place,
  };
}
onMounted(() => run(async () => take(await api.get<HonourSettings>("/honours/settings"))));
const save = () =>
  run(async () => {
    const f = form.value;
    take(await api.patch<HonourSettings>("/honours/settings", {
      milestones: numbers(f.milestones), birthdays: numbers(f.birthdays), yearly_from: f.yearly_from === "" ? null : f.yearly_from,
      count_paused: f.count_paused,
      certificate_title: f.certificate_title, certificate_text: f.certificate_text,
      certificate_text_birthday: f.certificate_text_birthday, certificate_text_other: f.certificate_text_other,
      signers: f.signers.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 4), place: f.place,
    }));
    saved.value = true;
  });
const setTopic = (topic: string) => run(async () => take(await api.patch<HonourSettings>("/honours/settings/topic", { topic: topic || null })));
const fromTemplate = () => run(async () => take(await api.post<HonourSettings>("/honours/settings/topic/from-template")));
</script>

<template>
  <div v-if="current" class="stack">
    <form class="card stack" @submit.prevent="save" @input="saved = false">
      <ErrorNote :error="error" />
      <h2>{{ t("honours.settings.lists") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("honours.settings.milestones") }}</span><input v-model="form.milestones" /></label>
        <label class="field wide"><span>{{ t("honours.settings.birthdays") }}</span><input v-model="form.birthdays" /></label>
        <label class="field"><span>{{ t("honours.settings.yearlyFrom") }}</span><input v-model.number="form.yearly_from" type="number" min="1" max="120" /></label>
      </div>
      <p class="muted small">{{ t("honours.settings.listsHint") }}</p>
      <label class="check"><input v-model="form.count_paused" type="checkbox" /> {{ t("honours.settings.countPaused") }}</label>
      <h2>{{ t("honours.settings.certificate") }}</h2>
      <label class="field"><span>{{ t("honours.settings.title") }}</span><input v-model="form.certificate_title" maxlength="200" :placeholder="current.default_title" /></label>
      <label class="field">
        <span>{{ t("honours.settings.text") }}</span>
        <textarea v-model="form.certificate_text" rows="7" maxlength="2000" :placeholder="current.default_text" />
      </label>
      <label class="field">
        <span>{{ t("honours.settings.textBirthday") }}</span>
        <textarea v-model="form.certificate_text_birthday" rows="7" maxlength="2000" :placeholder="current.default_text_birthday" />
      </label>
      <label class="field">
        <span>{{ t("honours.settings.textOther") }}</span>
        <textarea v-model="form.certificate_text_other" rows="7" maxlength="2000" :placeholder="current.default_text_other" />
      </label>
      <p class="muted small">{{ t("honours.settings.placeholders", [placeholders]) }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("honours.settings.signers") }}</span><textarea v-model="form.signers" rows="3" /></label>
        <label class="field"><span>{{ t("honours.settings.place") }}</span><input v-model="form.place" maxlength="200" /></label>
      </div>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
      </div>
    </form>
    <section class="card stack">
      <h2>{{ t("honours.settings.topic") }}</h2>
      <p class="muted small">{{ t("honours.settings.topicIntro") }}</p>
      <p v-if="current.topic && !current.topic_ok" class="note warn">{{ t("honours.settings.topicRetired") }}</p>
      <template v-if="can('members')">
        <label class="field">
          <span>{{ t("honours.settings.topicChoice") }}</span>
          <select :value="current.topic ?? ''" @change="setTopic(($event.target as HTMLSelectElement).value)">
            <option value="">{{ t("honours.settings.noTopic") }}</option>
            <option v-for="c in current.choices" :key="c.topic" :value="c.topic">{{ c.title }}</option>
          </select>
        </label>
        <div class="actions"><button type="button" :disabled="busy" @click="fromTemplate">{{ t("honours.settings.fromTemplate") }}</button></div>
      </template>
    </section>
  </div>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.small {
  font-size: 0.88rem;
}
</style>
