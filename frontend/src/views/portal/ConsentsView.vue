<script setup lang="ts">
// Consent texts (versioned), the overview of what is missing, and confirmation links for members.
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay } from "../../dates";
import { LOCALES } from "../../i18n";
import { can } from "../../session";
import { look, publicBase } from "../../theme";

interface Text {
  id: number;
  topic: string;
  version: number;
  required: boolean;
  editorial: boolean;
  retired: boolean;
  ask_members: boolean;
  content: Record<string, { title: string; body: string }>;
  created_at: string;
}
interface Missing {
  member_id: number;
  first_name: string;
  last_name: string;
  email: string;
  mail_to: string; // where a request by e-mail goes: the member, or a minor's guardian; "" nowhere
  topics: string[];
  declined: string[];
}
interface Overview {
  texts: Text[];
  members: number;
  complete: number;
  missing: Missing[];
  mail_ready: boolean;
  mail_auto: boolean;
}

const { t, locale } = useI18n();
const overview = ref<Overview | null>(null);
const texts = ref<Text[]>([]);
const versions = ref<{ topic: string; items: Text[] } | null>(null);
const editing = ref<{ topic: string | null; fresh: boolean; required: boolean; editorial: boolean; content: Record<string, { title: string; body: string }> } | null>(null);
const templates = ref<Text[]>([]);
// Templates whose topic the club has not published yet.
const offered = computed(() => templates.value.filter((x) => !texts.value.some((y) => y.topic === x.topic)));
const made = ref<{ name: string; url: string; until: string }[]>([]);
const copied = ref("");
const chosen = reactive(new Set<number>());
const { error, busy, run } = useAction();
const titleOf = (text: Text) => (text.content[locale.value] ?? Object.values(text.content)[0])?.title ?? text.topic;
// The overview names topics by their keys; the board reads titles.
const titles = computed(() => new Map(texts.value.map((x) => [x.topic, titleOf(x)])));
const named = (topics: string[]) => topics.map((x) => titles.value.get(x) ?? x).join(", ");

async function load(): Promise<void> {
  const [o, all, tpl] = await Promise.all([
    api.get<Overview>("/consents/overview"),
    api.get<{ items: Text[] }>("/consents/texts"),
    api.get<{ items: Text[] }>("/consents/templates"),
  ]);
  overview.value = o;
  texts.value = all.items;
  templates.value = tpl.items;
}

/** Edit a new version of `text`, a new text from a template (`fresh`), or a new text (null). */
function edit(text: Text | null, fresh = false): void {
  asking.value = false;
  const content = Object.fromEntries(Object.keys(LOCALES).map((l) => [l, { title: text?.content[l]?.title ?? "", body: text?.content[l]?.body ?? "" }]));
  editing.value = { topic: text?.topic ?? null, fresh: fresh || !text, required: text?.required ?? false, editorial: false, content };
}

const asking = ref(false); // publishing is asked once more
const publishQuestion = computed(() =>
  t(editing.value?.fresh ? "consents.confirmPublishNew" : editing.value?.editorial ? "consents.confirmEditorial" : "consents.confirmPublish")
  + (overview.value?.mail_auto && !editing.value?.editorial ? ` ${t("consents.confirmPublishMail")}` : ""),
);
const publish = () =>
  run(async () => {
    const e = editing.value;
    if (!e) return;
    asking.value = false;
    const content = Object.fromEntries(Object.entries(e.content).filter(([, w]) => w.title.trim()));
    await api.post("/consents/texts", { ...(e.topic ? { topic: e.topic } : {}), required: e.required, editorial: e.editorial, content });
    editing.value = null;
    await load();
  });

const retire = (text: Text, retired: boolean) =>
  run(async () => {
    await api.post(`/consents/texts/${text.topic}/retire`, { retired });
    await load();
  });

const showVersions = (text: Text) =>
  run(async () => {
    versions.value = { topic: text.topic, items: (await api.get<{ items: Text[] }>(`/consents/texts/${text.topic}/versions`)).items };
  });

const makeLinks = () =>
  run(async () => {
    const res = await api.post<{ items: { member_id: number; name: string; path: string; expires_at: string | null }[] }>("/consents/links", { member_ids: [...chosen] });
    const base = publicBase();
    made.value = res.items.map((i) => ({ name: i.name, url: `${base}${i.path}`, until: i.expires_at?.slice(0, 10) ?? "" }));
    chosen.clear();
  });

