<script setup lang="ts">
// Settings › Backup (backend app/backup.py). Only for accounts with the backup role; the server checks every call.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, tellChanged } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { look } from "../../theme";

interface Result {
  at: string;
  ok: boolean;
  code: string;
  text: string;
}
interface Backup {
  name: string;
  created_at: string;
  day: string;
  size: number;
  kind: "nightly" | "manual" | "before-restore" | "copied";
  keep: boolean;
  key_set_at: string;
  earlier_key: boolean;
  encrypted: boolean;
  schema_version: number;
  test: Result | null;
}
interface Job {
  kind: string;
  running: boolean;
  started_at: string;
  finished_at: string;
  phase: string;
  done: number;
  total: number;
  download: string;
  result: Result | null;
}
interface Settings {
  has_key: boolean;
  key_set_at: string;
  nightly: boolean;
  hour: number;
  keep_daily: number;
  keep_monthly: number;
  folder: string;
  folder_ok: boolean;
  repo_url: string;
  repo_branch: string;
  repo_auth: "ssh" | "https";
  repo_user: string;
  has_token: boolean;
  ssh_public: string;
  repo_nightly: boolean;
}
interface Overview {
  settings: Settings;
  mail_note: string;
  backups: Backup[];
  last_backup: Result | null;
  last_repo: Result | null;
  last_good_at: string | null;
  job: Job;
  free_bytes: number | null;
}
interface FileState {
  encrypted: boolean;
  waiting: number; // files that still lie the other way
}
type DownloadKind = "encrypted" | "plain" | "export" | "documents";

const { t, d, locale } = useI18n();
const { error, busy, run } = useAction();
const view = ref<Overview | null>(null);
const job = ref<Job | null>(null);
const key = reactive({ passphrase: "", repeat: "", open: false });
const generated = ref("");
const mismatch = ref(false);
const schedule = reactive({ nightly: true, hour: 2, keep_daily: 14, keep_monthly: 12 });
const repo = reactive({ repo_url: "", repo_branch: "", repo_user: "", repo_token: "", repo_nightly: true });
const repoTest = ref<{ ok: boolean; text: string; host_keys: string[] } | null>(null);
const files = ref<FileState | null>(null);
const keepEncrypted = ref(true);
const plainUnderstood = ref(false);
const ready = ref<string | null>(null);
// a small form under one row of the list: test with an earlier key, or restore
const rowForm = ref<{ name: string; action: "test" | "restore" } | null>(null);
const rowInput = reactive({ confirm: "", passphrase: "" });
const rowFirst = ref<HTMLInputElement[]>([]);
let timer: ReturnType<typeof setTimeout> | undefined;
let filesTimer: ReturnType<typeof setTimeout> | undefined;
let left = false; // the page: an answer that comes later starts no timer

const hours = Array.from({ length: 24 }, (_, h) => h);
// the way of access follows the address (backend backupgit.url_kind)
const repoKind = computed(() =>
  repo.repo_url.startsWith("https://")
    ? "https"
    : repo.repo_url.startsWith("ssh://") || /^[\w.-]+@[\w.-]+:[^/]/.test(repo.repo_url)
      ? "ssh"
      : "",
);
const needsForce = computed(() => ["repo_foreign_head", "repo_shrinks"].includes(view.value?.last_repo?.code ?? ""));

function size(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i++;
  }
  return `${new Intl.NumberFormat(locale.value, { maximumFractionDigits: i ? 1 : 0 }).format(value)} ${units[i]}`;
}

const percent = computed(() => {
  const j = job.value;
  return j && j.total ? Math.min(100, Math.round((j.done / j.total) * 100)) : null;
});

// What the last job said, beside the buttons. "No key yet" of a night before is over once a key is set.
const jobNote = computed(() => {
  const r = job.value?.result;
  return r && !(r.code === "backup_no_key" && view.value?.settings.has_key) ? r : null;
});

async function load(): Promise<void> {
  const v = await api.get<Overview>("/backup");
  view.value = v;
  job.value = v.job;
  Object.assign(schedule, { nightly: v.settings.nightly, hour: v.settings.hour, keep_daily: v.settings.keep_daily, keep_monthly: v.settings.keep_monthly });
  Object.assign(repo, {
    repo_url: v.settings.repo_url,
    repo_branch: v.settings.repo_branch,
    repo_user: v.settings.repo_user,
    repo_token: "",
    repo_nightly: v.settings.repo_nightly,
  });
  if (v.job.running) poll();
}

