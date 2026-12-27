<script setup lang="ts">
// Settings › Terms: the club's terms of use, privacy notice and imprint, each as its own text (Markdown per
// language) or a link; publishing makes a new version. The terms of use are agreed to on sign-up and on confirmation
// links (consent topic "terms"); for every version the board chooses whether existing members are asked too. Templates are a start, marked as such, and no legal advice.
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { LOCALES, type Locale } from "../../i18n";
import { pagePreview } from "../../markdown";

type Doc = "terms" | "privacy" | "imprint";
interface DocOut {
  doc: Doc;
  mode: "none" | "text" | "link";
  url: string;
  text: Record<string, string>;
  version: number;
  updated_at: string;
  accepted: number;
  ask_members: boolean;
  versions: { version: number; created_at: string; editorial: boolean; ask_members: boolean }[];
}
interface Draft {
  mode: "text" | "link";
  url: string;
  text: Record<string, string>;
  lang: Locale;
  editorial: boolean;
  ask: boolean; // the terms of use: ask existing members for this version too
}

const DOCS: Doc[] = ["terms", "privacy", "imprint"];
const { t, locale } = useI18n();
const items = ref<Record<Doc, DocOut> | null>(null);
const drafts = reactive({} as Record<Doc, Draft>);
const loading = useAction();
const actions = Object.fromEntries(DOCS.map((d) => [d, useAction()])) as Record<Doc, ReturnType<typeof useAction>>;

function take(list: DocOut[]): void {
  items.value = Object.fromEntries(list.map((d) => [d.doc, d])) as Record<Doc, DocOut>;
  for (const d of list) {
    drafts[d.doc] = {
      mode: d.mode === "link" ? "link" : "text", url: d.url, text: { ...d.text },
      lang: (locale.value as Locale) in LOCALES ? (locale.value as Locale) : "en", editorial: false, ask: false,
    };
  }
}

onMounted(() => loading.run(async () => take((await api.get<{ items: DocOut[] }>("/club/terms")).items)));

// a text with gaps of the template still in it ("[Street]") is asked about first
const gaps = ref<Doc | null>(null);
async function publish(doc: Doc, sure = false): Promise<void> {
  const d = drafts[doc];
  gaps.value = !sure && d.mode === "text" && Object.values(d.text).some((x) => /\[[^\]\n]+\](?!\()/.test(x ?? "")) ? doc : null;
  if (gaps.value) return;
  const out = await actions[doc].run(() => api.post<{ items: DocOut[] }>("/club/terms", {
    doc, mode: d.mode, url: d.mode === "link" ? d.url : "", text: d.mode === "text" ? d.text : {}, editorial: doc === "terms" && d.editorial,
    ask_members: doc === "terms" && d.ask,
  }));
  if (out) take(out.items);
}

const removing = ref<Doc | null>(null);
async function remove(doc: Doc): Promise<void> {
  removing.value = null;
  const out = await actions[doc].run(() => api.post<{ items: DocOut[] }>("/club/terms/remove", { doc }));
  if (out) take(out.items);
}

const templateFor = ref<Doc | null>(null);
async function loadTemplate(doc: Doc): Promise<void> {
  const d = drafts[doc];
  const out = await actions[doc].run(() => api.get<{ text: Record<string, string> }>("/club/terms/template", { doc }));
  if (out) {
    d.mode = "text";
    d.text = { ...out.text };
    templateFor.value = doc;
  }
}
</script>

