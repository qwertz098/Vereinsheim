<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { MemberRow, Structure } from "../../types";

const PAGE = 50;
const { t, d } = useI18n();
const route = useRoute();
const router = useRouter();
const rows = ref<MemberRow[]>([]);
const total = ref(0);
const structure = ref<Structure | null>(null);
const { error, busy, run } = useAction();
// The filters live in the address, so a reload or the back button keeps them.
const filter = reactive({
  q: String(route.query.q ?? ""),
  status: String(route.query.status ?? "current"),
  department_id: String(route.query.department_id ?? ""),
  group_id: String(route.query.group_id ?? ""),
});
const groups = computed(() => [
  ...(structure.value?.items.flatMap((dep) => dep.groups.map((g) => ({ ...g, label: `${dep.name} › ${g.name}` }))) ?? []),
  ...(structure.value?.groups_without_department.map((g) => ({ ...g, label: g.name })) ?? []),
]);
let timer: ReturnType<typeof setTimeout> | undefined;
let asked = 0;

async function load(more = false): Promise<void> {
  const mine = ++asked;
  const page = await api.get<{ total: number; items: MemberRow[] }>("/members", {
    ...filter,
    limit: PAGE,
    offset: more ? rows.value.length : 0,
  });
  if (mine !== asked) return; // an older search arriving after a newer one
  rows.value = more ? [...rows.value, ...page.items] : page.items;
  total.value = page.total;
}

watch(
  filter,
  () => {
    void router.replace({ query: Object.fromEntries(Object.entries(filter).filter(([, v]) => v && v !== "current")) });
    clearTimeout(timer);
    timer = setTimeout(() => run(() => load()), 180); // search as you type, one request per pause
  },
  { deep: true },
);

onMounted(() =>
  run(async () => {
    structure.value = await api.get<Structure>("/departments");
    await load();
  }),
);
</script>

<template>
  <div class="head">
    <h1>{{ t("nav.members") }}</h1>
    <RouterLink class="button primary" :to="{ name: 'member', params: { id: 'new' } }">{{ t("members.new") }}</RouterLink>
  </div>
  <div class="filters card">
    <input v-model="filter.q" type="search" :placeholder="t('members.searchPlaceholder')" :aria-label="t('common.search')" />
    <select v-model="filter.status" :aria-label="t('members.status')">
      <option value="current">{{ t("members.statusCurrent") }}</option>
      <option value="active">{{ t("members.statusActive") }}</option>
      <option value="leaving">{{ t("members.statusLeaving") }}</option>
      <option value="left">{{ t("members.statusLeft") }}</option>
      <option value="all">{{ t("members.statusAll") }}</option>
    </select>
    <select v-if="structure?.items.length" v-model="filter.department_id" :aria-label="t('structure.department')">
      <option value="">{{ t("members.allDepartments") }}</option>
      <option v-for="dep in structure.items" :key="dep.id" :value="String(dep.id)">{{ dep.name }}</option>
    </select>
    <select v-if="groups.length" v-model="filter.group_id" :aria-label="t('structure.group')">
      <option value="">{{ t("members.allGroups") }}</option>
      <option v-for="g in groups" :key="g.id" :value="String(g.id)">{{ g.label }}</option>
    </select>
  </div>
  <ErrorNote :error="error" />
  <p class="muted count">{{ t("members.count", [total]) }}</p>
  <div class="card">
    <p v-if="!rows.length && !busy" class="muted">{{ t("members.none") }}</p>
    <table v-else class="list">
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
        <tr v-for="m in rows" :key="m.id" :class="{ muted: m.status === 'left' }">
          <td :data-label="t('members.no')" class="num">{{ m.member_no }}</td>
          <td>
            <RouterLink :to="{ name: 'member', params: { id: m.id } }">{{ m.last_name }}, {{ m.first_name }}</RouterLink>
            <span v-if="m.status !== 'active'" class="tag" :class="m.status">{{ t(`members.badge.${m.status}`) }}</span>
            <span v-if="m.family" class="muted"> · {{ m.family.name }}</span>
          </td>
          <td :data-label="t('members.born')" class="num">
            <template v-if="m.birth_date">{{ d(new Date(m.birth_date), "date") }} ({{ m.age }})</template>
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
      <button type="button" :disabled="busy" @click="run(() => load(true))">{{ t("members.more") }}</button>
    </div>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.head h1 {
  margin: 0;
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
.filters > input {
  flex: 3 1 240px;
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
  background: var(--accent-soft);
}
.tag.left {
  background: var(--panel2);
  color: var(--muted);
}
.mail {
  display: block;
}
</style>
