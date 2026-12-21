<script setup lang="ts">
// Coaches' links for the website: who may write about which departments; their contributions go to review.
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import CopyLink from "../../components/CopyLink.vue";
import QrCode from "../../components/site/QrCode.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { publicBase } from "../../theme";

interface Candidate {
  member_id: number;
  name: string;
  departments: { id: number; name: string }[];
}
interface CoachLink {
  id: number;
  member_id: number | null;
  name: string;
  departments: { id: number; name: string }[];
  club_wide: boolean;
  created_at: string;
  expires_at: string | null;
  path?: string;
}

const { t, locale } = useI18n();
const candidates = ref<Candidate[]>([]);
const links = ref<CoachLink[]>([]);
const chosen = ref<number | null>(null);
const form = reactive({ departments: new Set<number>(), club_wide: false, days: 365 });
const made = ref<{ name: string; url: string } | null>(null);
const { error, busy, run } = useAction();
const candidate = computed(() => candidates.value.find((c) => c.member_id === chosen.value) ?? null);

const load = () =>
  run(async () => {
    const [c, l] = await Promise.all([
      api.get<{ items: Candidate[] }>("/homepage/coaches/candidates"),
      api.get<{ items: CoachLink[] }>("/homepage/coaches"),
    ]);
    candidates.value = c.items;
    links.value = l.items;
  });

function choose(id: number | null): void {
  chosen.value = id;
  form.departments = new Set(candidate.value?.departments.map((d) => d.id) ?? []);
  form.club_wide = false;
}

const make = () =>
  run(async () => {
    if (!candidate.value) return;
    const res = await api.post<CoachLink>("/homepage/coaches", {
      member_id: candidate.value.member_id,
      department_ids: [...form.departments],
      club_wide: form.club_wide,
      days: form.days,
    });
    made.value = { name: res.name, url: `${publicBase()}${res.path}` };
    chosen.value = null;
    await load();
  });

const revoke = (l: CoachLink) =>
  run(async () => {
    if (!confirm(t("homepage.coaches.confirmRevoke", [l.name]))) return;
    await api.del(`/homepage/coaches/${l.id}`);
    await load();
  });

onMounted(load);
</script>

<template>
  <ErrorNote :error="error" />
  <div class="stack">
    <section class="card stack">
      <h2>{{ t("homepage.coaches.title") }}</h2>
      <p class="muted">{{ t("homepage.coaches.intro") }}</p>
      <label class="field">
        <span>{{ t("homepage.coaches.who") }}</span>
        <select :value="chosen ?? ''" @change="choose(Number(($event.target as HTMLSelectElement).value) || null)">
          <option value="">{{ t("homepage.coaches.choose") }}</option>
          <option v-for="c in candidates" :key="c.member_id" :value="c.member_id">{{ c.name }} ({{ c.departments.map((d) => d.name).join(", ") }})</option>
        </select>
      </label>
      <p v-if="!candidates.length" class="muted">{{ t("homepage.coaches.noCandidates") }}</p>
      <form v-if="candidate" class="stack" @submit.prevent="make">
        <fieldset class="departments">
          <legend>{{ t("homepage.coaches.departments") }}</legend>
          <label v-for="d in candidate.departments" :key="d.id" class="check">
            <input type="checkbox" :checked="form.departments.has(d.id)" @change="form.departments.has(d.id) ? form.departments.delete(d.id) : form.departments.add(d.id)" />
            {{ d.name }}
          </label>
          <label class="check"><input v-model="form.club_wide" type="checkbox" /> {{ t("homepage.coaches.clubWide") }}</label>
        </fieldset>
        <label class="field days"><span>{{ t("homepage.coaches.days") }}</span><input v-model.number="form.days" type="number" min="1" max="1095" /></label>
        <div class="actions"><button class="primary" type="submit" :disabled="busy || (!form.departments.size && !form.club_wide)">{{ t("homepage.coaches.make") }}</button></div>
      </form>
      <div v-if="made" class="made">
        <QrCode :text="made.url" :label="t('homepage.coaches.qr')" :size="140" />
        <CopyLink :link="made.url" :intro="t('homepage.coaches.made', [made.name])" />
      </div>
    </section>
    <section class="card stack">
      <h2>{{ t("homepage.coaches.active") }}</h2>
      <p v-if="!links.length" class="muted">{{ t("homepage.coaches.none") }}</p>
      <div v-for="l in links" :key="l.id" class="link-row">
        <strong>{{ l.name }}</strong>
        <span class="muted grow">
          {{ [...l.departments.map((d) => d.name), l.club_wide ? t("homepage.coaches.clubWideShort") : ""].filter(Boolean).join(", ") }}
          <template v-if="l.expires_at"> · {{ t("homepage.coaches.until", [formatDay(l.expires_at.slice(0, 10), locale)]) }}</template>
        </span>
        <button type="button" class="danger" @click="revoke(l)">{{ t("homepage.coaches.revoke") }}</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.departments {
  min-width: 0; /* a fieldset is as wide as its content otherwise (phones) */
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px;
}
legend {
  font-size: 0.85rem;
  color: var(--muted);
}
.days {
  max-width: 220px;
}
.made {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
}
.made > :last-child {
  flex: 1;
  min-width: 220px;
}
.link-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.grow {
  flex: 1;
}
</style>