<template>
  <div v-if="items" class="stack">
    <p class="muted">{{ t("settings.terms.intro") }}</p>
    <section v-for="doc in DOCS" :key="doc" class="card stack" :aria-labelledby="`terms-${doc}`">
      <h2 :id="`terms-${doc}`">{{ t(`settings.terms.title.${doc}`) }}</h2>
      <p class="muted">
        <template v-if="items[doc].mode !== 'none'">{{ t("settings.terms.published", [items[doc].version, formatDay(items[doc].updated_at.slice(0, 10), locale)]) }}</template>
        <template v-else>{{ t("settings.terms.none") }}</template>
        <template v-if="doc === 'terms' && items[doc].mode !== 'none'"> · {{ t("settings.terms.accepted", [items[doc].accepted]) }}</template>
      </p>
      <p class="muted small">{{ t(`settings.terms.about.${doc}`) }}</p>
      <p v-if="doc === 'privacy'"><RouterLink :to="{ name: 'settings', params: { tab: 'privacy' } }">{{ t("settings.terms.generator") }}</RouterLink></p>
      <div class="choice" role="radiogroup" :aria-label="t(`settings.terms.title.${doc}`)">
        <label class="check"><input v-model="drafts[doc].mode" type="radio" :name="`mode-${doc}`" value="text" /> {{ t("settings.terms.modeText") }}</label>
        <label class="check"><input v-model="drafts[doc].mode" type="radio" :name="`mode-${doc}`" value="link" /> {{ t("settings.terms.modeLink") }}</label>
      </div>
      <label v-if="drafts[doc].mode === 'link'" class="field wide">
        <span>{{ t("settings.terms.url") }}</span>
        <input v-model="drafts[doc].url" maxlength="500" placeholder="https://… /impressum" />
      </label>
      <template v-else>
        <div class="fields">
          <label class="field">
            <span>{{ t("settings.texts.language") }}</span>
            <select v-model="drafts[doc].lang">
              <option v-for="(name, key) in LOCALES" :key="key" :value="key">{{ name }}</option>
            </select>
          </label>
        </div>
        <p v-if="templateFor === doc" class="note warn">{{ t("settings.terms.templateLoaded") }}</p>
        <MarkdownEditor
          :key="drafts[doc].lang"
          :model-value="drafts[doc].text[drafts[doc].lang] ?? ''"
          :label="t('settings.terms.text')"
          :preview="pagePreview"
          :rows="12"
          :max="30000"
          @update:model-value="drafts[doc].text[drafts[doc].lang] = $event"
        />
      </template>
      <label v-if="doc === 'terms' && items[doc].version" class="check">
        <!-- a correction keeps the choice of the version it corrects, unless the board changes it below -->
        <input v-model="drafts[doc].editorial" type="checkbox" @change="drafts[doc].ask = drafts[doc].editorial && items[doc].ask_members" />
        {{ t("settings.terms.editorial") }}
      </label>
      <fieldset v-if="doc === 'terms'" class="stack ask">
        <legend>{{ t("settings.terms.askTitle") }}</legend>
        <label class="check"><input v-model="drafts[doc].ask" type="radio" name="terms-ask" :value="false" /> {{ t("settings.terms.askNew") }}</label>
        <label class="check"><input v-model="drafts[doc].ask" type="radio" name="terms-ask" :value="true" /> {{ t("settings.terms.askAll") }}</label>
        <p class="muted small">{{ t("settings.terms.askHint") }}</p>
      </fieldset>
      <ErrorNote :error="actions[doc].error.value" />
      <div class="actions">
        <button type="button" class="primary" :disabled="actions[doc].busy.value" @click="publish(doc)">{{ t("settings.terms.publish") }}</button>
        <button type="button" :disabled="actions[doc].busy.value" @click="loadTemplate(doc)">{{ t("settings.terms.template") }}</button>
        <a v-if="items[doc].mode !== 'none'" class="button" :href="items[doc].mode === 'link' ? items[doc].url : `/terms/${doc}`" target="_blank" rel="noopener">{{ t("settings.terms.open") }}</a>
        <button v-if="items[doc].mode !== 'none'" type="button" class="danger" :disabled="actions[doc].busy.value" @click="removing = doc">{{ t("settings.terms.remove") }}</button>
      </div>
      <details v-if="items[doc].versions.length">
        <summary>{{ t("consents.versions") }}</summary>
        <ul class="versions">
          <li v-for="v in items[doc].versions" :key="v.version">
            {{ t("consents.version", [v.version]) }} · {{ formatDay(v.created_at.slice(0, 10), locale) }}<template v-if="v.editorial"> · {{ t("consents.editorial") }}</template>
            · {{ v.ask_members ? t("consents.askedAll") : t("consents.askedNew") }}
          </li>
        </ul>
      </details>
      <ConfirmBox v-if="gaps === doc" :text="t('settings.terms.confirmGaps')" :yes="t('settings.terms.publish')" @yes="publish(doc, true)" @no="gaps = null" />
      <ConfirmBox v-if="removing === doc" :text="t('settings.terms.confirmRemove')" :yes="t('settings.terms.remove')" danger @yes="remove(doc)" @no="removing = null" />
    </section>
  </div>
  <ErrorNote v-else :error="loading.error.value" />
</template>

<style scoped>
.choice {
  display: flex;
  gap: 24px;
  flex-wrap: wrap;
}
.ask p {
  padding-left: 24px;
}
.ask p,
.versions {
  margin: 0;
}
.wide {
  flex: 1 1 320px;
}
textarea {
  width: 100%;
  resize: vertical;
  font-family: var(--mono, monospace);
  font-size: 0.9rem;
}
</style>
