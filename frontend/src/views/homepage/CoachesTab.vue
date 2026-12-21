<script setup lang="ts">
// Website › Coaches: who writes for the website about which departments, through their personal coach link (the
// link itself is the general coach link: CoachLinks below; contributions go to review).
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import CoachLinks from "../../components/CoachLinks.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";

interface Candidate {
  member_id: number;
  name: string;
  departments: { id: number; name: string }[];
}
interface WebsiteCoach {
  member_id: number;
  name: string;
  departments: { id: number; name: string }[];
  club_wide: boolean;
  active: boolean;
}

const { t } = useI18n();
const candidates = ref<Candidate[]>([]);
const coaches = ref<WebsiteCoach[]>([]);
const chosen = ref<number | null>(null);
const removing = ref<WebsiteCoach | null>(null);
const form = reactive({ departments: new Set<number>(), club_wide: false });
const links = ref<InstanceType<typeof CoachLinks> | null>(null);
const { error, busy, run } = useAction();
const candidate = computed(() => candidates.value.find((c) => c.member_id === chosen.value) ?? null);

const load = () =>
  run(async () => {
    const [c, l] = await Promise.all([
      api.get<{ items: Candidate[] }>("/homepage/coaches/candidates"),
      api.get<{ items: WebsiteCoach[] }>("/homepage/coaches"),
    ]);
    candidates.value = c.items;
    coaches.value = l.items;
  });

function choose(id: number | null): void {
  chosen.value = id;
  const current = coaches.value.find((c) => c.member_id === id);
  form.departments = new Set(current ? current.departments.map((d) => d.id) : candidate.value?.departments.map((d) => d.id) ?? []);
  form.club_wide = current?.club_wide ?? false;
}

const save = () =>
  run(async () => {
    if (!candidate.value) return;
    await api.put(`/homepage/coaches/${candidate.value.member_id}`, { department_ids: [...form.departments], club_wide: form.club_wide });
    chosen.value = null;
    await load();
    await links.value?.load();
  });

const remove = () =>
  run(async () => {
    if (!removing.value) return;
    await api.del(`/homepage/coaches/${removing.value.member_id}`);
    removing.value = null;
    await load();
    await links.value?.load();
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
      <form v-if="candidate" class="stack" @submit.prevent="save">
        <fieldset class="departments">
          <legend>{{ t("homepage.coaches.departments") }}</legend>
          <label v-for="d in candidate.departments" :key="d.id" class="check">
            <input type="checkbox" :checked="form.departments.has(d.id)" @change="form.departments.has(d.id) ? form.departments.delete(d.id) : form.departments.add(d.id)" />
            {{ d.name }}
          </label>
          <label class="check"><input v-model="form.club_wide" type="checkbox" /> {{ t("homepage.coaches.clubWide") }}</label>
        </fieldset>
        <div class="actions"><button class="primary" type="submit" :disabled="busy || (!form.departments.size && !form.club_wide)">{{ t("common.save") }}</button></div>
      </form>
      <h3>{{ t("homepage.coaches.active") }}</h3>
      <p v-if="!coaches.length" class="muted">{{ t("homepage.coaches.none") }}</p>
      <div v-for="c in coaches" :key="c.member_id" class="link-row">
        <strong>{{ c.name }}</strong>
        <span class="muted grow">
          {{ [...c.departments.map((d) => d.name), c.club_wide ? t("homepage.coaches.clubWideShort") : ""].filter(Boolean).join(", ") }}
          <template v-if="!c.active"> · {{ t("homepage.coaches.inactive") }}</template>
        </span>
        <button type="button" @click="choose(c.member_id)">{{ t("common.edit") }}</button>
        <button type="button" class="danger" @click="removing = c">{{ t("homepage.coaches.remove") }}</button>
      </div>
      <div v-if="removing" class="note warn">
        <p>{{ t("homepage.coaches.confirmRemove", [removing.name]) }}</p>
        <div class="actions">
          <button type="button" class="danger" :disabled="busy" @click="remove">{{ t("homepage.coaches.remove") }}</button>
          <button type="button" @click="removing = null">{{ t("common.cancel") }}</button>
        </div>
      </div>
    </section>
    <section class="card stack">
      <h2>{{ t("coachLinks.title") }}</h2>
      <CoachLinks ref="links" />
    </section>
  </div>
</template>

<style scoped>
.departments {
  min-width: 0;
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
