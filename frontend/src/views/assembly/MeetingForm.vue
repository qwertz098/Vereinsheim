<script setup lang="ts">
// The fields of a meeting: body, title, kind, day, times, place and/or online link, a note for the invitation.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { todayIso } from "../../dates";
import MeetingText from "./MeetingText.vue";
import type { Body, Meeting } from "./types";

export interface MeetingInput {
  id?: number;
  body_id: number;
  title: string;
  kind: "ordinary" | "extraordinary";
  day: string;
  start_time: string | null;
  end_time: string | null;
  place: string;
  online_url: string;
  invite_note: string;
  reinvite?: boolean;
}

const props = defineProps<{ bodies: Body[]; value?: MeetingInput; invited?: boolean; meeting?: Meeting }>();
const emit = defineEmits<{ save: [input: MeetingInput]; cancel: []; update: [m: Meeting] }>();
const { t } = useI18n();
// a body no longer in use takes no new meeting; one that is there keeps its body
const choices = computed(() => props.bodies.filter((b) => b.active || b.id === props.value?.body_id));
const first = choices.value[0];
const form = ref<MeetingInput>(
  props.value
    ? { ...props.value }
    : { body_id: first?.id ?? 0, title: first?.name ?? "", kind: "ordinary", day: todayIso(), start_time: "19:00", end_time: null, place: "", online_url: "", invite_note: "" },
);
const reinvite = ref(false);
const save = () => emit("save", { ...form.value, start_time: form.value.start_time || null, end_time: form.value.end_time || null, ...(props.invited ? { reinvite: reinvite.value } : {}) });
</script>

<template>
  <form class="card stack" @submit.prevent="save">
    <div class="fields">
      <label class="field">
        <span>{{ t("assembly.body") }}</span>
        <select v-model.number="form.body_id" required>
          <option v-for="b in choices" :key="b.id" :value="b.id">{{ b.name }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t("assembly.title") }}</span><input v-model="form.title" required maxlength="200" /></label>
      <label class="field">
        <span>{{ t("assembly.kind") }}</span>
        <select v-model="form.kind">
          <option value="ordinary">{{ t("assembly.kinds.ordinary") }}</option>
          <option value="extraordinary">{{ t("assembly.kinds.extraordinary") }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t("assembly.day") }}</span><input v-model="form.day" type="date" required /></label>
      <label class="field"><span>{{ t("assembly.from") }}</span><input v-model="form.start_time" type="time" /></label>
      <label class="field"><span>{{ t("assembly.to") }}</span><input v-model="form.end_time" type="time" :disabled="!form.start_time" /></label>
      <label class="field"><span>{{ t("assembly.place") }}</span><input v-model="form.place" maxlength="200" /></label>
      <label class="field"><span>{{ t("assembly.online") }}</span><input v-model="form.online_url" type="url" maxlength="500" placeholder="https://" /></label>
    </div>
    <MeetingText v-model="form.invite_note" :label="t('assembly.inviteNote')" :meeting="meeting" :max="5000" @update="emit('update', $event)" />
    <label v-if="invited" class="check"><input v-model="reinvite" type="checkbox" /> {{ t("assembly.reinvite") }}</label>
    <div class="actions">
      <button class="primary" type="submit">{{ t("common.save") }}</button>
      <button type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </form>
</template>
