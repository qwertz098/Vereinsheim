<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import TypedConfirm from "../../components/TypedConfirm.vue";
import { useAction, useLatest } from "../../composables";
import { formatDay } from "../../dates";
import { can } from "../../session";

// Members › Archive (backend archive.py): former members hidden from everything else, with search and filters, the
// end of their retention period, unarchive, and deleting for good (board).
interface Row {
  id: number;
  member_no: string | null;
  first_name: string;
  last_name: string;
  birth_date: string | null;
  city: string;
  joined_on: string;
  left_on: string | null;
  withdrawn_on: string | null;
  archived_on: string;
  retention_until: string | null;
  due: boolean;
  departments: string[];
  mailbox: string; // the member's mailbox on the club's mail server ("" without one): it stays until deleted under Mail
}
interface Page {
  total: number;
  due: number;
  retention_years: number;
  items: Row[];
}
interface Settings {
  always_archive: boolean;
  retention_years: number;
}

const PAGE = 50;
const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const settingsSaved = ref(false);
const page = ref<Page | null>(null);
const rows = ref<Row[]>([]);
const settings = ref<Settings | null>(null);
const saved = ref<Settings | null>(null);
const asking = ref<number | null>(null); // the row whose deletion is being confirmed
const filter = reactive({
  q: String(route.query.q ?? ""),
  kind: String(route.query.kind ?? "all"),
  due: route.query.due === "true",
  left_from: String(route.query.left_from ?? ""),
  left_to: String(route.query.left_to ?? ""),
  sort: String(route.query.sort ?? "name"),
});
const query = () => ({ ...filter, due: filter.due || undefined, limit: PAGE });
const search = useLatest(
  () => api.get<Page>("/members/archive", query()),
  (p) => {
    page.value = p;
    rows.value = p.items;
  },
);
watch(
  filter,
  () => {
    const q = Object.fromEntries(
      Object.entries(filter).filter(([k, v]) => v !== "" && v !== false && !(k === "kind" && v === "all") && !(k === "sort" && v === "name")),
    );
    void router.replace({ query: q as Record<string, string> });
    search.soon();
  },
  { deep: true },
);
const filtered = computed(() => !!(filter.q || filter.kind !== "all" || filter.due || filter.left_from || filter.left_to));
const settingsDirty = computed(() => JSON.stringify(settings.value) !== JSON.stringify(saved.value));

async function more(): Promise<void> {
  const next = await run(() => api.get<Page>("/members/archive", { ...query(), offset: rows.value.length }));
  if (next) rows.value = [...rows.value, ...next.items];
}

async function unarchive(r: Row): Promise<void> {
  if (await run(() => api.post(`/members/${r.id}/unarchive`))) await search.now();
}

async function purge(r: Row, typed: string): Promise<void> {
  if (await run(() => api.post(`/members/${r.id}/purge`, { confirm: typed }))) {
    asking.value = null;
    await search.now();
  }
}

async function saveSettings(): Promise<void> {
  if (!settings.value) return;
  const s = await run(() => api.patch<Settings>("/members/archive/settings", settings.value));
  if (s) {
    settingsSaved.value = true;
    settings.value = { ...s };
    saved.value = { ...s };
    await search.now();
  }
}

const ended = (r: Row) => r.withdrawn_on ?? r.left_on;

onMounted(() =>
  run(async () => {
    const s = await api.get<Settings>("/members/archive/settings");
    settings.value = { ...s };
    saved.value = { ...s };
    await search.now();
  }),
);
</script>

