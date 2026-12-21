<script setup lang="ts">
// Settings of the halls: the federal state whose school holidays close facilities, the usual lending days, coaches'
// requests through their link and how far ahead, the usual key deposit.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { fromMinor, toMinor } from "../../money";

interface Settings {
  state: string;
  lending_days: number;
  coach_requests: boolean;
  request_days: number;
  key_deposit: number | null;
  states: string[];
  currency: string;
}

const { t } = useI18n();
const cfg = ref<Settings | null>(null);
const deposit = ref("");
const { error, busy, done, run } = useAction();

function take(s: Settings): void {
  cfg.value = s;
  deposit.value = s.key_deposit === null ? "" : fromMinor(s.key_deposit);
}

const save = () =>
  run(async () => {
    const c = cfg.value!;
    const value = deposit.value.trim() ? toMinor(deposit.value) : null;
    take(
      await api.patch<Settings>("/facilities/settings", {
        state: c.state, lending_days: c.lending_days, coach_requests: c.coach_requests, request_days: c.request_days,
        ...(value === null ? { clear_deposit: true } : { key_deposit: value }),
      }),
    );
  });

onMounted(() => run(async () => take(await api.get<Settings>("/facilities/settings"))));
</script>

<template>
  <form v-if="cfg" class="card stack" @submit.prevent="save">
    <ErrorNote :error="error" />
    <label class="field">
      <span>{{ t("facilities.stateSetting") }}</span>
      <input v-model="cfg.state" list="fac-states" maxlength="20" />
    </label>
    <datalist id="fac-states"><option v-for="s in cfg.states" :key="s" :value="s" /></datalist>
    <p class="muted">{{ t("facilities.stateIntro") }}</p>
    <div class="fields">
      <label class="field"><span>{{ t("facilities.lendingDays") }}</span><input v-model.number="cfg.lending_days" type="number" min="1" max="366" required /></label>
      <label class="field"><span>{{ t("facilities.keyDeposit", [cfg.currency]) }}</span><input v-model="deposit" inputmode="decimal" /></label>
    </div>
    <label class="check"><input v-model="cfg.coach_requests" type="checkbox" /> {{ t("facilities.coachRequests") }}</label>
    <label v-if="cfg.coach_requests" class="field"><span>{{ t("facilities.requestDays") }}</span><input v-model.number="cfg.request_days" type="number" min="1" max="730" required /></label>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="done" class="muted" role="status">{{ t("common.saved") }}</span>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>
