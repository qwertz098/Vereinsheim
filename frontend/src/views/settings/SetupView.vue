<script setup lang="ts">
// Switching to Vereinsheim: the prompt for an AI assistant, the setup file it writes (preview, then apply), what the
// last file left (logo address, consent text drafts, open questions), and the member list import. Every part is
// optional; the server does all checks (setup.py, member_import.py).
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { currentLocale } from "../../i18n";
import MemberImport from "./MemberImport.vue";

interface Step {
  section: string;
  path: string;
  name: string;
  action: "create" | "update" | "unchanged" | "draft" | "error" | "skip";
  before: Record<string, string>;
  after: Record<string, string>;
  text: string;
  guesses: string[];
}
interface OpenContact {
  where: string;
  role: "contact" | "deputy";
  name: string;
  reason: "not_found" | "ambiguous";
}
interface Guess {
  path: string;
  note: string;
}
interface Result {
  applied: boolean;
  steps: Step[];
  problems: { path: string; text: string }[];
  open_contacts: OpenContact[];
  logo_url: string;
  website: string;
  notes: string[];
  open_questions: string[];
  guesses: Guess[];
  counts: Record<string, number>;
}
interface Wording {
  title: string;
  body: string;
}
interface Draft {
  topic: string;
  required: boolean;
  content: Record<string, Wording>;
  published_version: number | null;
}
interface State {
  applied_at: string;
  website: string;
  documents: string[];
  logo_url: string;
  notes: string[];
  open_questions: string[];
  guesses: Guess[];
  open_contacts: OpenContact[];
  drafts: Draft[];
}

defineProps<{ embedded?: boolean }>(); // a step of the guided set-up: the member list is a step of its own there
const { t, te } = useI18n();

// --- the prompt ---
const promptLang = ref<"de" | "en">(currentLocale() === "de" ? "de" : "en");
const prompt = ref("");
const copied = ref(false);
const promptBox = ref<HTMLTextAreaElement | null>(null);
const promptShown = ref(false);
const promptAction = useAction();
async function loadPrompt(): Promise<void> {
  copied.value = false;
  const r = await promptAction.run(() => api.get<{ text: string }>("/setup/prompt", { lang: promptLang.value }));
  if (r) prompt.value = r.text;
}
async function copyPrompt(): Promise<void> {
  try {
    await navigator.clipboard.writeText(prompt.value);
  } catch {
    // no clipboard (plain http): open the text and select it, so Ctrl+C copies it
    promptShown.value = true;
    await nextTick();
    promptBox.value?.focus();
    promptBox.value?.select();
    document.execCommand("copy");
  }
  copied.value = true;
}
watch(promptLang, loadPrompt);

// --- the setup file ---
const text = ref("");
const result = ref<Result | null>(null);
const checked = ref(""); // the text the preview was made for: apply only that
const fileAction = useAction();
function pickFile(event: Event): void {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = ""; // choosing the same file again reads it again
  if (!file) return;
  void file.text().then((value) => {
    text.value = value;
    void check();
  });
}
async function check(): Promise<void> {
  const r = await fileAction.run(() => api.post<Result>("/setup/preview", { text: text.value }));
  result.value = r ?? null;
  checked.value = r ? text.value : "";
}
async function apply(): Promise<void> {
  const r = await fileAction.run(() => api.post<Result>("/setup/apply", { text: checked.value }));
  if (r) {
    result.value = r;
    checked.value = "";
    await loadState();
  }
}
const changes = computed(() => (result.value?.counts.create ?? 0) + (result.value?.counts.update ?? 0) + (result.value?.counts.draft ?? 0));
// a file with only notes, questions or the logo address is worth applying too: they are kept for the board
const keeps = computed(
  () =>
    !!result.value &&
    !!(result.value.notes.length || result.value.open_questions.length || result.value.guesses.length || result.value.logo_url || result.value.website),
);
/** Only http(s) addresses become links; anything else is shown as text. */
const isWeb = (url: string) => /^https?:\/\//i.test(url);
const label = (group: string, key: string) => (te(`setup.${group}.${key}`) ? t(`setup.${group}.${key}`) : key);
// The preview names modules by their key and values as the file writes them: show both in words.
const keyLabel = (section: string, key: string) => (section === "modules" && te(`modules.${key}.name`) ? t(`modules.${key}.name`) : label("keys", key));
const VALUES: Record<string, string> = { true: "setup.file.yes", false: "setup.file.no" };
const PRORATION: Record<string, string> = { month: "fees.settings.prorationMonth", period: "fees.settings.prorationPeriod" };
function valueText(key: string, value: string): string {
  const known = key === "proration" ? PRORATION[value] : VALUES[value];
  return known ? t(known) : value;
}
const shownSteps = computed(() => result.value?.steps ?? []);

