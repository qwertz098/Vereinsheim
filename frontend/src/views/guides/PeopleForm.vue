<script setup lang="ts">
// Who a guided procedure is about: on the leaving side, the joining side, or both. Coaches: one person a side; the
// board: any number. Somebody who is no member yet can be added right here, with the few details that are needed.
import { computed, nextTick, reactive, ref, useTemplateRef } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { todayIso } from "../../dates";
import { EMAIL_PATTERN, PHONE_PATTERN } from "../../publicLink";
import type { MemberHit } from "../../types";
import type { Kind, Person } from "./types";

type Side = "leaving" | "joining";
const props = defineProps<{ kind: Kind; submit: string; busy: boolean; leaving?: Person[]; joining?: Person[]; lockLeaving?: boolean }>();
const emit = defineEmits<{ save: [people: Record<Side, number[]>]; cancel: [] }>();
const { t } = useI18n();
const chosen = reactive<Record<Side, Person[]>>({ leaving: [...(props.leaving ?? [])], joining: [...(props.joining ?? [])] });
const sides = computed<Side[]>(() => (props.kind === "coach_new" ? ["joining"] : ["leaving", "joining"]));
const many = computed(() => props.kind === "board_change");
const go = useTemplateRef<HTMLButtonElement>("go");
const taken = computed(() => [...chosen.leaving, ...chosen.joining].map((p) => p.member_id));
const needed = computed<Side | null>(() => (props.kind === "coach_new" ? "joining" : props.kind === "coach_change" ? "leaving" : null));
const ready = computed(() => !needed.value || chosen[needed.value].length > 0);

// who hands over may have left the club already, who takes over may join only later
const search = async (side: Side, q: string): Promise<{ items: MemberHit[] }> => {
  const found = await api.get<{ items: MemberHit[] }>("/members/search", { q, limit: 12, current_only: false });
  return { items: found.items.filter((m) => m.status !== "withdrawn" && (side === "leaving" || m.status !== "left")) };
};
const pick = (side: Side, m: { id: number; first_name: string; last_name: string }) => {
  chosen[side].push({ member_id: m.id, name: `${m.first_name} ${m.last_name}` });
  // the search field goes when one person is enough
  if (!many.value) void nextTick(() => go.value?.focus({ preventScroll: true }));
};

const blank = () => ({ first_name: "", last_name: "", email: "", phone: "", birth_date: "", joined_on: todayIso() });
const adding = ref(false);
const fresh = reactive(blank());
const { error, busy: saving, run } = useAction();
async function add(): Promise<void> {
  const m = await run(() => api.post<{ id: number; first_name: string; last_name: string }>("/members", { ...fresh, birth_date: fresh.birth_date || null }));
  if (!m) return;
  pick("joining", m);
  adding.value = false;
  Object.assign(fresh, blank());
}
const save = () => emit("save", { leaving: chosen.leaving.map((p) => p.member_id), joining: chosen.joining.map((p) => p.member_id) });
</script>

<template>
  <div class="stack">
    <div class="sides">
      <section v-for="side in sides" :key="side" class="stack" :aria-label="t(`guides.people.${kind}.${side}`)">
        <h3>{{ t(`guides.people.${kind}.${side}`) }}</h3>
        <ul v-if="chosen[side].length" class="people">
          <li v-for="p in chosen[side]" :key="p.member_id">
            <span>{{ p.name }}</span>
            <button v-if="!(side === 'leaving' && lockLeaving)" type="button" :aria-label="t('guides.people.remove', [p.name])" @click="chosen[side] = chosen[side].filter((x) => x !== p)">{{ t("common.remove") }}</button>
          </li>
        </ul>
        <template v-if="many || !chosen[side].length">
          <MemberPicker :label="t('guides.people.search')" :exclude="taken" :search="(q) => search(side, q)" @pick="(m) => pick(side, m)" />
          <p v-if="side !== needed" class="muted hint">{{ t(`guides.people.${kind}.optional`) }}</p>
          <button v-if="side === 'joining' && !adding" type="button" @click="adding = true">{{ t("guides.people.addNew") }}</button>
        </template>
      </section>
    </div>
    <form v-if="adding" class="inline-box stack" @submit.prevent="add">
      <h3>{{ t("guides.people.addNew") }}</h3>
      <p class="muted">{{ t("guides.people.addNote") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("members.firstName") }}</span><input v-model="fresh.first_name" required maxlength="200" /></label>
        <label class="field"><span>{{ t("members.lastName") }}</span><input v-model="fresh.last_name" required maxlength="200" /></label>
        <label class="field"><span>{{ t("members.joinedOn") }}</span><input v-model="fresh.joined_on" type="date" required /></label>
        <label class="field"><span>{{ t("members.birthDate") }}</span><input v-model="fresh.birth_date" type="date" /></label>
        <label class="field"><span>{{ t("members.email") }}</span><input v-model="fresh.email" type="email" :pattern="EMAIL_PATTERN" maxlength="254" /></label>
        <label class="field"><span>{{ t("members.phone") }}</span><input v-model="fresh.phone" type="tel" maxlength="40" :pattern="PHONE_PATTERN" :title="t('join.phoneHint')" /></label>
      </div>
      <ErrorNote :error="error" />
      <div class="actions">
        <button class="primary" type="submit" :disabled="saving">{{ t("guides.people.addSave") }}</button>
        <button type="button" @click="adding = false">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <div v-if="!adding" class="actions">
      <button ref="go" class="primary" type="button" :disabled="busy || !ready" @click="save">{{ submit }}</button>
      <button type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </div>
</template>

<style scoped>
.sides {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr));
  gap: 16px;
}
h3 {
  margin: 0;
  font-size: 1rem;
}
.people {
  list-style: none;
  margin: 0;
  padding: 0;
}
.people li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  overflow-wrap: anywhere;
}
.hint {
  font-size: 0.85rem;
}
</style>
