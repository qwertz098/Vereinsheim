<script setup lang="ts">
// State of the mail server, what a sync would change (with warnings), the sync with its progress, and the log.
import { onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { jobActive, type Job } from "../messages/types";
import type { ChangeRec, MailStatus, SyncEntry } from "./types";

const { t, d } = useI18n();
const status = ref<MailStatus | null>(null);
const preview = ref<{ changes: ChangeRec[]; warnings: string[] } | null>(null);
const log = ref<SyncEntry[]>([]);
const job = ref<Job | null>(null);
const { error, busy, run } = useAction();
let timer: ReturnType<typeof setTimeout> | undefined;

async function load(): Promise<void> {
  [status.value, log.value] = await Promise.all([
    api.get<MailStatus>("/mail/status"),
    api.get<{ items: SyncEntry[] }>("/mail/sync/log").then((r) => r.items),
  ]);
  if (["ready", "rights_old"].includes(status.value.server)) preview.value = await api.get("/mail/sync/preview");
}

onMounted(() => run(load));
onBeforeUnmount(() => clearTimeout(timer));

function follow(): void {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!job.value) return;
    try {
      job.value = await api.get<Job>(`/jobs/${job.value.id}`);
    } catch {
      // try again at the next turn
    }
    if (jobActive(job.value)) follow();
    else await run(load);
  }, 800);
}

const syncNow = () =>
  run(async () => {
    job.value = await api.post<Job>("/mail/sync");
    follow();
  });

const setup = () => run(async () => {
  await api.post("/mail/setup");
  await load();
});

const when = (iso: string) => (iso ? d(new Date(iso), "datetime") : t("mail.overview.never"));
const line = (c: ChangeRec) => `${t(`mail.action.${c.action}`)} · ${t(`mail.area.${c.area}`)}`;
</script>

<template>
  <ErrorNote :error="error" />
  <section v-if="status" class="card stack">
    <h2>{{ t("mail.overview.server") }}</h2>
    <p :class="['note', status.server === 'ready' ? 'ok' : 'error']" role="status">{{ status.server_text }}</p>
    <p v-if="status.version_warning" class="note error">{{ status.version_warning }}</p>
    <div v-if="status.server === 'setup'" class="stack">
      <p class="muted">{{ t("mail.overview.setupText") }}</p>
      <button type="button" class="primary" :disabled="busy" @click="setup">{{ t("mail.overview.setup") }}</button>
    </div>
    <p v-if="status.server === 'ready' && !status.own_account" class="note">
      {{ t("mail.overview.ownAccountHint") }}
      <RouterLink :to="{ name: 'mail', params: { tab: 'settings' } }">{{ t("mail.tabs.settings") }}</RouterLink>
    </p>
    <dl class="facts">
      <dt>{{ t("mail.tabs.addresses") }}</dt>
      <dd class="num">{{ status.addresses }}</dd>
      <dt>{{ t("mail.tabs.lists") }}</dt>
      <dd class="num">{{ status.lists }}</dd>
      <dt>{{ t("mail.tabs.mailboxes") }}</dt>
      <dd class="num">{{ status.mailboxes }}</dd>
      <dt>{{ t("mail.overview.lastSync") }}</dt>
      <dd>
        {{ when(status.last_sync_at) }}
        <span v-if="status.last_sync_ok === false" class="bad">· {{ t("mail.overview.failed") }}</span>
      </dd>
    </dl>
    <p v-if="status.failures" class="note error">{{ t("mail.overview.backoff", status.failures) }}</p>
    <p v-if="status.pending_changes" class="note">{{ t("mail.overview.pending") }}</p>
    <p class="muted small">{{ t("mail.overview.version", [status.stalwart_version]) }}<template v-if="status.server_version"> · {{ t("mail.overview.serverVersion", [status.server_version]) }}</template></p>
    <div v-if="job && jobActive(job)" class="progress" role="status">
      <progress :max="job.total || 1" :value="job.done + job.failed" />
      <span class="muted">{{ t("mail.overview.syncing", [job.done + job.failed, job.total]) }}</span>
    </div>
    <p v-else-if="job && job.error" class="note error">{{ job.error }}</p>
    <div class="actions">
      <button type="button" class="primary" :disabled="busy || !status.configured || (!!job && jobActive(job))" @click="syncNow">{{ t("mail.overview.sync") }}</button>
    </div>
  </section>

  <section v-if="preview" class="card stack">
    <h2>{{ t("mail.overview.previewTitle") }}</h2>
    <p v-for="(w, i) in preview.warnings" :key="`w${i}`" class="note">{{ w }}</p>
    <p v-if="!preview.changes.length" class="muted">{{ t("mail.overview.nothing") }}</p>
    <ul v-else>
      <li v-for="(c, i) in preview.changes" :key="i">
        {{ line(c) }} <code>{{ c.name }}</code><span v-if="c.detail" class="muted"> ({{ c.detail }})</span>
      </li>
    </ul>
  </section>

  <section class="card stack">
    <h2>{{ t("mail.overview.log") }}</h2>
    <p v-if="!log.length" class="muted">{{ t("mail.overview.noLog") }}</p>
    <details v-for="(e, i) in log" :key="i">
      <summary>
        {{ when(e.at) }}<template v-if="e.repeats > 1"> – {{ when(e.until) }} ({{ t("mail.overview.times", [e.repeats]) }})</template>
        · <span :class="e.ok ? '' : 'bad'">{{ e.ok ? t("mail.overview.ok") : t("mail.overview.failed") }}</span>
        · {{ t("mail.overview.changeCount", e.changes.length) }}
        <span class="muted">· {{ e.actor.startsWith("system:") ? t("mail.overview.auto") : e.actor }}</span>
      </summary>
      <p v-if="e.error" class="note error">{{ e.error }}</p>
      <ul>
        <li v-for="(c, j) in e.changes" :key="j">{{ line(c) }} <code>{{ c.name }}</code></li>
        <li v-for="(f, j) in e.failed" :key="`f${j}`" class="bad">
          {{ line(f) }} <code>{{ f.name }}</code>: {{ f.error }}
        </li>
      </ul>
    </details>
  </section>
</template>

<style scoped>
.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 4px 16px;
  margin: 0;
}
.facts dt {
  color: var(--muted);
}
.facts dd {
  margin: 0;
}
.bad {
  color: var(--danger);
}
.small {
  font-size: 0.85rem;
}
code {
  word-break: break-all;
}
.progress {
  display: flex;
  align-items: center;
  gap: 10px;
}
.progress progress {
  flex: 1;
}
section + section {
  margin-top: 12px;
}
</style>
