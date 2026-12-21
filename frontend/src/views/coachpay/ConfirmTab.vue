<script setup lang="ts">
// Sessions coaches added on their phone (a match, an extra training: not in the plan) are paid only once the board
// confirmed them. Tick them and confirm or reject; a decision can be taken back while no final run paid the session.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import { formatDay } from "../../dates";
import { hours, type ConfirmRow } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const state = ref<"open" | "decided" | "all">("open");
const rows = ref<ConfirmRow[]>([]);
const chosen = ref<number[]>([]);
const note = ref("");

async function load(): Promise<void> {
  rows.value = (await api.get<{ items: ConfirmRow[] }>("/coachpay/confirmations", { state: state.value })).items;
  chosen.value = chosen.value.filter((id) => rows.value.some((r) => r.session_id === id));
}
onMounted(() => run(load));
watch(state, () => run(load));

const decide = (to: "confirmed" | "rejected" | "open", ids = chosen.value) =>
  run(async () => {
    await api.post("/coachpay/confirmations", { session_ids: ids, state: to, note: note.value });
    chosen.value = [];
    note.value = "";
    await load();
  });
</script>

<template>
  <div class="stack">
    <p class="muted small">{{ t("coachpay.confirm.intro") }}</p>
    <ErrorNote :error="error" />
    <label class="field narrow">
      <span>{{ t("coachpay.confirm.show") }}</span>
      <select v-model="state">
        <option value="open">{{ t("coachpay.confirm.states.open") }}</option>
        <option value="decided">{{ t("coachpay.confirm.decided") }}</option>
        <option value="all">{{ t("coachpay.confirm.all") }}</option>
      </select>
    </label>
    <p v-if="!rows.length" class="card muted">{{ t("coachpay.confirm.none") }}</p>
    <ul v-else class="cards">
      <li v-for="r in rows" :key="r.session_id" class="card row">
        <label class="check">
          <input v-model="chosen" type="checkbox" :value="r.session_id" :disabled="r.paid" :aria-label="`${r.group} ${formatDay(r.day, locale)}`" />
        </label>
        <div class="grow">
          <strong>{{ formatDay(r.day, locale) }} · {{ r.group }}</strong>
          <span>{{ r.start_time }}–{{ r.end_time }} ({{ hours(r.minutes) }}){{ r.place ? ` · ${r.place}` : "" }}</span>
          <span class="muted small">{{ t("coachpay.confirm.addedBy", [r.added_by || "–"]) }} · {{ t("coachpay.confirm.leaders", [r.leaders.join(", ") || "–"]) }}</span>
          <span v-if="r.note" class="muted small">{{ r.note }}</span>
        </div>
        <span class="badge" :class="r.state">{{ t(`coachpay.confirm.states.${r.state}`) }}<template v-if="r.paid"> · {{ t("coachpay.confirm.paid") }}</template></span>
      </li>
    </ul>
    <p v-if="rows.length && !can('coachpay.confirm')" class="muted small">{{ t("coachpay.confirm.boardOnly") }}</p>
    <div v-if="rows.length && can('coachpay.confirm')" class="card stack">
      <label class="field">
        <span>{{ t("coachpay.confirm.note") }}</span>
        <input v-model="note" maxlength="500" />
      </label>
      <div class="actions">
        <button type="button" class="primary" :disabled="busy || !chosen.length" @click="decide('confirmed')">{{ t("coachpay.confirm.confirm", chosen.length) }}</button>
        <button type="button" class="danger" :disabled="busy || !chosen.length" @click="decide('rejected')">{{ t("coachpay.confirm.reject", chosen.length) }}</button>
        <button v-if="state !== 'open'" type="button" :disabled="busy || !chosen.length" @click="decide('open')">{{ t("coachpay.confirm.undo") }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.narrow {
  max-width: 260px;
}
.small {
  font-size: 0.88rem;
}
.cards {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 8px;
}
.row {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.grow {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.badge {
  white-space: nowrap;
  font-size: 0.85rem;
  padding: 2px 8px;
  border-radius: 10px;
  background: var(--panel2);
}
.badge.confirmed {
  color: var(--accent-text, var(--accent));
}
.badge.rejected {
  color: var(--warn);
}
</style>