const plainHint = computed(() => {
  if (look.local) return "backup.local.plainHint";
  return files.value?.encrypted === false ? "backup.now.plainHintOpen" : "backup.now.plainHint";
});

async function loadFiles(): Promise<void> {
  const chosen = files.value !== null && keepEncrypted.value !== files.value.encrypted; // not saved yet: keep it
  files.value = await api.get<FileState>("/backup/file-encryption");
  if (!chosen) keepEncrypted.value = files.value.encrypted;
  watchFiles(files.value.waiting);
}

const saveFiles = () =>
  run(async () => {
    files.value = await api.put<FileState>("/backup/file-encryption", { encrypted: keepEncrypted.value });
    watchFiles(files.value.waiting);
  });

/** Follow the files being turned over while their number falls; what cannot be turned over now waits for the next hour. */
function watchFiles(before: number, idle = 0): void {
  clearTimeout(filesTimer);
  if (left || !before || idle > 10) return;
  filesTimer = setTimeout(async () => {
    try {
      files.value = await api.get<FileState>("/backup/file-encryption");
    } catch (err) {
      error.value = err;
      return;
    }
    watchFiles(files.value.waiting, files.value.waiting < before ? 0 : idle + 1);
  }, 1000);
}

/** Ask for the job's progress every second while it runs; reload the list when it ends. */
function poll(): void {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      job.value = await api.get<Job>("/backup/status");
    } catch (err) {
      error.value = err;
      return;
    }
    if (job.value.running) poll();
    else await finished(job.value);
  }, 1000);
}

async function finished(j: Job): Promise<void> {
  if (j.kind === "download" && j.download) {
    ready.value = j.download;
    fetchDownload();
  }
  await run(load);
  if (!look.local) await run(loadFiles); // a restore brings files that are to be turned over
  tellChanged("/backup/run");
}

function started(j: Job | undefined): void {
  if (!j) return;
  job.value = j;
  if (j.running) poll();
}

/** The prepared file, fetched once by the browser (a link click, so the browser saves it). */
function fetchDownload(): void {
  if (!ready.value) return;
  const a = document.createElement("a");
  a.href = `/api/v1/backup/downloads/${encodeURIComponent(ready.value)}`;
  a.download = "";
  document.body.append(a);
  a.click();
  a.remove();
  ready.value = null;
}

async function setKey(generate: boolean): Promise<void> {
  mismatch.value = !generate && key.passphrase !== key.repeat;
  if (mismatch.value) return;
  const r = await run(() => api.post<{ passphrase: string }>("/backup/key", generate ? {} : { passphrase: key.passphrase }));
  if (!r) return;
  generated.value = r.passphrase;
  Object.assign(key, { passphrase: "", repeat: "", open: false });
  await run(load);
}

const backupNow = () => run(async () => started(await api.post<Job>("/backup/run", { push: true })));
const prepare = (kind: DownloadKind) =>
  run(async () => {
    ready.value = null;
    started(await api.post<Job>("/backup/downloads", { kind, understood: kind !== "encrypted" && plainUnderstood.value }));
  });
const saveSchedule = () => run(async () => { await api.patch("/backup/settings", { ...schedule }); await load(); });

async function saveRepo(): Promise<void> {
  const body: Record<string, unknown> = { ...repo };
  if (!repo.repo_token) delete body.repo_token; // empty: keep the stored token
  if (!repo.repo_url) delete body.repo_branch;
  await run(async () => { await api.patch("/backup/settings", body); await load(); });
}
const forgetToken = () => run(async () => { await api.patch("/backup/settings", { repo_token: "" }); await load(); });
const makeSshKey = () =>
  run(async () => {
    await api.post("/backup/ssh-key");
    await load();
  });
const testRepo = () => run(async () => { repoTest.value = await api.post("/backup/repo/test"); });
const pushNow = (force = false) =>
  run(async () => {
    started(await api.post<Job>("/backup/repo/push", { force }));
  });
const keep = (b: Backup) => run(async () => { await api.patch(`/backup/files/${encodeURIComponent(b.name)}`, { keep: !b.keep }); await load(); });
const remove = (b: Backup) =>
  run(async () => {
    await api.del(`/backup/files/${encodeURIComponent(b.name)}`);
    await load();
  });

