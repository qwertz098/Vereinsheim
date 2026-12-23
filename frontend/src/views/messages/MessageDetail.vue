<script setup lang="ts">
// One sent message: progress of the background job (polled only while it runs, with the recipients refreshed now and
// then), every recipient with status, and for WhatsApp from one's own phone a link per recipient that opens WhatsApp
// with the text, to tick off. Coming back from WhatsApp asks whether it was sent.
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import BackLink from "../../components/BackLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import ReleaseBox from "../../components/ReleaseBox.vue";
import { useAction, vReveal } from "../../composables";
import { messagePreview } from "../../markdown";
import { isHeld } from "../../releases";
import { can } from "../../session";
import { audienceText, stateText } from "./texts";
import { look } from "../../theme";
import { jobActive, waLink, type Job, type MessageDetail, type Recipient } from "./types";

const { t, te, d } = useI18n();
const route = useRoute();
const router = useRouter();
const message = ref<MessageDetail | null>(null);
const copied = ref(0); // the recipient whose text was copied, -1: the text for everyone
const onlyOpen = ref(false);
const retrying = ref(false);
const asking = ref<Recipient | null>(null); // back from WhatsApp: asked whether it was sent
let leftFor: Recipient | null = null; // opened in WhatsApp, not back yet
const { error, busy, run } = useAction();
let timer: ReturnType<typeof setTimeout> | undefined;
let polls = 0;
let loadedAt = 0;
const STALE = 60_000; // coming back later than this, the list is loaded again (paid meanwhile, consent withdrawn)
let failures = 0;
const id = computed(() => Number(route.params.id));

const emails = computed(() => message.value?.recipients.filter((r) => r.channel === "email") ?? []);
const whatsapp = computed(() => message.value?.recipients.filter((r) => r.channel === "whatsapp") ?? []);
const byHand = computed(() => !held.value && message.value?.whatsapp_mode === "links");
const handList = computed(() => (onlyOpen.value ? whatsapp.value.filter((r) => r.status === "open" || r.status === "opened") : whatsapp.value));
const held = computed(() => isHeld(message.value?.release));
const job = computed(() => message.value?.job ?? null);
const canResume = computed(
  () =>
    !!message.value &&
    !held.value &&
    !message.value.body_cleared &&
    !jobActive(job.value) &&
    !message.value.unsure &&
    message.value.recipients.some((r) => r.status === "failed" || r.status === "pending"),
);
const openByHand = computed(() => whatsapp.value.filter((r) => r.status === "open" || r.status === "opened").length);
const etaMinutes = computed(() => {
  const s = message.value?.eta_seconds;
  return s === null || s === undefined ? null : Math.round(s / 60);
});

async function load(): Promise<void> {
  message.value = await api.get<MessageDetail>(`/messages/${id.value}`);
  loadedAt = Date.now();
  follow();
}
async function refresh(): Promise<void> {
  if (byHand.value && !busy.value && Date.now() - loadedAt > STALE) await run(load);
}

// Poll the job while it runs (only this page, only then); every third time the recipients too. A failed request is
// tried again with a growing pause instead of giving up.
function follow(delay = 1500): void {
  clearTimeout(timer);
  const current = message.value?.job;
  if (!current || !jobActive(current)) return;
  timer = setTimeout(async () => {
    try {
      polls += 1;
      const fresh = await api.get<Job>(`/jobs/${current.id}`);
      failures = 0;
      retrying.value = false;
      if (message.value) message.value.job = fresh;
      if (!jobActive(fresh) || polls % 3 === 0) await load();
      else follow();
    } catch {
      failures += 1;
      retrying.value = true;
      follow(Math.min(1500 * 2 ** failures, 30000));
    }
  }, delay);
}

function back(): void {
  // returning from WhatsApp (the tab or the app was left): ask whether the message went out
  if (document.visibilityState !== "visible") return;
  if (!leftFor) {
    if (!asking.value) void refresh();
    return;
  }
  const r = leftFor;
  leftFor = null;
  if (r.status !== "done") asking.value = r;
}

onMounted(() => {
  void run(load);
  document.addEventListener("visibilitychange", back);
  window.addEventListener("focus", back);
});
onBeforeUnmount(() => {
  clearTimeout(timer);
  document.removeEventListener("visibilitychange", back);
  window.removeEventListener("focus", back);
});

const percent = computed(() => {
  const j = job.value;
  return j && j.total ? Math.round(((j.done + j.failed) / j.total) * 100) : 0;
});