// --- what the last file left ---
const state = ref<State | null>(null);
const editing = ref<Record<string, Record<string, Wording>>>({});
const stateAction = useAction();
async function loadState(): Promise<void> {
  const s = await stateAction.run(() => api.get<State>("/setup"));
  if (s) setState(s);
}
function setState(s: State): void {
  state.value = s;
  editing.value = Object.fromEntries(
    s.drafts.map((d) => [d.topic, Object.fromEntries(Object.entries(d.content).map(([k, v]) => [k, { ...v }]))]),
  );
}
const askTerms = ref(false); // the terms of use: ask existing members too, not only who signs up
async function publish(d: Draft): Promise<void> {
  const s = await stateAction.run(() =>
    api.post<State>(`/setup/drafts/${d.topic}/publish`, { content: editing.value[d.topic], ...(d.topic === "terms" ? { ask_members: askTerms.value } : {}) }),
  );
  if (s) setState(s);
}
async function discard(d: Draft): Promise<void> {
  const s = await stateAction.run(() => api.del<State>(`/setup/drafts/${d.topic}`));
  if (s) setState(s);
}
async function hideNotes(): Promise<void> {
  const s = await stateAction.run(() => api.del<State>("/setup/notes"));
  if (s) setState(s);
}
const hasNotes = computed(
  () =>
    !!state.value &&
    (state.value.notes.length || state.value.open_questions.length || state.value.guesses.length || state.value.open_contacts.length),
);

onMounted(async () => {
  await Promise.all([loadPrompt(), loadState()]);
});
</script>

