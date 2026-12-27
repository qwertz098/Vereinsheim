<script setup lang="ts">
// A text of a meeting with formatting (note, agenda item, motion, minutes): the editor and below it the pictures it
// can show. A picture is an attachment of the meeting (picture:<its id>); the board also adds one from here.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import { useAction } from "../../composables";
import { messagePreview, pictureMarkdown } from "../../markdown";
import { can } from "../../session";
import type { Meeting } from "./types";
import { attachmentsOf, attachmentUrl, readFile } from "./types";

const text = defineModel<string>({ required: true });
const props = withDefaults(defineProps<{ label: string; meeting?: Meeting; itemId?: number | null; rows?: number; max?: number; hint?: string }>(), { rows: 3, max: 20000 });
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t } = useI18n();
const { error, busy, run } = useAction();
const editor = ref<InstanceType<typeof MarkdownEditor> | null>(null);

const pictures = computed(() => (props.meeting ? attachmentsOf(props.meeting) : []).filter((a) => a.media_type.startsWith("image/")));
const source = (n: number) => (pictures.value.some((a) => a.id === n) ? attachmentUrl(n) : null);
const preview = (markdown: string) => messagePreview(markdown, source);
const show = (a: { id: number; name: string }) => editor.value?.insert(pictureMarkdown(a.name.replace(/\.[^.]+$/, ""), a.id));

async function add(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  const before = new Set(pictures.value.map((a) => a.id));
  if (!file || !props.meeting) return;
  const got = await run(async () =>
    api.post<Meeting>("/assembly/attachments", { meeting_id: props.meeting!.id, item_id: props.itemId ?? null, file: await readFile(file), name: file.name }),
  );
  input.value = "";
  if (!got) return;
  emit("update", got);
  const added = attachmentsOf(got).find((a) => a.media_type.startsWith("image/") && !before.has(a.id));
  if (added) show(added);
}
</script>

<template>
  <div class="stack text">
    <MarkdownEditor ref="editor" v-model="text" :label="label" :preview="preview" :picture-src="source" :rows="rows" :max="max" :hint="hint" />
    <ErrorNote :error="error" />
    <div v-if="meeting && (pictures.length || can('assembly'))" class="pictures">
      <span v-if="pictures.length" class="muted small">{{ t("assembly.insertPicture") }}</span>
      <button v-for="a in pictures" :key="a.id" type="button" class="link" @click="show(a)">{{ a.name }}</button>
      <label v-if="can('assembly')" class="button file">{{ t("assembly.addPicture") }}<input type="file" class="sr-only" accept="image/*" :disabled="busy" @change="add" /></label>
    </div>
  </div>
</template>

<style scoped>
.text {
  gap: 6px;
}
.pictures {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
}
.pictures .link {
  overflow-wrap: anywhere;
}
</style>