// Requests by e-mail: the server makes each link when the e-mail goes out.
const mailable = computed(() => overview.value?.missing.filter((m) => chosen.has(m.member_id) && m.mail_to).length ?? 0);
const sent = ref<{ sent: number; waiting: number; skipped: string[] } | null>(null);
const sendRequests = () =>
  run(async () => {
    sent.value = null;
    sent.value = await api.post<{ sent: number; waiting: number; skipped: string[] }>("/consents/requests", { member_ids: [...chosen] });
    chosen.clear();
  });

async function copy(text: string): Promise<void> {
  await navigator.clipboard.writeText(text);
  copied.value = text;
}

/** The text to send with a member's link (Settings › Texts: the club's own or the default), link put in. */
async function copyInvite(l: { name: string; url: string; until: string }): Promise<void> {
  const out = await run(() => api.post<{ text: string }>("/club/texts/invite", {
    code: "own_invite_consent", link: l.url, first_name: l.name.split(" ")[0],
    valid_until: l.until,
  }));
  if (!out) return;
  try {
    await navigator.clipboard.writeText(out.text);
    copied.value = `text:${l.url}`;
  } catch {
    copied.value = ""; // no clipboard (insecure context): the link can still be copied by hand
  }
}

function toggleAll(on: boolean): void {
  chosen.clear();
  if (on) overview.value?.missing.forEach((m) => chosen.add(m.member_id));
}

onMounted(() => run(load));
</script>

