<script setup lang="ts">
// The fields of a date in the calendar, for editors and coaches alike. The parent saves.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import type { EventDraft, NewFile } from "../../site/drafts";
import type { Editing } from "../../site/editing";
import { readDataUrl } from "../../site/resize";
import type { EventAttachment } from "../../site/types";
import DeleteButton from "../DeleteButton.vue";
import MemberPicker from "../MemberPicker.vue";
import SearchSelect, { type Choice } from "../SearchSelect.vue";
import MarkdownEditor from "../MarkdownEditor.vue";

const draft = defineModel<EventDraft>({ required: true });
const props = defineProps<{
  editing: Editing;
  departments: Choice[];
  attachments: EventAttachment[]; // those already saved
  fileUrl?: (a: EventAttachment) => string;
  busy?: boolean;
  noDepartment?: boolean;
  membersOnly?: boolean;
}>();
const emit = defineEmits<{ attach: [files: NewFile[]]; detach: [id: number] }>();
const { t } = useI18n();
const MAX = 5 * 1024 * 1024;
const MAX_FILES = 10;
const refused = ref("");
const editor = ref<InstanceType<typeof MarkdownEditor> | null>(null);
defineExpose({ insert: (text: string) => editor.value?.insert(text) });

async function attach(input: HTMLInputElement): Promise<void> {
  const files = [...(input.files ?? [])];
  input.value = "";
  refused.value = "";
  // never sent: the server would refuse them anyway
  if (files.some((f) => f.size > MAX)) refused.value = t("homepage.events.attachmentTooLarge");
  const free = MAX_FILES - props.attachments.length - draft.value.files.length;
  const fitting = files.filter((f) => f.size <= MAX);
  if (fitting.length > free) refused.value = t("homepage.events.attachmentsMany", [MAX_FILES]);
  const taken = await Promise.all(fitting.slice(0, free).map(async (f) => ({ name: f.name, file: await readDataUrl(f) })));
  if (taken.length) emit("attach", taken);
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
    <MarkdownEditor ref="editor" v-model="draft.body" :label="t('homepage.events.description')" :preview="editing.preview" :photo-src="editing.photoSrc" :rows="5" />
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
    <fieldset class="stack">
      <legend>{{ t("homepage.events.attachments") }}</legend>
      <div v-for="a in attachments" :key="a.id" class="row">
        <a v-if="fileUrl" class="grow" :href="fileUrl(a)">{{ a.name }}</a>
        <span v-else class="grow">{{ a.name }}</span>
        <DeleteButton :label="t('common.remove')" :question="t('homepage.events.confirmDetach', [a.name])" :busy="busy" @confirm="emit('detach', a.id)" />
      </div>
      <div v-for="(f, i) in draft.files" :key="`new${i}`" class="row">
        <span class="grow">{{ f.name }} <span class="muted">· {{ t("homepage.events.attachedOnSave") }}</span></span>
        <button type="button" @click="draft.files = draft.files.filter((x) => x !== f)">{{ t("common.remove") }}</button>
      </div>
      <label class="button add">
        <input type="file" accept="application/pdf,image/jpeg,image/png,image/webp" multiple class="sr-only" :disabled="busy" @change="attach($event.target as HTMLInputElement)" />
        {{ t("homepage.events.addAttachment") }}
      </label>
      <p v-if="refused" class="note error">{{ refused }}</p>
    </fieldset>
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
.contact {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin: 0;
}
.add {
  width: fit-content;
}
.row .grow {
  min-width: 0;
  overflow-wrap: anywhere;
}
</style>