// who cannot read the texts of payment requests cannot have sent them (the server refuses the tick too)
const mayTick = computed(() => !message.value?.own_texts || can("fees"));
async function tick(r: Recipient, box: HTMLInputElement): Promise<void> {
  await mark(r, box.checked ? "done" : "open");
  box.checked = r.status === "done"; // refused: the box shows what holds
}
const mark = (r: Recipient, status: "open" | "opened" | "done") =>
  run(async () => {
    const fresh = await api.post<Recipient>(`/messages/${id.value}/recipients/${r.id}`, { status });
    Object.assign(r, fresh);
  });

function opened(r: Recipient): void {
  // the link opens WhatsApp (often leaving the page): keepalive lets the note reach the server anyway
  leftFor = r;
  asking.value = null;
  if (r.status !== "open") return;
  r.status = "opened";
  api.postKeepalive<Recipient>(`/messages/${id.value}/recipients/${r.id}`, { status: "opened" }).then(
    (fresh) => Object.assign(r, fresh),
    (err) => (error.value = err),
  );
}

async function answer(sent: boolean): Promise<void> {
  const r = asking.value;
  asking.value = null;
  if (r && sent) await mark(r, "done");
  if (!error.value) await refresh();
}

// payment requests and reminders: each recipient has their own text (only for who may see the fees)
const textOf = (r: Recipient) => (message.value?.own_texts ? r.text : (message.value?.whatsapp_text ?? ""));
const linkOf = (r: Recipient) => waLink(r.address, textOf(r), message.value?.own_texts ? r.link_text : !!message.value?.link_text);
const tooLong = computed(() => (message.value?.own_texts ? whatsapp.value.some((r) => r.text && !r.link_text) : !!message.value?.whatsapp_text && !message.value.link_text));
const reason = (r: Recipient) => (r.error && te(`messages.missing.${r.error}`) ? t(`messages.missing.${r.error}`) : r.error);

async function copy(text: string, who = -1): Promise<void> {
  let ok = true;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // no clipboard access (plain http): the older way, from a hidden field
    const area = document.createElement("textarea");
    area.value = text;
    area.readOnly = true;
    area.className = "sr-only";
    document.body.append(area);
    area.select();
    ok = document.execCommand("copy");
    area.remove();
  }
  if (!ok) return;
  copied.value = who;
  setTimeout(() => (copied.value = 0), 2000);
}

const resume = (unsure: "ask" | "resend" | "skip" = "ask") =>
  run(async () => {
    message.value = await api.post<MessageDetail>(`/messages/${id.value}/resume`, { unsure });
    follow();
  });
// It waits for a release or its grace period (releases.ts): release it, take it back, or change the text first
const approve = () =>
  run(async () => {
    message.value = await api.post<MessageDetail>(`/messages/${id.value}/approve`, { release_id: message.value?.release?.id });
    editing.value = false;
    follow();
  });
const withdraw = () =>
  run(async () => {
    message.value = await api.post<MessageDetail>(`/messages/${id.value}/withdraw`);
    editing.value = false;
  });
const editing = ref(false);
const text = reactive({ subject: "", body: "" });
function edit(): void {
  Object.assign(text, { subject: message.value?.subject ?? "", body: message.value?.body ?? "" });
  editing.value = true;
}
const fileUrl = (fileId: number) => `/api/v1/messages/${id.value}/files/${fileId}`;
function pictureSrc(n: number): string | null {
  const found = message.value?.files.find((f) => f.number === n);
  return found ? fileUrl(found.id) : null;
}
const saveText = () =>
  run(async () => {
    message.value = await api.patch<MessageDetail>(`/messages/${id.value}`, { ...text });
    editing.value = false;
  });
const cancel = () =>
  run(async () => {
    message.value = await api.post<MessageDetail>(`/messages/${id.value}/cancel`);
    follow();
  });
/** Automatic e-mails: the nightly round, or what somebody sent through their personal link. */
const by = (who: string) => who === "system" ? t("messages.detail.byItself") : who.startsWith("link:") ? t("messages.detail.byLink") : who;
const remove = () =>
  run(async () => {
    await api.del(`/messages/${id.value}`);
    await router.push({ name: "messages", params: { tab: "log" } });
  });
</script>