<template>
  <div class="setup stack">
    <p v-if="!embedded" class="muted">
      {{ t("setup.intro") }} <RouterLink :to="{ name: 'guides' }">{{ t("setup.guided") }}</RouterLink>
    </p>

    <section class="card stack" aria-labelledby="setup-prompt">
      <h2 id="setup-prompt">{{ t("setup.prompt.title") }}</h2>
      <p>{{ t("setup.prompt.intro") }}</p>
      <p class="note">{{ t("setup.prompt.privacy") }}</p>
      <div class="row">
        <label class="field lang">
          <span>{{ t("setup.prompt.language") }}</span>
          <select v-model="promptLang" data-not-saved>
            <option value="de">Deutsch</option>
            <option value="en">English</option>
          </select>
        </label>
        <button class="primary" type="button" :disabled="!prompt" @click="copyPrompt">{{ t("setup.prompt.copy") }}</button>
        <a class="button" href="/api/v1/setup/schema">{{ t("setup.prompt.schema") }}</a>
      </div>
      <p v-if="copied" class="note ok" role="status">{{ t("setup.prompt.copied") }}</p>
      <details :open="promptShown" @toggle="promptShown = ($event.target as HTMLDetailsElement).open">
        <summary>{{ t("setup.prompt.show") }}</summary>
        <textarea ref="promptBox" class="prompt" readonly :value="prompt" rows="16" :aria-label="t('setup.prompt.title')"></textarea>
      </details>
      <ErrorNote :error="promptAction.error.value" />
    </section>

    <section class="card stack" aria-labelledby="setup-file">
      <h2 id="setup-file">{{ t("setup.file.title") }}</h2>
      <p>{{ t("setup.file.intro") }}</p>
      <div class="row">
        <label class="button">
          {{ t("setup.file.choose") }}
          <input type="file" accept=".json,.txt,application/json,text/plain" hidden @change="pickFile" />
        </label>
      </div>
      <label class="field">
        <span>{{ t("setup.file.paste") }}</span>
        <textarea v-model="text" rows="5" spellcheck="false" class="mono"></textarea>
      </label>
      <div class="row">
        <button type="button" :disabled="!text.trim() || fileAction.busy.value" @click="check">{{ t("setup.file.check") }}</button>
        <button
          class="primary"
          type="button"
          :disabled="!checked || checked !== text || fileAction.busy.value || !(changes || keeps)"
          @click="apply"
        >
          {{ t("setup.file.apply") }}
        </button>
      </div>
      <ErrorNote :error="fileAction.error.value" />

      <template v-if="result">
        <p class="note" :class="{ ok: result.applied }" role="status">
          {{ result.applied ? t("setup.file.applied") : t("setup.file.previewOnly") }}
          <span v-for="(n, action) in result.counts" :key="action" class="count">{{ label("actions", String(action)) }}: {{ n }}</span>
        </p>
        <table v-if="shownSteps.length" class="list steps">
          <thead>
            <tr>
              <th>{{ t("setup.file.what") }}</th>
              <th>{{ t("setup.file.result") }}</th>
              <th>{{ t("setup.file.details") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in shownSteps" :key="s.path" :class="s.action">
              <td :data-label="t('setup.file.what')">
                <strong>{{ label("sections", s.section) }}</strong>
                <span v-if="s.name" class="after">{{ s.name }}</span>
              </td>
              <td :data-label="t('setup.file.result')">
                <span class="badge" :class="s.action">{{ label("actions", s.action) }}</span>
                <span v-if="s.guesses.length" class="badge guessed">{{ t("setup.file.guessed") }}</span>
              </td>
              <td :data-label="s.text || Object.keys(s.after).length ? t('setup.file.details') : undefined">
                <div v-for="(value, key) in s.after" :key="key" class="change">
                  <span class="muted key">{{ keyLabel(s.section, String(key)) }}:</span>
                  <template v-if="key in s.before">
                    <del>{{ valueText(String(key), s.before[key] || "–") }}</del> →
                  </template>
                  {{ valueText(String(key), value || "–") }}
                </div>
                <div v-if="s.text" class="why">{{ s.text }}</div>
                <div v-for="(g, i) in s.guesses" :key="i" class="why">{{ t("setup.file.guess", [g]) }}</div>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="result.problems.length" class="stack">
          <h3>{{ t("setup.file.problems") }}</h3>
          <ul class="problems">
            <li v-for="(p, i) in result.problems" :key="i"><code>{{ p.path }}</code><span class="after">{{ p.text }}</span></li>
          </ul>
        </div>
        <p v-if="!result.applied && result.open_contacts.length" class="muted">{{ t("setup.file.contactsLater", [result.open_contacts.length]) }}</p>
        <div v-if="!result.applied && (result.logo_url || result.website || result.open_questions.length || result.notes.length || result.guesses.length)" class="stack from-ai">
          <h3>{{ t("setup.after.notesTitle") }}</h3>
          <p v-if="result.logo_url">
            {{ t("setup.after.logoFound") }}
            <a v-if="isWeb(result.logo_url)" :href="result.logo_url" target="_blank" rel="noopener noreferrer">{{ result.logo_url }}</a>
            <code v-else>{{ result.logo_url }}</code>
          </p>
          <p v-if="result.website">
            {{ t("setup.after.website") }}
            <a v-if="isWeb(result.website)" :href="result.website" target="_blank" rel="noopener noreferrer">{{ result.website }}</a>
            <code v-else>{{ result.website }}</code>
          </p>
          <div v-if="result.open_questions.length">
            <p>{{ t("setup.after.questions") }}</p>
            <ul>
              <li v-for="(q, i) in result.open_questions" :key="i">{{ q }}</li>
            </ul>
          </div>
          <div v-if="result.guesses.length">
            <p>{{ t("setup.after.guesses") }}</p>
            <ul>
              <li v-for="(g, i) in result.guesses" :key="i"><code>{{ g.path }}</code><span class="after">{{ g.note }}</span></li>
            </ul>
          </div>
          <div v-if="result.notes.length">
            <p>{{ t("setup.after.notes") }}</p>
            <ul>
              <li v-for="(n, i) in result.notes" :key="i">{{ n }}</li>
            </ul>
          </div>
        </div>
      </template>
    </section>

    <section v-if="state && (state.applied_at || state.drafts.length)" class="card stack" aria-labelledby="setup-after">
      <h2 id="setup-after">{{ t("setup.after.title") }}</h2>
      <div v-if="state.logo_url" class="stack">
        <p>
          {{ t("setup.after.logoFound") }}
          <a v-if="isWeb(state.logo_url)" :href="state.logo_url" target="_blank" rel="noopener noreferrer">{{ state.logo_url }}</a>
          <code v-else>{{ state.logo_url }}</code>
        </p>
        <p class="muted">
          {{ t("setup.after.logoHow") }}
          <RouterLink :to="{ name: 'settings', params: { tab: 'look' } }">{{ t("settings.tabs.look") }}</RouterLink>
        </p>
      </div>
      <p v-if="state.website" class="muted">
        {{ t("setup.after.website") }}
        <a v-if="isWeb(state.website)" :href="state.website" target="_blank" rel="noopener noreferrer">{{ state.website }}</a>
        <code v-else>{{ state.website }}</code>
      </p>

      <div v-if="state.drafts.length" class="stack">
        <h3>{{ t("setup.drafts.title") }}</h3>
        <p class="muted">{{ t("setup.drafts.intro") }}</p>
        <details v-for="d in state.drafts" :key="d.topic" class="draft">
          <summary>
            <strong>{{ d.topic }}</strong>
            <span class="muted">
              {{ d.required ? t("setup.drafts.required") : t("setup.drafts.optional") }} ·
              {{ d.published_version ? t("setup.drafts.replaces", [d.published_version]) : t("setup.drafts.new") }}
            </span>
          </summary>
          <div v-for="(w, lang) in editing[d.topic]" :key="lang" class="stack">
            <label class="field">
              <span>{{ t("setup.drafts.titleIn", [String(lang)]) }}</span>
              <input v-model="w.title" maxlength="200" />
            </label>
            <label class="field">
              <span>{{ t("setup.drafts.bodyIn", [String(lang)]) }}</span>
              <textarea v-model="w.body" rows="8"></textarea>
            </label>
          </div>
          <label v-if="d.topic === 'terms'" class="check"><input v-model="askTerms" type="checkbox" /> {{ t("settings.terms.askAll") }}</label>
          <div class="row">
            <DeleteButton v-if="d.published_version && d.topic !== 'terms'" :label="t('setup.drafts.publish')" :question="t('setup.drafts.confirmPublish', [d.topic, d.published_version])" tone="primary" :busy="stateAction.busy.value" @confirm="publish(d)" />
            <button v-else class="primary" type="button" :disabled="stateAction.busy.value" @click="publish(d)">{{ t("setup.drafts.publish") }}</button>
            <DeleteButton :label="t('setup.drafts.discard')" :question="t('setup.drafts.confirmDiscard', [d.topic])" :busy="stateAction.busy.value" @confirm="discard(d)" />
          </div>
        </details>
      </div>

      <div v-if="hasNotes" class="stack">
        <h3>{{ t("setup.after.notesTitle") }}</h3>
        <div v-if="state.open_contacts.length">
          <p>{{ t("setup.after.openContacts") }}</p>
          <ul>
            <li v-for="(c, i) in state.open_contacts" :key="i">
              {{ c.where }} – {{ label("keys", c.role) }}: <strong>{{ c.name }}</strong>
              <span class="muted after">({{ t(`setup.after.reason.${c.reason}`) }})</span>
            </li>
          </ul>
        </div>
        <div v-if="state.open_questions.length">
          <p>{{ t("setup.after.questions") }}</p>
          <ul>
            <li v-for="(q, i) in state.open_questions" :key="i">{{ q }}</li>
          </ul>
        </div>
        <div v-if="state.guesses.length">
          <p>{{ t("setup.after.guesses") }}</p>
          <ul>
            <li v-for="(g, i) in state.guesses" :key="i"><code>{{ g.path }}</code><span class="after">{{ g.note }}</span></li>
          </ul>
        </div>
        <div v-if="state.notes.length">
          <p>{{ t("setup.after.notes") }}</p>
          <ul>
            <li v-for="(n, i) in state.notes" :key="i">{{ n }}</li>
          </ul>
        </div>
        <div class="row">
          <button type="button" @click="hideNotes">{{ t("setup.after.hide") }}</button>
        </div>
      </div>
      <ErrorNote :error="stateAction.error.value" />
    </section>

    <MemberImport v-if="!embedded" />
  </div>
</template>

<style scoped>
.row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: flex-end;
}
.lang {
  width: 160px;
}
.prompt,
.mono {
  font-family: ui-monospace, "JetBrains Mono", monospace;
  font-size: 0.85rem;
}
.prompt {
  margin-top: 8px;
}
.count {
  margin-left: 10px;
  white-space: nowrap;
}
.badge {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 0.8rem;
  background: var(--panel2);
  border: 1px solid var(--line);
}
.badge.create,
.badge.draft {
  background: color-mix(in srgb, var(--ok) 14%, transparent);
  color: var(--ok);
}
.badge.update {
  background: var(--accent-soft);
  color: var(--accent-text);
}
.badge.guessed {
  margin-left: 4px;
  background: color-mix(in srgb, var(--warn) 14%, transparent);
  color: var(--warn);
}
.badge.error,
.badge.skip {
  background: color-mix(in srgb, var(--danger) 12%, transparent);
  color: var(--danger);
}
tr.unchanged {
  color: var(--muted);
}
.change {
  overflow-wrap: anywhere;
}
.after,
.key {
  margin-left: 0.3em;
}
.key {
  margin: 0 0.3em 0 0;
}
.why {
  color: var(--warn);
}
.problems code,
li code {
  font-size: 0.8rem;
  background: var(--panel2);
  padding: 0 4px;
  border-radius: 4px;
}
.draft {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px;
}
.draft summary {
  cursor: pointer;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
ul {
  margin: 4px 0;
  padding-left: 20px;
}
</style>
