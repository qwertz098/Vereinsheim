<script setup lang="ts">
// The privacy notice generator (backend app/privacy): questionnaire, draft from the modules switched on, AI prompt,
// saved versions with comparison, publishing as the club's privacy notice (/terms/privacy).
import { computed, nextTick, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import { formatDay } from "../../dates";

type Lang = "de" | "en";
interface Answers {
  controller_name: string;
  controller_address: string;
  controller_email: string;
  controller_phone: string;
  representatives: string;
  dpo: boolean;
  dpo_contact: string;
  hosting: "own" | "provider";
  hosting_provider: string;
  hosting_location: string;
  hosting_third_country: boolean;
  email_provider: string;
  backup_provider: string;
  backup_third_country: boolean;
  federations: string;
  insurance: string;
  other_recipients: string;
  state: string;
  authority_other: string;
  authority_extra: string;
  extra: string;
}
interface Authority {
  code: string;
  name: string;
}
interface Facts {
  modules: Record<string, boolean>;
  email: string;
  whatsapp: string;
  backup_host: string;
  retention_years: number;
}
interface Draft {
  text: Record<Lang, string>;
  html: Record<Lang, string>;
  facts: Facts;
  missing: string[];
  too_long: string[];
}
interface Item {
  id: number;
  version: number;
  edited: boolean;
  note: string;
  created_at: string;
  published_at: string | null;
  published_as: number | null;
  live: boolean;
}
interface Versions {
  items: Item[];
  published_version: number;
  published_elsewhere: boolean;
}
interface Version {
  item: Item;
  text: Record<Lang, string>;
  html: Record<Lang, string>;
}
interface DiffLine {
  op: " " | "+" | "-";
  text: string;
}

const { t, locale } = useI18n();
const loading = useAction();
const { busy, error, done, run } = useAction(); // the questionnaire
const drafting = useAction(); // saving a version, the prompt
const listing = useAction(); // the versions: show, publish, delete, compare
const loaded = ref<Answers | null>(null);
const form = ref<Answers | null>(null);
const clubName = ref("");
const authorities = ref<Authority[]>([]);
const draft = ref<Draft | null>(null);
const versions = ref<Versions | null>(null);
const lang = ref<Lang>(locale.value.startsWith("de") ? "de" : "en");
const editing = ref(false);
const edited = ref<Record<Lang, string>>({ de: "", en: "" });
let before: Record<Lang, string> = { de: "", en: "" }; // the draft when editing began: a language left as it was stays the draft
const note = ref("");
const shown = ref<Version | null>(null);

const STATES = ["BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH"];

async function loadAll(): Promise<void> {
  const a = await api.get<{ answers: Answers; club_name: string; authorities: Authority[] }>("/privacy/answers");
  loaded.value = { ...a.answers };
  form.value = { ...a.answers };
  clubName.value = a.club_name;
  authorities.value = a.authorities;
  draft.value = await api.get<Draft>("/privacy/draft");
  versions.value = await api.get<Versions>("/privacy/versions");
  suggestCompare();
}
onMounted(() => loading.run(loadAll));

const authorityName = computed(() => authorities.value.find((x) => x.code === form.value?.state)?.name ?? "");

async function saveAnswers(): Promise<void> {
  if (!form.value || !loaded.value) return;
  const body = changed(loaded.value, form.value);
  await run(async () => {
    const a = await api.patch<{ answers: Answers }>("/privacy/answers", body);
    loaded.value = { ...a.answers };
    form.value = { ...a.answers };
    draft.value = await api.get<Draft>("/privacy/draft");
  });
}

function startEdit(): void {
  if (!draft.value) return;
  before = { ...draft.value.text };
  edited.value = { ...before };
  editing.value = true;
}

async function saveVersion(): Promise<void> {
  const text = editing.value
    ? Object.fromEntries((["de", "en"] as Lang[]).filter((l) => edited.value[l] !== before[l]).map((l) => [l, edited.value[l]]))
    : undefined;
  await drafting.run(async () => {
    shown.value = await api.post<Version>("/privacy/versions", { text, note: note.value });
    versions.value = await api.get<Versions>("/privacy/versions");
    suggestCompare();
    editing.value = false;
    note.value = "";
  });
}

async function show(item: Item): Promise<void> {
  await listing.run(async () => {
    shown.value = await api.get<Version>(`/privacy/versions/${item.id}`);
  });
}

// publishing and deleting are confirmed in the page, never in a browser dialog
const pending = ref<{ kind: "publish" | "delete"; item: Item } | null>(null);

async function confirmPending(): Promise<void> {
  const p = pending.value;
  pending.value = null;
  if (p?.kind === "publish") await publish(p.item);
  else if (p?.kind === "delete") await remove(p.item);
}

async function publish(item: Item): Promise<void> {
  await listing.run(async () => {
    versions.value = await api.post<Versions>(`/privacy/versions/${item.id}/publish`, {});
  });
}

async function remove(item: Item): Promise<void> {
  await listing.run(async () => {
    await api.del(`/privacy/versions/${item.id}`);
    if (shown.value?.item.id === item.id) shown.value = null;
    versions.value = await api.get<Versions>("/privacy/versions");
    suggestCompare();
  });
}

// --- comparing two versions ---
const diffA = ref<number | null>(null);
const diffB = ref<number | null>(null);
const diff = ref<{ lines: DiffLine[]; added: number; removed: number } | null>(null);
/** Offers the two newest versions; a comparison shown of others is gone with its choice. */
function suggestCompare(): void {
  const items = versions.value?.items ?? [];
  diffB.value = items[0]?.id ?? null;
  diffA.value = items[1]?.id ?? null;
  diff.value = null;
}
async function compare(): Promise<void> {
  if (diffA.value === null || diffB.value === null) return;
  await listing.run(async () => {
    diff.value = await api.get("/privacy/diff", { a: diffA.value, b: diffB.value, lang: lang.value });
  });
}

// --- the AI prompt ---
const promptBox = ref<HTMLTextAreaElement | null>(null);
const prompt = ref("");
const copied = ref(false);
async function copyPrompt(): Promise<void> {
  copied.value = false;
  const r = await drafting.run(() => api.get<{ prompt: string }>("/privacy/prompt", { target: lang.value }));
  if (!r) return;
  prompt.value = r.prompt;
  try {
    await navigator.clipboard.writeText(prompt.value);
  } catch {
    // no clipboard (plain http): the text is shown below, selected, so Ctrl+C copies it
    await nextTick();
    promptBox.value?.focus();
    promptBox.value?.select();
    document.execCommand("copy");
  }
  copied.value = true;
}

const FIELDS: (keyof Answers)[] = [
  "controller_name", "controller_address", "controller_email", "controller_phone", "representatives",
];
const MULTILINE = new Set<keyof Answers>(["controller_address", "representatives", "federations", "other_recipients",
  "authority_other", "authority_extra"]);
</script>

<template>
  <div v-if="form && draft" class="stack privacy">
    <p class="note warn">{{ t("privacy.disclaimer") }}</p>

    <form class="card stack" @submit.prevent="saveAnswers">
      <h2>{{ t("privacy.questionnaire") }}</h2>
      <p class="muted">{{ t("privacy.intro") }}</p>
      <div class="fields">
        <label v-for="key in FIELDS" :key="key" class="field" :class="{ wide: MULTILINE.has(key) }">
          <span>{{ t(`privacy.f.${key}`) }}</span>
          <textarea v-if="MULTILINE.has(key)" v-model="form[key] as string" rows="3" maxlength="500" />
          <input v-else v-model="form[key] as string" :type="key === 'controller_email' ? 'email' : 'text'"
                 :placeholder="key === 'controller_name' ? clubName : ''" :maxlength="key === 'controller_phone' ? 50 : 200" />
        </label>
      </div>
      <label class="check"><input v-model="form.dpo" type="checkbox" /> {{ t("privacy.f.dpo") }}</label>
      <label v-if="form.dpo" class="field wide">
        <span>{{ t("privacy.f.dpo_contact") }}</span>
        <textarea v-model="form.dpo_contact" rows="2" maxlength="500" />
      </label>
      <h3>{{ t("privacy.hostingHead") }}</h3>
      <div class="fields">
        <label class="field">
          <span>{{ t("privacy.f.hosting") }}</span>
          <select v-model="form.hosting">
            <option value="provider">{{ t("privacy.hostingProvider") }}</option>
            <option value="own">{{ t("privacy.hostingOwn") }}</option>
          </select>
        </label>
        <template v-if="form.hosting === 'provider'">
          <label class="field"><span>{{ t("privacy.f.hosting_provider") }}</span>
            <input v-model="form.hosting_provider" maxlength="200" /></label>
          <label class="field"><span>{{ t("privacy.f.hosting_location") }}</span>
            <input v-model="form.hosting_location" maxlength="200" /></label>
        </template>
        <label v-if="draft.facts.email === 'smtp'" class="field"><span>{{ t("privacy.f.email_provider") }}</span>
          <input v-model="form.email_provider" maxlength="200" /></label>
        <label v-if="draft.facts.backup_host" class="field">
          <span>{{ t("privacy.f.backup_provider", { host: draft.facts.backup_host }) }}</span>
          <input v-model="form.backup_provider" maxlength="200" /></label>
      </div>
      <label v-if="form.hosting === 'provider'" class="check">
        <input v-model="form.hosting_third_country" type="checkbox" /> {{ t("privacy.f.hosting_third_country") }}
      </label>
      <label v-if="draft.facts.backup_host" class="check">
        <input v-model="form.backup_third_country" type="checkbox" /> {{ t("privacy.f.backup_third_country") }}
      </label>
      <h3>{{ t("privacy.recipientsHead") }}</h3>
      <div class="fields">
        <label class="field wide"><span>{{ t("privacy.f.federations") }}</span>
          <textarea v-model="form.federations" rows="2" maxlength="1000" /></label>
        <label class="field"><span>{{ t("privacy.f.insurance") }}</span>
          <input v-model="form.insurance" maxlength="200" /></label>
        <label class="field wide"><span>{{ t("privacy.f.other_recipients") }}</span>
          <textarea v-model="form.other_recipients" rows="2" maxlength="1000" /></label>
      </div>
      <h3>{{ t("privacy.authorityHead") }}</h3>
      <div class="fields">
        <label class="field">
          <span>{{ t("privacy.f.state") }}</span>
          <select v-model="form.state">
            <option value="">–</option>
            <option v-for="code in STATES" :key="code" :value="code">{{ t(`privacy.states.${code}`) }}</option>
            <option value="other">{{ t("privacy.states.other") }}</option>
          </select>
        </label>
        <label v-if="form.state === 'other'" class="field wide"><span>{{ t("privacy.f.authority_other") }}</span>
          <textarea v-model="form.authority_other" rows="3" maxlength="500" /></label>
        <label class="field wide"><span>{{ t("privacy.f.authority_extra") }}</span>
          <textarea v-model="form.authority_extra" rows="2" maxlength="500" /></label>
      </div>
      <p v-if="authorityName" class="muted">{{ authorityName }}</p>
      <label class="field wide"><span>{{ t("privacy.f.extra") }}</span>
        <textarea v-model="form.extra" rows="4" maxlength="5000" /></label>
      <ErrorNote :error="error" />
      <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
    </form>

    <section class="card stack" aria-labelledby="privacy-draft">
      <h2 id="privacy-draft">{{ t("privacy.draft") }}</h2>
      <p v-if="draft.missing.length" class="note warn">
        {{ t("privacy.missing") }} {{ draft.missing.map((k) => t(`privacy.f.${k}`, { host: draft!.facts.backup_host })).join(", ") }}
      </p>
      <div class="lang" role="group" :aria-label="t('privacy.language')">
        <button v-for="l in ['de', 'en'] as Lang[]" :key="l" type="button" :class="{ primary: lang === l }"
                :aria-pressed="lang === l" @click="lang = l">{{ t(`privacy.lang.${l}`) }}</button>
      </div>
      <textarea v-if="editing" v-model="edited[lang]" class="markdown" rows="24" maxlength="20000" :aria-label="t('privacy.edit')" />
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
      <div v-else class="prose" v-html="draft.html[lang]" />
      <div class="actions wrap">
        <button v-if="!editing" type="button" @click="startEdit">{{ t("privacy.edit") }}</button>
        <button v-else type="button" @click="editing = false">{{ t("privacy.discard") }}</button>
        <input v-model="note" :placeholder="t('privacy.note')" maxlength="200" :aria-label="t('privacy.note')" />
        <button class="primary" type="button" :disabled="drafting.busy.value || draft.missing.length > 0" @click="saveVersion">
          {{ t("privacy.saveVersion") }}
        </button>
      </div>
      <ErrorNote :error="drafting.error.value" />
      <h3>{{ t("privacy.ai") }}</h3>
      <p class="muted">{{ t("privacy.aiHint") }}</p>
      <div class="actions wrap">
        <button type="button" :disabled="drafting.busy.value" @click="copyPrompt">{{ t("privacy.copyPrompt") }}</button>
        <span v-if="copied" class="note ok">{{ t("privacy.copied") }}</span>
      </div>
      <textarea v-if="prompt" ref="promptBox" class="markdown" rows="6" readonly :value="prompt"
                :aria-label="t('privacy.ai')" />
    </section>

    <section v-if="versions" class="card stack" aria-labelledby="privacy-versions">
      <h2 id="privacy-versions">{{ t("privacy.versions") }}</h2>
      <p v-if="versions.published_elsewhere" class="note warn">{{ t("privacy.elsewhere") }}</p>
      <p v-if="versions.items.some((v) => v.live)"><a href="/terms/privacy" target="_blank" rel="noopener">{{ t("privacy.openPage") }}</a></p>
      <p v-if="!versions.items.length" class="muted">{{ t("privacy.noVersions") }}</p>
      <ul class="versions">
        <li v-for="v in versions.items" :key="v.id">
          <span class="title">
            <strong>{{ t("privacy.versionN", { n: v.version }) }}</strong>
            <span class="muted">{{ formatDay(v.created_at.slice(0, 10), locale) }}</span>
            <span v-if="v.edited" class="badge">{{ t("privacy.edited") }}</span>
            <span v-if="v.live" class="badge live">{{ t("privacy.live") }}</span>
            <span v-else-if="v.published_at" class="badge">{{ t("privacy.wasPublished") }}</span>
            <span v-if="v.note" class="muted">{{ v.note }}</span>
          </span>
          <span class="buttons">
            <button type="button" @click="show(v)">{{ t("privacy.show") }}</button>
            <button type="button" :disabled="v.live || listing.busy.value" @click="pending = { kind: 'publish', item: v }">{{ t("privacy.publish") }}</button>
            <button v-if="!v.published_at" type="button" :disabled="listing.busy.value" @click="pending = { kind: 'delete', item: v }">{{ t("common.delete") }}</button>
          </span>
        </li>
      </ul>
      <div v-if="pending" class="note warn stack" role="alertdialog" aria-labelledby="privacy-pending">
        <p id="privacy-pending">
          {{ t(pending.kind === "publish" ? "privacy.publishConfirm" : "privacy.deleteConfirm", { version: pending.item.version }) }}
        </p>
        <div class="actions wrap">
          <button class="primary" type="button" @click="confirmPending">
            {{ t(pending.kind === "publish" ? "privacy.publish" : "common.delete") }}
          </button>
          <button type="button" @click="pending = null">{{ t("common.cancel") }}</button>
        </div>
      </div>
      <ErrorNote :error="listing.error.value" />
      <div v-if="shown" class="stack">
        <h3>{{ t("privacy.versionN", { n: shown.item.version }) }}</h3>
        <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
        <div class="prose" v-html="shown.html[lang]" />
      </div>
      <template v-if="versions.items.length > 1">
        <h3>{{ t("privacy.compare") }}</h3>
        <div class="actions wrap">
          <select v-model="diffA" :aria-label="t('privacy.older')">
            <option v-for="v in versions.items" :key="v.id" :value="v.id">{{ t("privacy.versionN", { n: v.version }) }}</option>
          </select>
          <select v-model="diffB" :aria-label="t('privacy.newer')">
            <option v-for="v in versions.items" :key="v.id" :value="v.id">{{ t("privacy.versionN", { n: v.version }) }}</option>
          </select>
          <button type="button" :disabled="diffA === null || diffB === null" @click="compare">{{ t("privacy.compare") }}</button>
        </div>
        <template v-if="diff">
          <p class="muted">{{ t("privacy.diffCount", { added: diff.added, removed: diff.removed }) }}</p>
          <pre class="diff"><span v-for="(line, i) in diff.lines" :key="i" :class="{ add: line.op === '+', del: line.op === '-' }">{{ line.op }} {{ line.text }}
</span></pre>
        </template>
      </template>
    </section>
  </div>
  <ErrorNote v-else :error="loading.error.value" />
</template>

<style scoped>
.privacy h2,
.privacy h3 {
  margin: 0;
}
.privacy h2 {
  font-size: 1.15rem;
}
.privacy .stack > h3 {
  font-size: 1rem;
  margin-top: 16px;
}
.field.wide {
  grid-column: 1 / -1;
}
.field textarea,
.markdown {
  width: 100%;
  box-sizing: border-box;
  font: inherit;
}
.markdown {
  font-family: var(--mono, monospace);
  font-size: 0.9rem;
}
.check {
  display: flex;
  gap: 8px;
  align-items: center;
}
.lang,
.actions.wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.actions.wrap select {
  width: auto;
}
.actions.wrap input {
  flex: 1 1 240px;
  width: auto;
}
.prose {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 16px;
  max-height: 60vh;
  overflow: auto;
  overflow-wrap: anywhere;
  background: var(--panel);
}
.stack > .versions {
  list-style: none;
  padding: 0;
  margin-bottom: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.versions li {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  border-bottom: 1px solid var(--line);
  padding-bottom: 8px;
}
.versions .title,
.versions .buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.badge {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 0 8px;
  font-size: 0.85rem;
}
.badge.live {
  border-color: var(--accent);
  color: var(--accent);
}
.diff {
  max-height: 50vh;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px;
  font-size: 0.85rem;
}
.diff .add {
  background: rgba(40, 160, 70, 0.15);
}
.diff .del {
  background: rgba(200, 50, 50, 0.15);
  text-decoration: line-through;
}
</style>
