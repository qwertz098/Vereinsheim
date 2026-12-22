<script setup lang="ts">
// The coach's own qualifications (read only, module "qualifications"): licences, cards and courses with their
// valid-until days and traffic lights, and when the police certificate or self-declaration they need is due again.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import StateChip from "../qualifications/StateChip.vue";
import type { CoachAuth } from "./types";

interface Own {
  today: string;
  days_ahead: number;
  records: { type_name: string; kind: string; obtained_on: string; valid_until: string | null; number: string; issuer: string; hours: number | null; renewal_hours: number | null; state: string }[];
  proof: { needed: string; state: string; until: string | null } | null;
}

const props = defineProps<{ auth: CoachAuth }>();
const { t, locale } = useI18n();
const data = ref<Own | null>(null);
const { error, run } = useAction();
const day = (iso: string | null) => formatDay(iso, locale.value);
/** What the coach should do about their proof. */
function todo(p: { needed: string; state: string }): string {
  if (p.state === "talk") return "talk";
  if (p.state === "valid") return "fine";
  return p.needed === "declaration" ? "askDeclaration" : "ask";
}
onMounted(() =>
  run(async () => {
    data.value = await api.post<Own>("/public/coach/qualifications", { ...props.auth });
  }),
);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <template v-if="data">
      <section v-if="data.proof" class="card stack">
        <h2>{{ t(data.proof.needed === "declaration" ? "qualifications.proofTitle" : "qualifications.certificateTitle") }}</h2>
        <StateChip :state="data.proof.state" :label="`${t(`qualifications.proof.${data.proof.state}`)}${data.proof.until && data.proof.state !== 'missing' ? ` · ${t('qualifications.countsUntil', [day(data.proof.until)])}` : ''}`" />
        <p class="muted small">{{ t(`qualifications.coach.${todo(data.proof)}`) }}</p>
      </section>
      <section class="card stack">
        <h2>{{ t("qualifications.records") }}</h2>
        <p v-if="!data.records.length" class="muted">{{ t("qualifications.noRecords") }}</p>
        <ul class="plain">
          <li v-for="(r, i) in data.records" :key="i" class="stack tight">
            <StateChip :state="r.state" :label="r.valid_until ? t('qualifications.until', [r.type_name, day(r.valid_until)]) : t('qualifications.unlimited', [r.type_name])" />
            <span class="muted small">
              {{ [t("qualifications.obtained", [day(r.obtained_on)]), r.number, r.issuer, r.hours !== null ? t("qualifications.hoursDone", [r.hours, r.renewal_hours ?? "–"]) : ""].filter(Boolean).join(" · ") }}
            </span>
          </li>
        </ul>
        <p class="muted small">{{ t("qualifications.coach.hint") }}</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.tight > span.small {
  display: block;
}
.plain {
  list-style: none;
  margin: 0;
  padding: 0;
}
.plain li {
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
  min-width: 0;
  overflow-wrap: anywhere;
}
.tight {
  gap: 6px;
}
.small {
  font-size: 0.85rem;
}
</style>
