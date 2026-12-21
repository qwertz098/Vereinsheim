<script setup lang="ts">
// The fields of a date in the calendar, for editors and coaches alike. The parent saves.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import type { EventDraft } from "../../site/drafts";
import type { Editing } from "../../site/editing";
import { readDataUrl } from "../../site/resize";
import MemberPicker from "../MemberPicker.vue";
import SearchSelect, { type Choice } from "../SearchSelect.vue";
import MarkdownEditor from "./MarkdownEditor.vue";

const draft = defineModel<EventDraft>({ required: true });
defineProps<{ editing: Editing; departments: Choice[]; noDepartment?: boolean; membersOnly?: boolean }>();
const { t } = useI18n();
const MAX = 5 * 1024 * 1024;
const tooLarge = ref(false);

async function attach(files: FileList | null): Promise<void> {
  const file = files?.[0];
  tooLarge.value = false;
  if (!file) return;
  if (file.size > MAX) {
    tooLarge.value = true; // never sent: the server would refuse it anyway
    return;
  }
  draft.value.attachment = await readDataUrl(file);
  draft.value.attachment_name = file.name;
}

</script>

<template>
  <div class="stack">
    <label class="field"><span>{{ t("homepage.events.title") }}</span><input v-model="draft.title" required maxlength="200" /></label>
    <div class="fields">
      <label class="field"><span>{{ t("homepage.events.start") }}</span><input v-model="draft.start_date" type="date" required /></label>
      <label class="field"><span>{{ t("homepage.events.startTime") }}</span><input v-model="draft.start_time" type="time" /></label>
      <label class="field"><span>{{ t("homepage.events.end") }}</span><input v-model="draft.end_date" type="date" :min="draft.start_date" /></label>
      <label class="field"><span>{{ t("homepage.events.endTime") }}</span><input v-model="draft.end_time" type="time" :disabled="!draft.start_time" /></label>
    </div>
    <p class="muted hint">{{ t("homepage.events.timesHint") }}</p>
    <div class="fields">
      <label class="field"><span>{{ t("homepage.events.place") }}</span><input v-model="draft.place" maxlength="200" :placeholder="t('homepage.events.placeHint')" /></label>
      <div class="field">
        <span class="label">{{ t("homepage.department") }}</span>
        <SearchSelect v-model="draft.department_id" :options="departments" :label="t('homepage.department')" :clear-text="noDepartment ? t('homepage.noDepartment') : undefined" />
      </div>
    </div>
    <MarkdownEditor v-model="draft.body" :label="t('homepage.events.description')" :preview="editing.preview" :photo-src="editing.photoSrc" :rows="5" />
    <fieldset class="stack">
      <legend>{{ t("homepage.events.contact") }}</legend>
      <p v-if="draft.contact_member_id" class="contact">
        <strong>{{ draft.contact_name }}</strong>
        <span :class="draft.contact_public ? 'ok' : 'warn'">{{ draft.contact_public ? t("homepage.events.contactShown") : t("homepage.events.contactHidden") }}</span>
        <button type="button" @click="draft.contact_member_id = null; draft.contact_name = ''">{{ t("common.remove") }}</button>
      </p>
      <MemberPicker
        v-else
        :search="editing.people"
        :placeholder="t('homepage.people.placeholder')"
        :detail="(m) => ('groups' in m ? String(m.groups) : '')"
        :label="t('homepage.events.contactPerson')"
        @pick="draft.contact_member_id = $event.id; draft.contact_name = `${$event.first_name} ${$event.last_name}`; draft.contact_public = false"
      />
      <label class="field"><span>{{ t("homepage.events.contactText") }}</span><input v-model="draft.contact_text" maxlength="300" :placeholder="t('homepage.events.contactTextHint')" /></label>
    </fieldset>
    <div class="attachment">
      <span v-if="draft.attachment_name && draft.attachment !== ''">{{ t("homepage.events.attachment") }}: {{ draft.attachment_name }}</span>
      <label class="button">
        <input type="file" accept="application/pdf,image/jpeg,image/png,image/webp" class="sr-only" @change="attach(($event.target as HTMLInputElement).files)" />
        {{ draft.attachment_name && draft.attachment !== '' ? t("homepage.events.replaceAttachment") : t("homepage.events.addAttachment") }}
      </label>
      <button v-if="draft.attachment_name && draft.attachment !== ''" type="button" class="danger" @click="draft.attachment = ''">{{ t("common.remove") }}</button>
    </div>
    <p v-if="tooLarge" class="note error">{{ t("homepage.events.attachmentTooLarge") }}</p>
    <label v-if="membersOnly" class="check"><input v-model="draft.members_only" type="checkbox" /> {{ t("homepage.events.membersOnly") }}</label>
    <p v-if="membersOnly && draft.members_only" class="muted hint">{{ t("homepage.events.membersOnlyHint") }}</p>
  </div>
</template>

<style scoped>
.hint {
  font-size: 0.8rem;
  margin: 0;
}
.label {
  font-size: 0.85rem;
  color: var(--muted);
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
fieldset {
  min-width: 0; /* a fieldset is as wide as its content otherwise (phones) */
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px 12px;
}
legend {
  font-size: 0.85rem;
  color: var(--muted);
}
.contact {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin: 0;
}
.ok {
  color: var(--ok);
}
.warn {
  color: var(--warn);
}
.attachment {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
</style>