async function openRow(b: Backup, action: "test" | "restore"): Promise<void> {
  rowForm.value = { name: b.name, action };
  Object.assign(rowInput, { confirm: "", passphrase: "" });
  await nextTick();
  rowFirst.value[0]?.focus();
}

const submitRow = (b: Backup, action: "test" | "restore") =>
  run(async () => {
    const body: Record<string, string> = {};
    if (rowInput.passphrase && rowForm.value?.name === b.name) body.passphrase = rowInput.passphrase;
    if (action === "restore") body.confirm = rowInput.confirm;
    started(await api.post<Job>(`/backup/files/${encodeURIComponent(b.name)}/${action}`, body));
    rowForm.value = null;
  });

function testBackup(b: Backup): void {
  if (b.earlier_key) void openRow(b, "test");
  else void submitRow(b, "test");
}

// the public demo makes, restores and hands out no backups (the server refuses): no buttons that only fail
onMounted(() => {
  if (look.demo) return;
  void run(async () => {
    await load();
    if (!look.local) await loadFiles();
  });
});
onBeforeUnmount(() => {
  left = true;
  clearTimeout(timer);
  clearTimeout(filesTimer);
});
</script>

<template>
  <section v-if="look.demo" class="card stack">
    <h2>{{ t("backup.demo.title") }}</h2>
    <p class="note" role="status">{{ t("backup.demo.text") }}</p>
  </section>
  <div v-else class="stack">
    <ErrorNote :error="error" />

    <!-- the key comes first: without it there is no encrypted backup -->
    <section class="card stack">
      <h2>{{ t("backup.key.title") }}</h2>
      <p v-if="view && !view.settings.has_key" class="note warn" role="alert">{{ t("backup.key.missing") }}</p>
      <p v-else-if="view" class="muted">{{ t("backup.key.setAt", [d(new Date(view.settings.key_set_at), "datetime")]) }}</p>
      <div v-if="generated" class="note ok stack">
        <p>{{ t("backup.key.generated") }}</p>
        <code class="secret">{{ generated }}</code>
        <div><button type="button" @click="generated = ''">{{ t("backup.key.written") }}</button></div>
      </div>
      <p class="muted">{{ t(look.local ? "backup.local.where" : "backup.key.where") }}</p>
      <form v-if="key.open || (view && !view.settings.has_key)" class="stack" @submit.prevent="setKey(false)">
        <p v-if="view?.settings.has_key" class="note warn">{{ t("backup.key.changeWarning") }}</p>
        <div class="fields">
          <label class="field">
            <span>{{ t("backup.key.passphrase") }}</span>
            <input v-model="key.passphrase" type="password" autocomplete="new-password" minlength="12" />
          </label>
          <label class="field">
            <span>{{ t("common.repeatPassword") }}</span>
            <input v-model="key.repeat" type="password" autocomplete="new-password" />
          </label>
        </div>
        <p v-if="mismatch" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy || key.passphrase.length < 12">{{ t("backup.key.set") }}</button>
          <button type="button" :disabled="busy" @click="setKey(true)">{{ t("backup.key.generate") }}</button>
          <button v-if="key.open" type="button" @click="key.open = false">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <div v-else class="actions"><button type="button" @click="key.open = true">{{ t("backup.key.change") }}</button></div>
    </section>

    <section v-if="view" class="card stack">
      <h2>{{ t("backup.now.title") }}</h2>
      <p v-if="!view.settings.folder_ok" class="note error" role="alert">{{ t("backup.list.folderMissing", [view.settings.folder]) }}</p>
      <p class="muted">{{ t(look.local ? "backup.local.make" : "backup.now.intro") }}</p>
      <p v-if="view.mail_note" class="note warn">{{ view.mail_note }}</p>
      <div class="actions">
        <button class="primary" type="button" :disabled="busy || job?.running || !view.settings.has_key || !view.settings.folder_ok" @click="backupNow">
          {{ t("backup.now.run") }}
        </button>
        <button type="button" :disabled="busy || job?.running || !view.settings.has_key" @click="prepare('encrypted')">
          {{ t("backup.now.downloadEncrypted") }}
        </button>
      </div>
      <div v-if="job?.running" class="progress" role="status">
        <span>{{ t(`backup.phase.${job.phase || "start"}`) }}<template v-if="percent !== null"> · {{ percent }} %</template></span>
        <progress :value="percent ?? undefined" max="100" />
      </div>
      <p v-else-if="jobNote" class="note" :class="jobNote.ok ? 'ok' : 'error'" role="status">{{ jobNote.text }}</p>
      <p v-if="ready" class="note ok">
        {{ t("backup.now.ready") }} <button type="button" class="link" @click="fetchDownload">{{ t("backup.list.download") }}</button>
      </p>

      <details class="plain">
        <summary>{{ t("backup.now.plainTitle") }}</summary>
        <div class="stack">
          <p class="note warn">{{ t("backup.now.plainWarning") }}</p>
          <label class="check"><input v-model="plainUnderstood" type="checkbox" data-not-saved /> {{ t("backup.now.understood") }}</label>
          <div class="actions">
            <button type="button" :disabled="!plainUnderstood || busy || job?.running" @click="prepare('documents')">{{ t("backup.now.documents") }}</button>
            <button type="button" :disabled="!plainUnderstood || busy || job?.running" @click="prepare('export')">{{ t("backup.now.export") }}</button>
            <button type="button" :disabled="!plainUnderstood || busy || job?.running" @click="prepare('plain')">{{ t("backup.now.plain") }}</button>
          </div>
          <ul class="muted hints">
            <li>{{ t("backup.now.documentsHint") }}</li>
            <li>{{ t("backup.now.exportHint") }}</li>
            <li>{{ t(plainHint) }}</li>
          </ul>
        </div>
      </details>
    </section>

    <section v-if="view" class="card stack">
      <h2>{{ t(look.local ? "backup.local.list" : "backup.list.title") }}</h2>
      <p class="muted">
        {{ t("backup.list.folder", [view.settings.folder]) }}
        <template v-if="view.free_bytes !== null"> · {{ t("backup.list.free", [size(view.free_bytes)]) }}</template>
      </p>
      <p v-if="view.last_backup" class="note" :class="view.last_backup.ok ? 'ok' : 'error'">
        {{ t("backup.list.last", [d(new Date(view.last_backup.at), "datetime")]) }} {{ view.last_backup.text }}
      </p>
      <p v-if="!view.backups.length" class="muted">{{ t("backup.list.none") }}</p>
      <table v-else class="list">
        <thead>
          <tr>
            <th>{{ t("backup.list.made") }}</th>
            <th>{{ t("backup.list.kind") }}</th>
            <th>{{ t("backup.list.size") }}</th>
            <th>{{ t("backup.list.test") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <template v-for="b in view.backups" :key="b.name">
            <tr>
              <td :data-label="t('backup.list.made')">
                {{ d(new Date(b.created_at), "datetime") }}
                <span v-if="b.keep" class="tag">{{ t("backup.list.kept") }}</span>
                <span v-if="b.earlier_key" class="tag">{{ t("backup.list.earlierKey") }}</span>
                <span v-if="!b.encrypted" class="tag bad-tag">{{ t("backup.list.notEncrypted") }}</span>
                <div class="muted small">{{ b.name }}</div>
              </td>
              <td :data-label="t('backup.list.kind')">{{ t(`backup.kind.${b.kind}`) }}</td>
              <td :data-label="t('backup.list.size')" class="num">{{ size(b.size) }}</td>
              <td :data-label="t('backup.list.test')">
                <span v-if="!b.test" class="muted">–</span>
                <span v-else :class="b.test.ok ? 'ok' : 'bad'" :title="b.test.text">{{ b.test.ok ? t("backup.list.passed") : b.test.text }}</span>
              </td>
              <td>
                <div class="row-actions">
                  <a class="button" :href="`/api/v1/backup/files/${encodeURIComponent(b.name)}`" download>{{ t("backup.list.download") }}</a>
                  <template v-if="b.encrypted">
                    <button type="button" :disabled="busy || job?.running" @click="testBackup(b)">{{ t("backup.list.testNow") }}</button>
                    <button type="button" class="danger" :disabled="job?.running" @click="openRow(b, 'restore')">{{ t("backup.list.restore") }}</button>
                  </template>
                  <button type="button" @click="keep(b)">{{ b.keep ? t("backup.list.unkeep") : t("backup.list.keep") }}</button>
                  <DeleteButton :label="t('common.delete')" :question="t('backup.list.confirmDelete', [b.name])" :busy="busy || job?.running" @confirm="remove(b)" />
                </div>
              </td>
            </tr>
            <tr v-if="rowForm?.name === b.name" class="row-form">
              <td colspan="5">
                <form class="stack" :class="{ restore: rowForm.action === 'restore' }" @submit.prevent="submitRow(b, rowForm.action)">
                  <template v-if="rowForm.action === 'restore'">
                    <h3>{{ t("backup.restore.title", [d(new Date(b.created_at), "datetime")]) }}</h3>
                    <p class="note warn">{{ t("backup.restore.warning") }}</p>
                  </template>
                  <div class="fields">
                    <label v-if="rowForm.action === 'restore'" class="field">
                      <span>{{ t("backup.restore.confirm", [formatDay(b.day, locale)]) }}</span>
                      <input ref="rowFirst" v-model="rowInput.confirm" type="date" required />
                    </label>
                    <label class="field">
                      <span>{{ t("backup.restore.oldKey") }}</span>
                      <input v-if="rowForm.action === 'test'" ref="rowFirst" v-model="rowInput.passphrase" type="password" autocomplete="off" />
                      <input v-else v-model="rowInput.passphrase" type="password" autocomplete="off" />
                    </label>
                  </div>
                  <div class="actions">
                    <button v-if="rowForm.action === 'restore'" class="primary danger-fill" type="submit" :disabled="busy || rowInput.confirm !== b.day">
                      {{ t("backup.restore.go") }}
                    </button>
                    <button v-else class="primary" type="submit" :disabled="busy">{{ t("backup.list.testNow") }}</button>
                    <button type="button" @click="rowForm = null">{{ t("common.cancel") }}</button>
                  </div>
                </form>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </section>

    <form v-if="files" class="card stack" @submit.prevent="saveFiles">
      <h2>{{ t("backup.files.title") }}</h2>
      <label class="check"><input v-model="keepEncrypted" type="checkbox" /> {{ t("backup.files.keep") }}</label>
      <p class="muted">{{ t("backup.files.hint") }}</p>
      <p v-if="!keepEncrypted" class="note warn">{{ t("backup.files.warning") }}</p>
      <p v-if="files.waiting" class="muted" role="status">{{ t("backup.files.waiting", [files.waiting]) }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || keepEncrypted === files.encrypted">{{ t("common.save") }}</button>
      </div>
    </form>

    <form v-if="view" class="card stack" @submit.prevent="saveSchedule">
      <h2>{{ t("backup.schedule.title") }}</h2>
      <label class="check"><input v-model="schedule.nightly" type="checkbox" /> {{ t(look.local ? "backup.local.daily" : "backup.schedule.nightly") }}</label>
      <div class="fields">
        <label v-if="!look.local" class="field">
          <span>{{ t("backup.schedule.hour") }}</span>
          <select v-model.number="schedule.hour">
            <option v-for="h in hours" :key="h" :value="h">{{ String(h).padStart(2, "0") }}:00</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("backup.schedule.keepDaily") }}</span>
          <input v-model.number="schedule.keep_daily" type="number" min="1" max="366" />
        </label>
        <label class="field">
          <span>{{ t("backup.schedule.keepMonthly") }}</span>
          <input v-model.number="schedule.keep_monthly" type="number" min="0" max="600" />
        </label>
      </div>
      <p class="muted">{{ t(look.local ? "backup.local.hint" : "backup.schedule.hint") }}</p>
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
    </form>

    <form v-if="view && !look.local" class="card stack" @submit.prevent="saveRepo">
      <h2>{{ t("backup.repo.title") }}</h2>
      <p class="muted">{{ t("backup.repo.intro") }}</p>
      <div class="fields">
        <label class="field wide">
          <span>{{ t("backup.repo.url") }}</span>
          <input v-model="repo.repo_url" maxlength="500" spellcheck="false" placeholder="git@github.com:club/backup.git" />
        </label>
        <label class="field">
          <span>{{ t("backup.repo.branch") }}</span>
          <input v-model="repo.repo_branch" maxlength="100" spellcheck="false" />
        </label>
      </div>
      <template v-if="repoKind === 'ssh'">
        <p class="muted">{{ t("backup.repo.sshHint") }}</p>
        <code v-if="view.settings.ssh_public" class="secret">{{ view.settings.ssh_public }}</code>
        <div>
          <DeleteButton v-if="view.settings.ssh_public" :label="t('backup.repo.newKey')" :question="t('backup.repo.replaceKey')" tone="" :busy="busy" @confirm="makeSshKey" />
          <button v-else type="button" :disabled="busy" @click="makeSshKey">{{ t("backup.repo.makeKey") }}</button>
        </div>
      </template>
      <template v-else-if="repoKind === 'https'">
        <div class="fields">
          <label class="field">
            <span>{{ t("backup.repo.user") }}</span>
            <input v-model="repo.repo_user" maxlength="200" autocomplete="off" />
          </label>
          <label class="field">
            <span>{{ t("backup.repo.token") }}</span>
            <input v-model="repo.repo_token" type="password" autocomplete="off" :placeholder="view.settings.has_token ? t('backup.repo.tokenStored') : ''" />
          </label>
        </div>
        <p class="muted">
          {{ t("backup.repo.httpsHint") }}
          <button v-if="view.settings.has_token" type="button" class="link" @click="forgetToken">{{ t("backup.repo.forgetToken") }}</button>
        </p>
      </template>
      <p v-else-if="repo.repo_url" class="muted">{{ t("backup.repo.urlHint") }}</p>
      <label class="check"><input v-model="repo.repo_nightly" type="checkbox" /> {{ t("backup.repo.nightly") }}</label>
      <div v-if="repoTest" class="note" :class="repoTest.ok ? 'ok' : 'error'" role="status">
        <p>{{ repoTest.text }}</p>
        <p v-if="repoTest.host_keys.length">{{ t("backup.repo.hostKey") }}</p>
        <code v-for="k in repoTest.host_keys" :key="k" class="secret">{{ k }}</code>
      </div>
      <p v-if="view.last_repo" class="note" :class="view.last_repo.ok ? 'ok' : 'error'">
        {{ t("backup.list.last", [d(new Date(view.last_repo.at), "datetime")]) }} {{ view.last_repo.text }}
      </p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" :disabled="busy || !view.settings.repo_url" @click="testRepo">{{ t("backup.repo.test") }}</button>
        <button type="button" :disabled="busy || job?.running || !view.settings.repo_url || !view.backups.length" @click="pushNow(false)">{{ t("backup.repo.push") }}</button>
        <DeleteButton v-if="needsForce" :label="t('backup.repo.force')" :question="t('backup.repo.forceConfirm')" :busy="busy || job?.running" @confirm="pushNow(true)" />
      </div>
    </form>

    <section class="card stack">
      <h2>{{ t("backup.help.title") }}</h2>
      <p>{{ t("backup.help.contents") }}</p>
      <p>{{ t(look.local ? "backup.local.keys" : "backup.help.keys") }}</p>
      <p v-if="view?.mail_note" class="note warn">{{ view.mail_note }}</p>
      <template v-if="!look.local">
        <p>{{ t("backup.help.newServer") }}</p>
      <code class="secret">docker compose run --rm app python -m app.cli restore /data/backups/&lt;file&gt;.vhbak</code>
      </template>
      <p v-else>{{ t("backup.local.newComputer") }}</p>
      <p class="muted">{{ t("backup.help.guide") }}</p>
    </section>
  </div>
</template>

<style scoped>
.secret {
  display: block;
  padding: 8px;
  background: var(--panel2, var(--bg));
  border-radius: var(--radius);
  word-break: break-all;
  user-select: all;
  font-family: ui-monospace, monospace;
}
.note.warn {
  background: color-mix(in srgb, var(--warn, #a86400) 14%, transparent);
  color: var(--fg);
}
.progress {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.progress progress {
  width: 100%;
  height: 10px;
}
.row-form td {
  background: var(--panel2, var(--bg));
}
.small {
  font-size: 0.8rem;
  word-break: break-all;
}
.tag {
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--accent-soft);
  font-size: 0.8rem;
  white-space: nowrap;
}
.bad-tag {
  background: color-mix(in srgb, var(--danger) 14%, transparent);
  color: var(--danger);
}
.ok {
  color: var(--ok);
}
.bad {
  color: var(--danger);
}
.note.ok,
.note.error {
  margin: 0;
}
.wide {
  grid-column: 1 / -1;
}
details.plain summary {
  cursor: pointer;
  font-weight: 500;
}
details.plain[open] summary {
  margin-bottom: 8px;
}
form.restore h3 {
  margin: 0;
}
button.danger-fill {
  background: var(--danger);
  border-color: var(--danger);
}
button.link {
  border: 0;
  padding: 0;
  min-height: 0;
  background: none;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
