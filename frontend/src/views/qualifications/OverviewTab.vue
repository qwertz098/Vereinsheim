<script setup lang="ts">
// The dashboard: today's coaches and helpers and everybody with a qualification, with traffic lights per licence and,
// for the board and the child protection officer, for the police certificate. A person opens below (?person=<id>).
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import type { MemberHit } from "../../types";
import PersonPanel from "./PersonPanel.vue";
import StateChip from "./StateChip.vue";
import { personId, proofName, type Overview, type PersonRow } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const data = ref<Overview | null>(null);
const show = ref<"all" | "problems" | "leads">("all");
const q = ref("");
const { error, run } = useAction();
const person = computed(() => personId(route.query.person));

const load = () =>
  run(async () => {
    data.value = await api.get<Overview>("/qualifications/overview");
  });
onMounted(load);
watch(person, (now, before) => {
  if (now === null && before !== null) void load();
});

const shown = computed<PersonRow[]>(() => {
  const words = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return (data.value?.people ?? []).filter((p) => {
    if (show.value === "problems" && !["due", "expired"].includes(p.state)) return false;
    if (show.value === "leads" && !p.leads.length) return false;
    return words.every((w) => p.name.toLowerCase().includes(w));
  });
});
const day = (iso: string | null) => formatDay(iso, locale.value);
const open = (id: number) => router.push({ query: { ...route.query, person: String(id) } });
const search = (text: string) => api.get<{ items: MemberHit[] }>("/qualifications/members", { q: text, limit: 8 });
function recordLabel(r: PersonRow["records"][number]): string {
  return r.valid_until ? t("qualifications.until", [r.type_name, day(r.valid_until)]) : r.type_name;
}
function proofLabel(p: NonNullable<PersonRow["proof"]>): string {
  const what = t(`qualifications.proof.${p.state}`);
  return p.until && p.state !== "missing" ? `${what} · ${day(p.until)}` : what;
}
</script>

<template>
  <PersonPanel v-if="person !== null" :member-id="person" @close="router.push({ query: {} })" />
  <div v-else class="stack">
    <ErrorNote :error="error" />
    <template v-if="data">
      <div class="counts" role="list" :aria-label="t('qualifications.counts')">
        <StateChip role="listitem" state="valid" :label="t('qualifications.count.valid', [data.counts.valid ?? 0])" />
        <StateChip role="listitem" state="due" :label="t('qualifications.count.due', [data.counts.due ?? 0])" />
        <StateChip role="listitem" state="expired" :label="t('qualifications.count.expired', [data.counts.expired ?? 0])" />
      </div>
      <p class="muted small">{{ t("qualifications.intro", [data.days_ahead]) }}</p>
      <div class="filters">
        <label class="field">
          <span>{{ t("qualifications.show") }}</span>
          <select v-model="show">
            <option value="all">{{ t("qualifications.showAll") }}</option>
            <option value="problems">{{ t("qualifications.showProblems") }}</option>
            <option value="leads">{{ t("qualifications.showLeads") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("common.search") }}</span><input v-model="q" type="search" /></label>
      </div>
      <p v-if="!shown.length" class="muted">{{ t("qualifications.nobody") }}</p>
      <ul class="people">
        <li v-for="p in shown" :key="p.member_id">
          <button type="button" class="person" :aria-label="t('qualifications.openPerson', [p.name])" @click="open(p.member_id)">
            <span class="head">
              <StateChip :state="p.state" :label="t(`qualifications.state.${p.state}`)" />
              <strong>{{ p.name }}</strong>
            </span>
            <span v-if="p.leads.length" class="muted small leads">
              {{ p.leads.map((l) => `${t(`qualifications.role.${l.role}`)} ${l.name}${l.minors ? ` (${t("qualifications.minors")})` : ""}`).join(" · ") }}
            </span>
            <span class="chips">
              <StateChip v-for="r in p.records" :key="r.id" :state="r.state" :label="recordLabel(r)" />
              <StateChip v-if="p.proof && p.proof.state !== 'not_required'" :state="p.proof.state" :label="`${t(`qualifications.level.${proofName(p.proof)}`)}: ${proofLabel(p.proof)}`" />
            </span>
          </button>
        </li>
      </ul>
      <section class="card">
        <MemberPicker :label="t('qualifications.addPerson')" :placeholder="t('qualifications.addPersonHint')" :search="search" @pick="(m) => open(m.id)" />
      </section>
    </template>
  </div>
</template>

<style scoped>
.counts,
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 8px;
  max-width: 560px;
}
.small {
  font-size: 0.85rem;
}
.people {
  list-style: none;
  margin: 0;
  padding: 0;
}
.person {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  width: 100%;
  min-width: 0;
  white-space: normal;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: none;
  padding: 10px 2px;
}
.head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  min-width: 0;
}
.head strong,
.leads {
  overflow-wrap: anywhere;
  min-width: 0;
}
</style>
