<script setup lang="ts">
// A text with formatting (page, date, post, message, terms …): written as Markdown, or in the visual editor (Tiptap,
// loaded only when chosen), which keeps Markdown underneath. "Preview" shows what the server makes of it.
import type { Editor } from "@tiptap/core";
import { nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";

import ErrorNote from "./ErrorNote.vue";

const props = defineProps<{
  modelValue: string;
  label: string;
  preview: (text: string) => Promise<string>;
  photoSrc?: (id: number) => string | null; // the club's photos, photo:<id> in the text
  pictureSrc?: (n: number) => string | null; // pictures that belong to this text, picture:<number>
  rows?: number;
  max?: number;
  hint?: string; // "": none (another editor of the page has it)
}>();
const emit = defineEmits<{ "update:modelValue": [value: string] }>();
const { t } = useI18n();
const MODE_KEY = "vh-editor-mode";
const mode = ref<"markdown" | "visual" | "preview">(readMode());
const html = ref("");
const error = ref<unknown>(null);
const host = ref<HTMLElement | null>(null);
const editor = shallowRef<Editor | null>(null);
const tick = ref(0); // re-draws the toolbar state

function readMode(): "markdown" | "visual" {
  try {
    return localStorage.getItem(MODE_KEY) === "visual" ? "visual" : "markdown";
  } catch {
    return "markdown";
  }
}

let making: Promise<void> | null = null;

function makeEditor(): Promise<void> {
  // one editor per host, even when the mode switch and the host's appearance both ask for it
  making ??= createEditor().finally(() => (making = null));
  return making;
}

async function createEditor(): Promise<void> {
  if (editor.value || !host.value) return;
  const [{ Editor: TiptapEditor }, { default: StarterKit }, { Markdown }, { default: Image }, { TableKit }] = await Promise.all([
    import("@tiptap/core"),
    import("@tiptap/starter-kit"),
    import("@tiptap/markdown"),
    import("@tiptap/extension-image"),
    import("@tiptap/extension-table"),
  ]);
  // Pictures are written photo:<id> or picture:<number> in the text; the editor shows them from where they are.
  const ClubImage = Image.extend({
    renderHTML({ HTMLAttributes }) {
      const match = /^(photo|picture):(\d+)$/.exec(String(HTMLAttributes.src ?? ""));
      const find = match?.[1] === "photo" ? props.photoSrc : props.pictureSrc;
      const src = match && find ? find(Number(match[2])) : null;
      return ["img", { ...HTMLAttributes, src: src ?? "", "data-photo": match?.[2] ?? "" }];
    },
  });
  if (editor.value || !host.value || mode.value !== "visual") return;
  editor.value = new TiptapEditor({
    element: host.value,
    extensions: [
      StarterKit.configure({ underline: false, link: { openOnClick: false, autolink: false } }),
      ClubImage,
      TableKit.configure({ table: { resizable: false } }),
      Markdown,
    ],
    content: props.modelValue,
    contentType: "markdown",
    editorProps: { attributes: { "aria-label": props.label, class: "prose visual" } },
    onUpdate: ({ editor: e }) => emit("update:modelValue", written(e)),
    onTransaction: () => tick.value++,
  });
}

/** What the visual editor wrote; it escapes the _ of a placeholder like {first_name}, which would then be none. */
function written(e: Editor): string {
  return e.getMarkdown().replace(/\{[a-z\d_\\]+\}/g, (name) => name.replaceAll("\\", ""));
}

function dropEditor(): void {
  editor.value?.destroy();
  editor.value = null;
}

async function choose(next: "markdown" | "visual" | "preview"): Promise<void> {
  error.value = null;
  if (next === "preview") {
    try {
      html.value = await props.preview(props.modelValue);
    } catch (err) {
      error.value = err;
      return;
    }
  } else {
    try {
      localStorage.setItem(MODE_KEY, next);
    } catch {
      // the choice lasts for this page only
    }
  }
  if (mode.value === "visual") dropEditor();
  mode.value = next;
  if (next === "visual") {
    await nextTick();
    await makeEditor();
  }
}

watch(
  () => props.modelValue,
  (value) => {
    const e = editor.value;
    if (e && written(e) !== value) e.commands.setContent(value, { contentType: "markdown", emitUpdate: false });
  },
);
/** Put a piece of Markdown (a picture) where the cursor is, as a paragraph of its own. */
const area = ref<HTMLTextAreaElement | null>(null);
function insert(text: string): void {
  if (editor.value) {
    editor.value.chain().insertContent(text, { contentType: "markdown" }).run();
    return;
  }
  const at = area.value && area.value.selectionEnd > 0 ? area.value.selectionEnd : props.modelValue.length;
  const before = props.modelValue.slice(0, at).trimEnd();
  const after = props.modelValue.slice(at).trimStart();
  const start = before ? `${before}\n\n${text}` : text;
  emit("update:modelValue", `${start}\n\n${after}`);
  void nextTick(() => area.value?.setSelectionRange(start.length + 2, start.length + 2));
}
/** Put text where the cursor is, in the line that is written. */
function type(text: string): void {
  if (editor.value) {
    editor.value.chain().focus().insertContent({ type: "text", text }).run();
    return;
  }
  const { selectionStart, selectionEnd } = area.value ?? { selectionStart: 0, selectionEnd: 0 };
  const at = selectionEnd > 0 ? selectionEnd : props.modelValue.length;
  const from = selectionEnd > 0 ? selectionStart : at;
  emit("update:modelValue", props.modelValue.slice(0, from) + text + props.modelValue.slice(at));
  void nextTick(() => area.value?.setSelectionRange(from + text.length, from + text.length));
}
defineExpose({ insert, type });

watch(host, (el) => {
  if (el && mode.value === "visual") void makeEditor();
});
onBeforeUnmount(dropEditor);

// The address of a link is asked in a field below the toolbar (no browser dialog).
const linkHref = ref<string | null>(null);

function link(e: Editor): void {
  linkHref.value = (e.getAttributes("link").href as string | undefined) ?? "https://";
}

function applyLink(): void {
  const e = editor.value;
  const href = (linkHref.value ?? "").trim();
  linkHref.value = null;
  if (!e) return;
  if (!href || href === "https://") e.chain().focus().extendMarkRange("link").unsetLink().run();
  else e.chain().focus().extendMarkRange("link").setLink({ href }).run();
}

type Action = { key: string; label: string; run: (e: Editor) => void; active?: (e: Editor) => boolean };
const actions: Action[] = [
  { key: "bold", label: "B", run: (e) => e.chain().focus().toggleBold().run(), active: (e) => e.isActive("bold") },
  { key: "italic", label: "I", run: (e) => e.chain().focus().toggleItalic().run(), active: (e) => e.isActive("italic") },
  { key: "h2", label: "H2", run: (e) => e.chain().focus().toggleHeading({ level: 2 }).run(), active: (e) => e.isActive("heading", { level: 2 }) },
  { key: "h3", label: "H3", run: (e) => e.chain().focus().toggleHeading({ level: 3 }).run(), active: (e) => e.isActive("heading", { level: 3 }) },
  { key: "bullets", label: "•", run: (e) => e.chain().focus().toggleBulletList().run(), active: (e) => e.isActive("bulletList") },
  { key: "numbers", label: "1.", run: (e) => e.chain().focus().toggleOrderedList().run(), active: (e) => e.isActive("orderedList") },
  { key: "quote", label: "❝", run: (e) => e.chain().focus().toggleBlockquote().run(), active: (e) => e.isActive("blockquote") },
  { key: "link", label: "🔗", run: link, active: (e) => e.isActive("link") },
  { key: "table", label: "▦", run: (e) => e.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run() },
  { key: "undo", label: "↶", run: (e) => e.chain().focus().undo().run() },
];
const isActive = (a: Action) => {
  void tick.value;
  return !!(editor.value && a.active?.(editor.value));
};
</script>

<template>
  <div class="md-editor">
    <div class="md-head">
      <span class="md-label">{{ label }}</span>
      <div class="segment slim" role="group" :aria-label="t('homepage.editor.mode')">
        <button v-for="m in ['markdown', 'visual', 'preview'] as const" :key="m" type="button" :class="{ on: mode === m }" :aria-pressed="mode === m" @click="choose(m)">
          {{ t(`homepage.editor.${m}`) }}
        </button>
      </div>
    </div>
    <textarea
      v-if="mode === 'markdown'"
      ref="area"
      :value="modelValue"
      :rows="rows ?? 10"
      :aria-label="label"
      :maxlength="max ?? 100000"
      @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
    />
    <template v-else-if="mode === 'visual'">
      <div class="md-toolbar" role="toolbar" :aria-label="t('homepage.editor.toolbar')">
        <button v-for="a in actions" :key="a.key" type="button" :title="t(`homepage.editor.actions.${a.key}`)" :aria-label="t(`homepage.editor.actions.${a.key}`)" :class="{ on: isActive(a) }" @click="editor && a.run(editor)">
          {{ a.label }}
        </button>
      </div>
      <form v-if="linkHref !== null" class="md-link" @submit.prevent.stop="applyLink">
        <label class="field"><span>{{ t("homepage.editor.linkPrompt") }}</span><input v-model="linkHref" type="url" inputmode="url" /></label>
        <button class="primary" type="submit">{{ t("common.save") }}</button>
        <button type="button" @click="linkHref = null">{{ t("common.cancel") }}</button>
      </form>
      <div ref="host" class="md-visual" />
    </template>
    <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
    <div v-else class="prose md-preview" v-html="html" />
    <ErrorNote :error="error" />
    <p v-if="mode === 'markdown' && hint !== ''" class="muted md-hint">{{ hint ?? t(photoSrc ? "homepage.editor.hint" : "common.markdownHint") }}</p>
  </div>
</template>

<style scoped>
.md-editor {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.md-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.md-label {
  flex: 1;
  font-size: 0.85rem;
  color: var(--muted);
}
textarea {
  font-family: ui-monospace, "JetBrains Mono", monospace;
  font-size: 0.9rem;
}
.md-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.md-toolbar button {
  min-height: 32px;
  min-width: 36px;
  padding: 0 8px;
}
.md-toolbar button.on {
  background: var(--accent-soft);
  border-color: var(--accent-text);
}
.md-link {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: flex-end;
}
.md-link .field {
  flex: 1;
  min-width: 200px;
}
.md-visual,
.md-preview {
  overflow-x: auto;
  min-height: 160px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel);
  padding: 8px 12px;
}
.md-visual :deep(.visual) {
  outline: none;
  min-height: 140px;
}
.md-hint {
  font-size: 0.8rem;
  margin: 0;
}
</style>