<template>
  <BackLink :to="{ name: 'messages', params: { tab: 'log' } }">{{ t("messages.detail.back") }}</BackLink>
  <ErrorNote :error="error" />
  <div v-if="message" class="stack">
    <h1 class="wrap">{{ message.subject || audienceText(message) }}</h1>
    <section class="card stack">
      <p class="muted wrap">
        {{ d(new Date(message.created_at), "datetime") }}<template v-if="!look.local || message.created_by === 'system'"> · {{ by(message.created_by) }}</template> · {{ t("messages.detail.audience") }}:
        {{ audienceText(message) }} · {{ t(`messages.kind.${message.kind}`) }} · {{ t(`messages.route.${message.route}`) }}
      </p>
      <ReleaseBox
        v-if="held && message.release"
        :release="message.release"
        what="message"
        :may="can('messages')"
        :question="t(message.release.way === 'both' ? 'releases.message.askBoth' : 'releases.message.ask', { n: message.total }, message.total)"
        :busy="busy || editing"
        @approve="approve"
        @withdraw="withdraw"
        @refresh="run(load)"
      />
      <div v-else-if="job">
        <p>{{ stateText(message) }}</p>
        <template v-if="jobActive(job) || job.status !== 'done'">
          <progress :value="percent" max="100" />
          <p class="muted num">
            {{ t("messages.job.progress", { done: job.done, total: job.total, failed: job.failed }) }}
            <template v-if="jobActive(job) && etaMinutes !== null"> · {{ t("messages.job.eta", { n: etaMinutes }, etaMinutes) }}</template>
          </p>
          <p v-if="retrying" class="note">{{ t("messages.job.retrying") }}</p>
        </template>
      </div>
      <p v-else>{{ stateText(message) }}</p>
      <div v-if="message.unsure && !jobActive(job)" class="note stack">
        <p>{{ t("messages.detail.unsure", { n: message.unsure }, message.unsure) }}</p>
        <div class="actions">
          <button type="button" :disabled="busy" @click="resume('skip')">{{ t("messages.detail.unsureSkip") }}</button>
          <button type="button" :disabled="busy" @click="resume('resend')">{{ t("messages.detail.unsureResend") }}</button>
        </div>
      </div>
      <p v-if="canResume && job?.elsewhere" class="note warn">{{ t("messages.detail.elsewhere") }}</p>
      <h2>{{ t("messages.detail.text") }}</h2>
      <form v-if="editing" v-reveal="message.id" class="stack" @submit.prevent="saveText">
        <label class="field"><span>{{ t("messages.subject") }}</span><input v-model="text.subject" maxlength="200" /></label>
        <MarkdownEditor v-model="text.body" :label="t('messages.body')" :preview="(x) => messagePreview(x, pictureSrc)" :picture-src="pictureSrc" :rows="8" :max="10000" />
        <p class="muted">{{ t(message.release?.way === "delay" ? "releases.message.editDelay" : "releases.message.editApproval") }}</p>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy || !text.body.trim()">{{ t("common.save") }}</button>
          <button type="button" @click="editing = false">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <p v-else-if="message.body_cleared" class="muted">{{ t("messages.detail.textCleared") }}</p>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
      <div v-else-if="message.body_html" class="prose body" v-html="message.body_html" />
      <pre v-else class="body wrap">{{ message.body }}</pre>
      <ul v-if="message.files.some((f) => !f.in_text)" class="files" :aria-label="t('messages.files.title')">
        <li v-for="f in message.files.filter((x) => !x.in_text)" :key="f.id"><a :href="fileUrl(f.id)" target="_blank" rel="noopener">{{ f.name }}</a></li>
      </ul>
      <div class="actions">
        <DeleteButton v-if="jobActive(job)" :label="t('messages.detail.cancel')" :question="t('messages.detail.confirmCancel')" :no="t('messages.detail.goOn')" tone="" :busy="busy" @confirm="cancel" />
        <button v-if="canResume" type="button" class="primary" :disabled="busy" @click="resume()">{{ t("messages.detail.resume") }}</button>
        <button v-if="message.editable && !editing && can('messages')" type="button" :disabled="busy" @click="edit">{{ t("common.edit") }}</button>
        <DeleteButton v-if="!jobActive(job) && !held" :label="t('messages.detail.delete')" :question="t('messages.detail.confirmDelete')" :busy="busy" @confirm="remove" />
      </div>
    </section>

    <section v-if="whatsapp.length" class="card stack">
      <h2>{{ byHand ? t("messages.detail.whatsappByHand") : t("messages.detail.whatsappApi") }}</h2>
      <template v-if="byHand">
        <p class="muted">{{ t("messages.detail.byHandIntro") }}</p>
        <p v-if="message.own_texts && !can('fees')" class="note">{{ t("messages.detail.ownTextsNoRight") }}</p>
        <p v-if="tooLong" class="note">{{ t(message.own_texts ? "messages.detail.noLinkOwnText" : "messages.detail.noLinkText") }}</p>
        <div class="actions spread">
          <p class="num">{{ t("messages.detail.remaining", { n: openByHand }, openByHand) }}</p>
          <label class="check"><input v-model="onlyOpen" type="checkbox" /> {{ t("messages.detail.onlyOpen") }}</label>
        </div>
        <div v-if="asking" class="note ask" role="alertdialog" :aria-label="t('messages.detail.askSent', { name: asking.name })">
          <span>{{ t("messages.detail.askSent", { name: asking.name }) }}</span>
          <div class="actions">
            <button type="button" class="primary" :disabled="busy" @click="answer(true)">{{ t("messages.detail.askYes") }}</button>
            <button type="button" @click="answer(false)">{{ t("messages.detail.askNo") }}</button>
          </div>
        </div>
        <ul class="hand">
          <li v-for="r in handList" :key="r.id" :class="{ done: r.status === 'done' || r.status === 'skipped' }">
            <label class="check">
              <input
                type="checkbox"
                :checked="r.status === 'done'"
                :disabled="r.status === 'skipped' || !mayTick"
                :aria-label="`${r.name}: ${t('messages.detail.ticked')}`"
                @change="tick(r, $event.target as HTMLInputElement)"
              />
              <span>
                {{ r.name }}
                <span v-if="r.about" class="muted">· {{ t("messages.contactOf", { names: r.about }) }}</span>
                <br />
                <span class="muted num">{{ r.address }} · {{ t(`messages.status.${r.status}`) }}<template v-if="r.error">: {{ reason(r) }}</template></span>
              </span>
            </label>
            <div v-if="textOf(r) && r.address && (r.status === 'open' || r.status === 'opened')" class="actions">
              <span class="muted" role="status">{{ copied === r.id ? t("messages.detail.copied") : "" }}</span>
              <button v-if="message.own_texts && !r.link_text" type="button" :aria-label="`${t('messages.detail.copy')}: ${r.name}`" @click="copy(r.text, r.id)">{{ t("messages.detail.copy") }}</button>
              <a class="button primary" :href="linkOf(r)" target="_blank" rel="noopener noreferrer" :aria-label="`${t('messages.detail.openWhatsapp')}: ${r.name}`" @click="opened(r)">{{ t("messages.detail.openWhatsapp") }}</a>
            </div>
            <details v-if="message.own_texts && r.text" class="own">
              <summary :aria-label="`${t('messages.detail.showText')}: ${r.name}`">{{ t("messages.detail.showText") }}</summary>
              <pre class="body wrap">{{ r.text }}</pre>
            </details>
          </li>
        </ul>
        <template v-if="message.whatsapp_text">
          <p class="muted">{{ t("messages.detail.copyHint") }}</p>
          <div class="actions">
            <button type="button" @click="copy(message.whatsapp_text)">{{ t("messages.detail.copy") }}</button>
            <span class="muted" role="status">{{ copied === -1 ? t("messages.detail.copied") : "" }}</span>
          </div>
        </template>
      </template>
      <table v-else class="list">
        <tbody>
          <tr v-for="r in whatsapp" :key="r.id">
            <td>{{ r.name }} <span v-if="r.about" class="muted">· {{ t("messages.contactOf", { names: r.about }) }}</span></td>
            <td>{{ r.address }}</td>
            <td :class="{ failed: r.status === 'failed' }">
              {{ t(`messages.status.${r.status}`) }}<template v-if="r.error">: {{ reason(r) }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="emails.length" class="card stack">
      <h2>{{ t("messages.detail.emails") }}</h2>
      <table class="list">
        <tbody>
          <tr v-for="r in emails" :key="r.id">
            <td class="wrap">{{ r.name }} <span v-if="r.about" class="muted">· {{ t("messages.contactOf", { names: r.about }) }}</span></td>
            <td class="wrap">{{ r.address }}</td>
            <td :class="{ failed: r.status === 'failed' }">
              {{ t(`messages.status.${r.status}`) }}<template v-if="r.error">: {{ reason(r) }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.body {
  font: inherit;
  margin: 0;
  padding: 10px;
  background: var(--panel2, var(--bg));
  border-radius: var(--radius);
}
progress {
  width: 100%;
  height: 10px;
}
.spread {
  justify-content: space-between;
  align-items: center;
}
.spread p {
  margin: 0;
}
.ask {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.hand {
  list-style: none;
  padding: 0;
  margin: 0;
}
.hand li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.hand li.done {
  opacity: 0.6;
}
.own {
  flex-basis: 100%;
}
.hand label {
  align-items: flex-start;
}
.hand input {
  width: 22px;
  height: 22px;
  margin-top: 2px;
}
.failed {
  color: var(--danger);
}
pre.body {
  white-space: pre-wrap;
}
.files {
  margin: 0;
  overflow-wrap: anywhere;
}
</style>
