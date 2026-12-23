<script setup lang="ts">
// Settings › Texts: how German texts address members (Sie or Du), and the club's own texts in place of the defaults
// (e-mails it sends, the PDF footer line, the portal's intros, the texts that go with personal links), per language,
// with their placeholders checked by the server, a preview with made-up values, and "Default" to go back.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import { useAction } from "../../composables";
import { LOCALES, type AddressForm, type Locale } from "../../i18n";
import { applyLook, look } from "../../theme";

interface Item {
  code: string;
  group: "mail" | "pdf" | "portal" | "invite";
  placeholders: string[];
  required: string[];
  one_line: boolean;
  markdown: boolean; // with formatting, else plain text
  limit: number;
  defaults: Record<string, string>;
  own: Record<string, string>;
}
interface Texts {
  address: AddressForm;
  items: Item[];
}

const GROUPS = ["mail", "pdf", "portal", "invite"] as const;
const { t, locale } = useI18n();
const data = ref<Texts | null>(null);
const code = ref("pr_mail_subject");
const lang = ref<Locale>((locale.value as Locale) in LOCALES ? (locale.value as Locale) : "en");
const draft = ref("");
const preview = ref("");
const loading = useAction();
const form = useAction();
const saving = useAction();
const previewing = useAction();

const groups = computed(() => GROUPS.filter((g) => data.value?.items.some((i) => i.group === g)));
const item = computed(() => data.value?.items.find((i) => i.code === code.value) ?? null);
const own = computed(() => item.value?.own[lang.value] ?? "");
const dirty = computed(() => draft.value.trim() !== own.value);

function take(next: Texts): void {
  data.value = next;
  draft.value = item.value?.own[lang.value] ?? "";
  preview.value = "";
}

onMounted(() => loading.run(async () => take(await api.get<Texts>("/club/texts"))));
watch([code, lang], () => {
  draft.value = own.value;
  preview.value = "";
  saving.error.value = null;
  saving.done.value = false;
});

async function setForm(value: AddressForm): Promise<void> {
  const out = await form.run(() => api.patch<Texts>("/club/texts", { address: value }));
  if (out) {
    take(out);
    applyLook({ ...look, address: value });
  }
}

async function save(text: string): Promise<void> {
  const out = await saving.run(() => api.patch<Texts>("/club/texts", { texts: { [code.value]: { [lang.value]: text } } }));
  if (out) take(out);
}

const made = (text: string) => api.post<{ text: string; html: string }>("/club/texts/preview", { code: code.value, lang: lang.value, text });
const madeHtml = async (text: string) => (await made(text)).html;
async function showPreview(): Promise<void> {
  const out = await previewing.run(() => made(draft.value));
  if (out) preview.value = out.text;
}

/** A placeholder as it is written in a text: {name}. */
function ph(name: string): string {
  return `{${name}}`;
}

const editor = ref<InstanceType<typeof MarkdownEditor> | null>(null);
function insert(name: string): void {
  if (editor.value) return editor.value.type(ph(name));
  draft.value = `${draft.value}{${name}}`;
}
</script>

<template>
  <div v-if="data" class="stack">
    <section class="card stack" aria-labelledby="texts-address">
      <h2 id="texts-address">{{ t("settings.texts.addressTitle") }}</h2>
      <p class="muted">{{ t("settings.texts.addressIntro") }}</p>
      <div class="choice" role="radiogroup" :aria-label="t('settings.texts.addressTitle')">
        <label v-for="f in ['sie', 'du'] as const" :key="f" class="check">
          <input type="radio" name="address" :value="f" :checked="data.address === f" :disabled="form.busy.value" @change="setForm(f)" />
          {{ t(`settings.texts.address.${f}`) }}
        </label>
      </div>
      <ErrorNote :error="form.error.value" />
    </section>

    <section class="card stack" aria-labelledby="texts-own">
      <h2 id="texts-own">{{ t("settings.texts.ownTitle") }}</h2>
      <p class="muted">{{ t("settings.texts.ownIntro") }}</p>
      <div class="fields">
        <label class="field wide">
          <span>{{ t("settings.texts.text") }}</span>
          <select v-model="code">
            <optgroup v-for="g in groups" :key="g" :label="t(`settings.texts.groups.${g}`)">
              <option v-for="i in data.items.filter((x) => x.group === g)" :key="i.code" :value="i.code">
                {{ t(`settings.texts.items.${i.code}`) }}{{ Object.keys(i.own).length ? " ●" : "" }}
              </option>
            </optgroup>
          </select>
        </label>
        <label class="field">
          <span>{{ t("settings.texts.language") }}</span>
          <select v-model="lang">
            <option v-for="(name, key) in LOCALES" :key="key" :value="key">{{ name }}</option>
          </select>
        </label>
      </div>
      <template v-if="item">
        <div class="stack default">
          <strong>{{ t("settings.texts.default") }}</strong>
          <p class="own-text muted">{{ item.defaults[lang] }}</p>
        </div>
        <MarkdownEditor
          v-if="item.markdown"
          ref="editor"
          :key="`${code} ${lang}`"
          v-model="draft"
          :label="own ? t('settings.texts.ownText') : t('settings.texts.ownEmpty')"
          :preview="madeHtml"
          :rows="6"
          :max="item.limit"
        />
        <label v-else class="field wide">
          <span>{{ own ? t("settings.texts.ownText") : t("settings.texts.ownEmpty") }}</span>
          <input v-if="item.one_line" v-model="draft" :maxlength="item.limit" :placeholder="item.defaults[lang]" />
          <textarea v-else v-model="draft" rows="6" :maxlength="item.limit" :placeholder="item.defaults[lang]" />
        </label>
        <p class="muted small">
          {{ t("settings.texts.placeholders") }}
          <button v-for="name in item.placeholders" :key="name" type="button" class="chip" @click="insert(name)">{{ ph(name) }}</button>
          <span v-if="item.required.length"> · {{ t("settings.texts.required", [item.required.map(ph).join(", ")]) }}</span>
          · {{ t("settings.texts.limit", [draft.length, item.limit]) }}
          <template v-if="item.markdown"> · {{ t("settings.texts.previewNote") }}</template>
        </p>
        <ErrorNote :error="saving.error.value || previewing.error.value" />
        <p v-if="saving.done.value && !dirty" class="note ok">{{ t("common.saved") }}</p>
        <div class="actions">
          <button type="button" class="primary" :disabled="saving.busy.value || !dirty || !draft.trim()" @click="save(draft)">{{ t("common.save") }}</button>
          <button v-if="!item.markdown" type="button" :disabled="previewing.busy.value" @click="showPreview">{{ t("settings.texts.preview") }}</button>
          <button v-if="own" type="button" :disabled="saving.busy.value" @click="save('')">{{ t("settings.texts.reset") }}</button>
        </div>
        <div v-if="preview" class="stack preview">
          <strong>{{ t("settings.texts.previewTitle") }}</strong>
          <p class="own-text">{{ preview }}</p>
        </div>
      </template>
    </section>
  </div>
  <ErrorNote v-else :error="loading.error.value" />
</template>

<style scoped>
.choice {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.wide {
  flex: 1 1 320px;
}
.default p,
.preview p {
  margin: 0;
  padding: 8px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel2, var(--bg));
  overflow-wrap: anywhere;
}
.chip {
  font-family: var(--mono, monospace);
  font-size: 0.8rem;
  padding: 0 6px;
  margin: 2px 4px 2px 0;
  min-height: 0;
}
textarea {
  width: 100%;
  resize: vertical;
}
</style>