<template>
  <h1>{{ t("nav.consents") }}</h1>
  <ErrorNote :error="error" />
  <div v-if="overview" class="stack">
    <section class="card stack">
      <h2>{{ t("consents.texts") }}</h2>
      <p class="muted">{{ t("consents.textsIntro") }}</p>
      <ul class="texts">
        <li v-for="text in texts" :key="text.id" :class="{ retired: text.retired }">
          <strong>{{ titleOf(text) }}</strong>
          <span class="muted grow">
            {{ t("consents.version", [text.version]) }}<template v-if="text.required"> · {{ t("consents.required") }}</template>
            <template v-if="text.retired"> · {{ t("consents.retired") }}</template>
          </span>
          <button type="button" @click="showVersions(text)">{{ t("consents.versions") }}</button>
          <!-- the terms of use are published and taken off under Settings › Terms (board) -->
          <RouterLink v-if="text.topic === 'terms' && can('club') && !look.local" class="button" :to="{ name: 'settings', params: { tab: 'terms' } }">{{ t("consents.termsSettings") }}</RouterLink>
          <template v-else-if="text.topic !== 'terms'">
            <button v-if="!text.retired" type="button" @click="edit(text)">{{ t("consents.newVersion") }}</button>
            <button v-if="text.retired" type="button" @click="retire(text, false)">{{ t("consents.askAgain") }}</button>
            <DeleteButton v-else :label="t('consents.retire')" :question="t('consents.confirmRetire', [titleOf(text)])" :busy="busy" @confirm="retire(text, true)" />
          </template>
        </li>
      </ul>
      <div class="actions"><button type="button" @click="edit(null)">{{ t("consents.addText") }}</button></div>
      <div v-if="offered.length" class="stack">
        <h3>{{ t("consents.templates") }}</h3>
        <p class="muted">{{ t("consents.templatesHint") }}</p>
        <ul class="texts">
          <li v-for="tpl in offered" :key="tpl.topic">
            <span class="grow">{{ titleOf(tpl) }}</span>
            <button type="button" @click="edit(tpl, true)">{{ t("consents.useTemplate") }}</button>
          </li>
        </ul>
      </div>
      <div v-if="versions" v-reveal="versions" class="stack versions">
        <div class="actions">
          <h3>{{ titles.get(versions.topic) }}: {{ t("consents.versions") }}</h3>
          <button type="button" @click="versions = null">{{ t("common.close") }}</button>
        </div>
        <details v-for="v in versions.items" :key="v.id">
          <summary>
            {{ t("consents.version", [v.version]) }} · {{ formatDay(v.created_at.slice(0, 10), locale) }}<template v-if="v.editorial"> · {{ t("consents.editorial") }}</template><template v-if="v.topic === 'terms'"> · {{ v.ask_members ? t("consents.askedAll") : t("consents.askedNew") }}</template>
          </summary>
          <div v-for="(w, lang) in v.content" :key="lang" class="body"><strong>{{ w.title }}</strong> ({{ lang }})<br />{{ w.body }}</div>
        </details>
      </div>
      <form v-if="editing" v-reveal="editing" class="stack" @submit.prevent="asking = true">
        <label class="check"><input v-model="editing.required" type="checkbox" /> {{ t("consents.requiredHint") }}</label>
        <label v-if="!editing.fresh" class="check"><input v-model="editing.editorial" type="checkbox" /> {{ t("consents.editorialHint") }}</label>
        <div v-for="(w, lang) in editing.content" :key="lang" class="stack">
          <label class="field"><span>{{ t("consents.title") }} ({{ LOCALES[lang as keyof typeof LOCALES] }})</span><input v-model="w.title" maxlength="200" /></label>
          <label class="field"><span>{{ t("consents.body") }} ({{ LOCALES[lang as keyof typeof LOCALES] }})</span><textarea v-model="w.body" rows="6" maxlength="20000" /></label>
        </div>
        <ConfirmBox v-if="asking" :text="publishQuestion" :yes="t('consents.publish')" :busy="busy" @yes="publish" @no="asking = false" />
        <div v-else class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("consents.publish") }}</button>
          <button type="button" @click="editing = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
    </section>

    <section class="card stack">
      <h2>{{ t("consents.missingTitle") }}</h2>
      <p>{{ t("consents.summary", [overview.complete, overview.members]) }}</p>
      <template v-if="overview.missing.length">
        <label v-if="!look.local" class="check"><input type="checkbox" :checked="chosen.size === overview.missing.length" @change="toggleAll(($event.target as HTMLInputElement).checked)" /> {{ t("consents.all") }}</label>
        <table class="list">
          <tbody>
            <tr v-for="m in overview.missing" :key="m.member_id">
              <td v-if="!look.local"><input type="checkbox" :checked="chosen.has(m.member_id)" :aria-label="`${m.first_name} ${m.last_name}`" @change="chosen.has(m.member_id) ? chosen.delete(m.member_id) : chosen.add(m.member_id)" /></td>
              <td class="name"><RouterLink :to="{ name: 'member', params: { id: m.member_id } }">{{ m.last_name }}, {{ m.first_name }}</RouterLink></td>
              <td>
                <span v-if="m.topics.length">{{ t("consents.open") }}: {{ named(m.topics) }}</span>
                <span v-if="m.declined.length" class="muted"> {{ t("consents.declined") }}: {{ named(m.declined) }}</span>
              </td>
              <td class="muted">{{ m.mail_to || m.email || t("consents.noEmail") }}</td>
            </tr>
          </tbody>
        </table>
        <template v-if="!look.local">
          <div class="actions">
            <DeleteButton v-if="overview.mail_ready" tone="primary" :label="t('consents.sendRequests', [mailable])" :question="t('consents.sendRequestsAsk', mailable)" :yes="t('consents.sendRequestsYes')" :busy="busy || !mailable" @confirm="sendRequests" />
            <button :class="{ primary: !overview.mail_ready }" type="button" :disabled="!chosen.size || busy" @click="makeLinks">{{ t("consents.makeLinks", [chosen.size]) }}</button>
          </div>
          <p class="muted">{{ t(overview.mail_ready ? "consents.requestsHint" : "consents.linksHint") }}</p>
        </template>
      </template>
      <p v-if="sent" class="note ok" role="status">
        <template v-if="sent.sent">{{ t("consents.requestsSent", sent.sent) }}</template>
        <template v-if="sent.waiting"> {{ t("consents.requestsWaiting", { n: sent.waiting }, sent.waiting) }}</template>
        <template v-if="sent.skipped.length"> {{ t("consents.requestsSkipped", [sent.skipped.join(", ")]) }}</template>
      </p>
      <div v-if="made.length" class="note ok stack">
        <p>{{ t("consents.linksMade") }}</p>
        <div v-for="l in made" :key="l.url" class="made">
          <strong>{{ l.name }}</strong>
          <code>{{ l.url }}</code>
          <button type="button" @click="copy(l.url)">{{ copied === l.url ? t("portal.copied") : t("portal.copy") }}</button>
          <button type="button" @click="copyInvite(l)">{{ copied === `text:${l.url}` ? t("portal.copied") : t("portal.copyInvite") }}</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.texts {
  list-style: none;
  padding: 0;
  margin: 0;
}
.texts li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.texts li.retired strong {
  color: var(--muted);
}
.grow {
  flex: 1;
}
.name {
  white-space: nowrap;
}
@media (max-width: 719px) {
  /* the title and its version on lines of their own, the buttons together below */
  .texts li {
    gap: 4px 8px;
  }
  .texts li > :is(strong, .grow) {
    flex: 1 1 100%;
  }
  .texts li > :is(button, .button) {
    padding: 0 10px;
  }
  .name {
    white-space: normal;
  }
}
.versions h3 {
  margin: 0;
  flex: 1;
  font-size: 1rem;
}
.body {
  white-space: pre-wrap;
  margin: 6px 0 0;
}
.made {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.made code {
  word-break: break-all;
  user-select: all;
  flex: 1;
}
</style>