<template>
  <div class="head">
    <h1>{{ t("archive.title") }}</h1>
    <RouterLink :to="{ name: 'members' }">{{ t("members.back") }}</RouterLink>
  </div>
  <p class="muted intro">{{ t("archive.intro") }}</p>
  <p v-if="page?.due" class="note warn due" role="status">
    {{ t("archive.dueCount", page.due) }}
    <button v-if="!filter.due" type="button" class="link" @click="filter.due = true">{{ t("archive.showDue") }}</button>
  </p>
  <div class="filters card">
    <input v-model="filter.q" type="search" class="q" :placeholder="t('members.searchPlaceholder')" :aria-label="t('common.search')" />
    <select v-model="filter.kind" :aria-label="t('archive.kind')">
      <option value="all">{{ t("archive.kindAll") }}</option>
      <option value="left">{{ t("archive.kindLeft") }}</option>
      <option value="withdrawn">{{ t("archive.kindWithdrawn") }}</option>
    </select>
    <label class="field small-field"><span>{{ t("archive.endedFrom") }}</span><input v-model="filter.left_from" type="date" /></label>
    <label class="field small-field"><span>{{ t("archive.endedTo") }}</span><input v-model="filter.left_to" type="date" /></label>
    <select v-model="filter.sort" :aria-label="t('archive.sort')">
      <option value="name">{{ t("archive.sortName") }}</option>
      <option value="left_on">{{ t("archive.sortEnded") }}</option>
      <option value="archived_on">{{ t("archive.sortArchived") }}</option>
      <option value="member_no">{{ t("archive.sortNo") }}</option>
    </select>
    <label class="check"><input v-model="filter.due" type="checkbox" /> {{ t("archive.onlyDue") }}</label>
  </div>
  <ErrorNote :error="error || search.error.value" />
  <p class="muted count">{{ t("members.count", page?.total ?? 0) }}</p>
  <div class="card">
    <p v-if="page && !rows.length" class="muted">{{ filtered ? t("archive.noMatch") : t("archive.none") }}</p>
    <table v-else-if="rows.length" class="list">
      <thead>
        <tr>
          <th>{{ t("members.no") }}</th>
          <th>{{ t("members.name") }}</th>
          <th>{{ t("archive.ended") }}</th>
          <th>{{ t("archive.archivedOn") }}</th>
          <th>{{ t("archive.retentionUntil") }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <template v-for="r in rows" :key="r.id">
          <tr>
            <td :data-label="t('members.no')" class="num">{{ r.member_no }}</td>
            <td>
              <RouterLink :to="{ name: 'member', params: { id: r.id } }">{{ r.last_name }}, {{ r.first_name }}</RouterLink>
              <span v-if="r.withdrawn_on" class="tag">{{ t("members.badge.withdrawn") }}</span>
              <span v-if="r.departments.length" class="muted"> · {{ r.departments.join(", ") }}</span>
            </td>
            <td :data-label="t('archive.ended')" class="num">{{ formatDay(ended(r), locale) }}</td>
            <td :data-label="t('archive.archivedOn')" class="num">{{ formatDay(r.archived_on, locale) }}</td>
            <td :data-label="t('archive.retentionUntil')" class="num">
              {{ formatDay(r.retention_until, locale) }}
              <span v-if="r.due" class="tag due-tag">{{ t("archive.dueTag") }}</span>
            </td>
            <td class="row-actions">
              <button type="button" :disabled="busy" @click="unarchive(r)">{{ t("archive.unarchive") }}</button>
              <button v-if="can('members.delete') && asking !== r.id" type="button" class="danger" :disabled="busy" @click="asking = r.id">
                {{ t("archive.deleteForGood") }}
              </button>
            </td>
          </tr>
          <tr v-if="asking === r.id" class="confirm-row">
            <td colspan="6">
              <TypedConfirm
                :name="`${r.first_name} ${r.last_name}`"
                :busy="busy"
                :warning="[r.due ? '' : t('archive.notDueWarning', [formatDay(r.retention_until, locale)]), r.mailbox ? t('archive.mailboxStays', [r.mailbox]) : ''].filter(Boolean).join(' ')"
                @confirm="purge(r, $event)"
                @cancel="asking = null"
              />
            </td>
          </tr>
        </template>
      </tbody>
    </table>
    <div v-if="page && rows.length < page.total" class="actions">
      <button type="button" :disabled="busy" @click="more">{{ t("members.more") }}</button>
    </div>
  </div>

  <section v-if="settings" class="card stack settings">
    <h2>{{ t("archive.settings") }}</h2>
    <label class="check">
      <input v-model="settings.always_archive" type="checkbox" :disabled="!can('club')" />
      {{ t("archive.alwaysArchive") }}
    </label>
    <p class="muted small">{{ t("archive.alwaysArchiveHint") }}</p>
    <label class="field years">
      <span>{{ t("archive.retentionYears") }}</span>
      <input v-model.number="settings.retention_years" type="number" min="1" max="30" :disabled="!can('club')" />
    </label>
    <p class="muted small">{{ t("archive.retentionHint") }}</p>
    <div v-if="can('club')" class="actions">
      <button type="button" class="primary" :disabled="busy || !settingsDirty" @click="saveSettings">{{ t("common.save") }}</button>
      <span v-if="settingsSaved && !settingsDirty" class="muted">{{ t("common.saved") }}</span>
    </div>
    <p v-else class="muted small">{{ t("archive.settingsBoard") }}</p>
  </section>
</template>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.head h1 {
  margin: 0;
}
.intro {
  margin: 0 0 12px;
}
.due {
  margin: 0 0 12px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px;
  align-items: flex-end;
}
.filters > * {
  flex: 1 1 150px;
}
.filters > .q {
  flex: 3 1 240px;
}
.filters .check {
  flex: 0 1 auto;
  align-self: center;
}
.count {
  margin: 10px 2px;
  font-size: 0.85rem;
}
.tag {
  margin-left: 6px;
  font-size: 0.75rem;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--panel2);
}
.due-tag {
  background: color-mix(in srgb, var(--warn, #a86400) 20%, transparent);
}
.row-actions {
  display: flex;
  gap: 6px;
  justify-content: flex-end;
  flex-wrap: wrap;
}
.settings {
  margin-top: 16px;
}
.years input {
  max-width: 8em;
}
button.link {
  background: none;
  border: none;
  padding: 0;
  color: var(--accent);
  text-decoration: underline;
  cursor: pointer;
}
</style>
