<script setup lang="ts">
// Honour a member: kind, occasion with the years, day and reason; an honorary membership may also exempt from fees.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { todayIso } from "../../dates";
import { modules } from "../../modules";
import { can } from "../../session";
import type { MemberHit } from "../../types";
import type { Honour, HonourType, Prefill } from "./types";

const props = defineProps<{ types: HonourType[]; prefill: Prefill | null }>();
const emit = defineEmits<{ saved: [honour: Honour]; cancel: [] }>();
const { t } = useI18n();
const { error, busy, run } = useAction();
const blank = () => ({ member_id: 0, name: "", type_id: 0, occasion: "anniversary" as Prefill["occasion"], years: "" as number | "", honoured_on: todayIso(), reason: "", fee_exempt: false });
const form = ref(blank());
watch(
  () => props.prefill,
  (p) => {
    form.value = blank();
    if (p) Object.assign(form.value, { member_id: p.member_id, name: p.name, occasion: p.occasion, years: p.years ?? "", type_id: p.type_id ?? 0 });
  },
  { immediate: true },
);
const active = computed(() => props.types.filter((x) => x.active || x.id === form.value.type_id));
const chosen = computed(() => props.types.find((x) => x.id === form.value.type_id));
function pick(m: MemberHit): void {
  form.value.member_id = m.id;
  form.value.name = `${m.first_name} ${m.last_name}`;
}
const save = () =>
  run(async () => {
    const f = form.value;
    const h = await api.post<Honour>("/honours", {
      member_id: f.member_id, type_id: f.type_id, occasion: f.occasion, years: f.years === "" ? null : f.years, honoured_on: f.honoured_on,
      reason: f.reason, fee_exempt: Boolean(chosen.value?.fee_exempt && f.fee_exempt),
    });
    emit("saved", h);
    form.value = blank();
  });
</script>

<template>
  <form class="card stack" @submit.prevent="save">
    <h2>{{ t("honours.form.title") }}</h2>
    <ErrorNote :error="error" />
    <MemberPicker v-if="!prefill" :label="t('honours.form.member')" @pick="pick" />
    <p v-if="form.member_id" class="wrap"><strong>{{ form.name }}</strong></p>
    <div class="fields">
      <label class="field">
        <span>{{ t("honours.form.type") }}</span>
        <select v-model.number="form.type_id" required>
          <option :value="0" disabled>–</option>
          <option v-for="x in active" :key="x.id" :value="x.id">{{ x.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("honours.form.occasion") }}</span>
        <select v-model="form.occasion">
          <option v-for="o in ['anniversary', 'birthday', 'other']" :key="o" :value="o">{{ t(`honours.occasions.${o}`) }}</option>
        </select>
      </label>
      <label v-if="form.occasion !== 'other'" class="field">
        <span>{{ form.occasion === "birthday" ? t("honours.form.age") : t("honours.form.years") }}</span>
        <input v-model.number="form.years" type="number" min="1" max="150" required />
      </label>
      <label class="field"><span>{{ t("honours.form.day") }}</span><input v-model="form.honoured_on" type="date" required /></label>
    </div>
    <label class="field"><span>{{ t("honours.form.reason") }}</span><textarea v-model="form.reason" rows="2" maxlength="500" /></label>
    <label v-if="chosen?.fee_exempt && modules.fees && can('fees')" class="check"><input v-model="form.fee_exempt" type="checkbox" /> {{ t("honours.form.feeExempt") }}</label>
    <p v-else-if="chosen?.fee_exempt" class="muted small">{{ t("honours.form.feeExemptOther") }}</p>
    <div class="actions">
      <button type="submit" class="primary" :disabled="busy || !form.member_id || !form.type_id">{{ t("honours.form.save") }}</button>
      <button type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </form>
</template>

<style scoped>
.wrap {
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
</style>
