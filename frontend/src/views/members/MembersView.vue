<script setup lang="ts">
import { onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import SearchSelect from "../../components/SearchSelect.vue";
import { useAction, useLatest } from "../../composables";
import { formatDay } from "../../dates";
import { modules } from "../../modules";
import { can } from "../../session";
import { departmentOptions, groupOptions } from "../../structure";
import type { MemberRow, Structure } from "../../types";

const PAGE = 50;
const { t, te, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const rows = ref<MemberRow[]>([]);
const total = ref(0);
const loaded = ref(false);
const structure = ref<Structure | null>(null);
const groups = groupOptions(structure);
const departments = departmentOptions(structure);
const { error, busy, run } = useAction();
const num = (v: unknown) => (v ? Number(v) : null);
// The filters live in the address, so a reload or the back button keeps them.
const filter = reactive({
  q: String(route.query.q ?? ""),
  status: String(route.query.status ?? "current"),
  department_id: num(route.query.department_id),
  group_id: num(route.query.group_id),
  import_batch: String(route.query.import_batch ?? ""), // the members of one list import (Settings › Setup)
});
const query = () => ({ ...filter, limit: PAGE });
// the export takes over the list's filters (the import filter too)
const exportQuery = () =>
  Object.fromEntries(Object.entries(filter).filter(([, v]) => v !== null && v !== "" && v !== "current")) as Record<
    string,
    string
  >;
const search = useLatest(
  () => api.get<{ total: number; items: MemberRow[] }>("/members", query()),
  (page) => {
    rows.value = page.items;
    total.value = page.total;
    loaded.value = true;
  },
);

watch(
  filter,
  () => {
    const q = Object.fromEntries(Object.entries(filter).filter(([, v]) => v !== null && v !== "" && v !== "current"));
    void router.replace({ query: q as Record<string, string> });
    search.soon(); // search as you type, one request per pause
  },
  { deep: true },
);

const more = () =>
  run(async () => {
    const page = await api.get<{ total: number; items: MemberRow[] }>("/members", { ...query(), offset: rows.value.length });
    rows.value = [...rows.value, ...page.items];
    total.value = page.total;
  });

// archived members past their retention period: a notice on this start page (nothing is deleted by itself)
const archiveDue = ref(0);
// for the board: parts of the nightly job that failed ("archive" or a module) since a day
const mailsWaiting = ref(0); // automatic e-mails a failed mail server or a restart left unsent
const failedJobs = ref<Record<string, string>>({});
const PARTS: Record<string, string> = { archive: "archive.title", automails: "messages.auto.title" }; // no modules
const failedParts = () =>
  Object.entries(failedJobs.value)
    .map(([part, day]) => t("archive.failedSince", [PARTS[part] ? t(PARTS[part]) : te(`modules.${part}.name`) ? t(`modules.${part}.name`) : t(`nav.${part}`), formatDay(day, locale.value)]))
    .join(", ");
onMounted(() =>
  run(async () => {
    structure.value = await api.get<Structure>("/departments");
    await search.now();
    if (can("members")) {
      const notices = await api.get<{ due: number; failed_jobs: Record<string, string> }>("/members/archive/due");
      archiveDue.value = notices.due;
      failedJobs.value = notices.failed_jobs;
    }
    if (can("club") && modules.messages) mailsWaiting.value = (await api.get<{ waiting: number }>("/messages/automatic")).waiting;
  }),
);
</script>

<template>
  <div class="head">
    <h1>{{ t("nav.members") }}</h1>
    <span class="head-actions">
      <RouterLink v-if="can('members')" class="button" :to="{ name: 'member-archive' }">{{ t("archive.title") }}</RouterLink>
      <RouterLink
        v-if="modules.exports && can('exports')"
        class="button"
        :to="{ name: 'reports', params: { tab: 'export' }, query: exportQuery() }"
      >{{ t("members.export") }}</RouterLink>
      <RouterLink v-if="can('members')" class="button primary" :to="{ name: 'member', params: { id: 'new' } }">{{ t("members.new") }}</RouterLink>
    </span>
  </div>
  <p v-if="Object.keys(failedJobs).length" class="note warn failed-jobs" role="status">{{ t("archive.failedJobs", [failedParts()]) }}</p>
  <p v-if="mailsWaiting" class="note warn" role="status">{{ t("messages.auto.waiting", { n: mailsWaiting }, mailsWaiting) }} <RouterLink :to="{ name: 'messages', params: { tab: 'settings' } }">{{ t("messages.auto.waitingSettings") }}</RouterLink></p>
  <p v-if="archiveDue" class="note warn archive-due" role="status">
    {{ t("archive.dueCount", archiveDue) }}
    <RouterLink :to="{ name: 'member-archive', query: { due: 'true' } }">{{ t("archive.showDue") }}</RouterLink>
  </p>
  <div class="filters card">
    <input v-model="filter.q" type="search" class="q" :placeholder="t('members.searchPlaceholder')" :aria-label="t('common.search')" />
    <select v-model="filter.status" :aria-label="t('members.status')">
      <option value="current">{{ t("members.statusCurrent") }}</option>
      <option value="active">{{ t("members.statusActive") }}</option>
      <option value="leaving">{{ t("members.statusLeaving") }}</option>
      <option value="paused">{{ t("members.statusPaused") }}</option>
      <option value="upcoming">{{ t("members.statusUpcoming") }}</option>
      <option value="left">{{ t("members.statusLeft") }}</option>
      <option value="withdrawn">{{ t("members.statusWithdrawn") }}</option>
      <option value="all">{{ t("members.statusAll") }}</option>
    </select>
    <SearchSelect
      v-if="departments.length"
      v-model="filter.department_id"
      :options="departments"
      :label="t('structure.department')"
      :placeholder="t('members.allDepartments')"
      :clear-text="t('members.allDepartments')"
    />
    <SearchSelect
      v-if="groups.length"
      v-model="filter.group_id"
      :options="groups"
      :label="t('structure.group')"
      :placeholder="t('members.allGroups')"
      :clear-text="t('members.allGroups')"
    />
  </div>
  <p v-if="filter.import_batch" class="note">
    {{ t("members.importBatch", [filter.import_batch]) }}
    <button type="button" @click="filter.import_batch = ''">{{ t("members.importBatchClear") }}</button>
  </p>
  <ErrorNote :error="error || search.error.value" />
  <p class="muted count">{{ t("members.count", total) }}</p>
  <div class="card">
    <p v-if="loaded && !rows.length" class="muted">
      {{ t("members.none") }}
      <RouterLink v-if="can('club') && !Object.keys(exportQuery()).length" :to="{ name: 'guides' }">{{ t("setup.guided") }}</RouterLink>
    </p>
    <table v-else-if="rows.length" class="list">
      <thead>
        <tr>
          <th>{{ t("members.no") }}</th>
          <th>{{ t("members.name") }}</th>
          <th>{{ t("members.born") }}</th>
          <th>{{ t("members.city") }}</th>
          <th>{{ t("structure.departments") }}</th>
          <th>{{ t("members.contact") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in rows" :key="m.id" :class="{ muted: m.status === 'left' || m.status === 'withdrawn' }">
          <td :data-label="t('members.no')" class="num">{{ m.member_no }}</td>
          <td>
            <RouterLink :to="{ name: 'member', params: { id: m.id } }">{{ m.last_name }}, {{ m.first_name }}</RouterLink>
            <span v-if="m.status !== 'active'" class="pill" :class="m.status">{{ t(`members.badge.${m.status}`) }}</span>
            <span v-if="m.paused" class="pill paused">{{ t("members.badge.paused") }}</span>
            <span v-if="m.family" class="muted"> · {{ m.family.name }}</span>
          </td>
          <td :data-label="t('members.born')" class="num">
            <template v-if="m.birth_date">{{ formatDay(m.birth_date, locale) }} ({{ m.age }})</template>
          </td>
          <td :data-label="t('members.city')">{{ m.city }}</td>
          <td :data-label="t('structure.departments')">{{ m.departments.join(", ") }}</td>
          <td :data-label="t('members.contact')">
            <a v-if="m.phone" :href="`tel:${m.phone}`">{{ m.phone }}</a>
            <a v-if="m.email" :href="`mailto:${m.email}`" class="mail">{{ m.email }}</a>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="rows.length < total" class="actions">
      <button type="button" :disabled="busy" @click="more">{{ t("members.more") }}</button>
    </div>
  </div>
</template>

<style scoped>
.pill {
  margin-left: 6px;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.head h1 {
  margin: 0;
}
.head-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px;
}
.filters > * {
  flex: 1 1 160px;
}
.filters > .q {
  flex: 3 1 240px;
}
.archive-due {
  margin: 0 0 12px;
}
.count {
  margin: 10px 2px;
  font-size: 0.85rem;
}
.pill.left {
  background: var(--panel2);
  color: var(--muted);
}
.mail {
  display: block;
}
/* a very long name or address breaks instead of making the page wider; in a table the usual ones stay whole */
table.list td:not(.num) {
  overflow-wrap: anywhere;
}
@media (min-width: 1000px) {
  table.list td:not(.num) {
    min-width: 11ch;
  }
  table.list td:nth-child(2) {
    min-width: 18ch;
  }
  table.list td:last-child {
    min-width: 27ch;
  }
}
@media (max-width: 719px) {
  /* phone and mail are tapped here */
  td > a[href^="tel:"],
  .mail {
    display: inline-block;
    padding: 8px 0;
    margin-right: 16px;
  }
}
</style>
