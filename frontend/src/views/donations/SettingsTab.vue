<script setup lang="ts">
// The club's tax data for receipts: issuer and address, tax office and number, the latest notice (exemption notice
// or § 60a AO notice) with its date, the purposes; who signs; receipts made by machine (the tax office told, the
// signature drawn once). Shows until when the notice allows receipts (§ 63 Abs. 5 AO).
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import { useAction } from "../../composables";
import NoticeState from "./NoticeState.vue";
import type { Settings } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const saved = ref(false);
const current = ref<Settings | null>(null);
const drawing = ref(false);
const signature = ref<Signature | null>(null);
const form = ref({
  issuer_name: "",
  issuer_street: "",
  issuer_postcode: "",
  issuer_city: "",
  tax_office: "",
  tax_number: "",
  notice_kind: "exemption" as Settings["notice_kind"],
  notice_date: "",
  notice_period: "",
  purposes: "",
  fees_not_deductible: true,
  place: "",
  signer_name: "",
  signer_role: "",
  machine: false,
  machine_notified_on: "",
  warn_days: 180,
});

function take(s: Settings): void {
  current.value = s;
  form.value = {
    issuer_name: s.issuer_name,
    issuer_street: s.issuer_street,
    issuer_postcode: s.issuer_postcode,
    issuer_city: s.issuer_city,
    tax_office: s.tax_office,
    tax_number: s.tax_number,
    notice_kind: s.notice_kind,
    notice_date: s.notice_date ?? "",
    notice_period: s.notice_period,
    purposes: s.purposes,
    fees_not_deductible: s.fees_not_deductible,
    place: s.place,
    signer_name: s.signer_name,
    signer_role: s.signer_role,
    machine: s.machine,
    machine_notified_on: s.machine_notified_on ?? "",
    warn_days: s.warn_days,
  };
  drawing.value = false;
  signature.value = null;
}
onMounted(() => run(async () => take(await api.get<Settings>("/donations/settings"))));

const save = () =>
  run(async () => {
    const { notice_date, machine_notified_on, ...rest } = form.value;
    const body: Record<string, unknown> = { ...rest };
    if (notice_date) body.notice_date = notice_date;
    if (machine_notified_on) body.machine_notified_on = machine_notified_on;
    if (drawing.value && signature.value && "strokes" in signature.value) body.facsimile = signature.value;
    take(await api.patch<Settings>("/donations/settings", body));
    saved.value = true;
  });
const clearSignature = () =>
  run(async () => {
    take(await api.patch<Settings>("/donations/settings", { machine: false, clear_facsimile: true }));
  });
</script>

<template>
  <form v-if="current" class="card stack" @submit.prevent="save" @input="saved = false">
    <ErrorNote :error="error" />
    <NoticeState :settings="current" />
    <p class="muted small">{{ t("donations.settings.intro") }}</p>
    <h2>{{ t("donations.settings.issuer") }}</h2>
    <div class="fields">
      <label class="field"><span>{{ t("donations.settings.issuerName") }}</span><input v-model="form.issuer_name" maxlength="200" :placeholder="current.issuer_name_shown" /></label>
      <label class="field"><span>{{ t("donations.settings.street") }}</span><input v-model="form.issuer_street" maxlength="200" /></label>
      <label class="field"><span>{{ t("donations.settings.postcode") }}</span><input v-model="form.issuer_postcode" maxlength="20" /></label>
      <label class="field"><span>{{ t("donations.settings.city") }}</span><input v-model="form.issuer_city" maxlength="200" /></label>
    </div>
    <h2>{{ t("donations.settings.tax") }}</h2>
    <div class="fields">
      <label class="field"><span>{{ t("donations.settings.taxOffice") }}</span><input v-model="form.tax_office" maxlength="200" /></label>
      <label class="field"><span>{{ t("donations.settings.taxNumber") }}</span><input v-model="form.tax_number" maxlength="40" /></label>
      <label class="field">
        <span>{{ t("donations.settings.noticeKind") }}</span>
        <select v-model="form.notice_kind">
          <option value="exemption">{{ t("donations.settings.kinds.exemption") }}</option>
          <option value="60a">{{ t("donations.settings.kinds.60a") }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t("donations.settings.noticeDate") }}</span><input v-model="form.notice_date" type="date" /></label>
      <label v-if="form.notice_kind === 'exemption'" class="field"><span>{{ t("donations.settings.noticePeriod") }}</span><input v-model="form.notice_period" maxlength="60" placeholder="2021 bis 2023" /></label>
    </div>
    <label class="field">
      <span>{{ t("donations.settings.purposes") }}</span>
      <input v-model="form.purposes" maxlength="500" placeholder="des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO)" />
    </label>
    <p class="muted small">{{ t("donations.settings.purposesHint") }}</p>
    <label class="check"><input v-model="form.fees_not_deductible" type="checkbox" /> {{ t("donations.settings.feesNotDeductible") }}</label>
    <h2>{{ t("donations.settings.signing") }}</h2>
    <div class="fields">
      <label class="field"><span>{{ t("donations.settings.place") }}</span><input v-model="form.place" maxlength="200" :placeholder="form.issuer_city" /></label>
      <label class="field"><span>{{ t("donations.settings.signerName") }}</span><input v-model="form.signer_name" maxlength="200" /></label>
      <label class="field"><span>{{ t("donations.settings.signerRole") }}</span><input v-model="form.signer_role" maxlength="200" /></label>
      <label class="field"><span>{{ t("donations.settings.warnDays") }}</span><input v-model.number="form.warn_days" type="number" min="0" max="730" /></label>
    </div>
    <h2>{{ t("donations.settings.machine") }}</h2>
    <p class="muted small">{{ t("donations.settings.machineHint") }}</p>
    <label class="check"><input v-model="form.machine" type="checkbox" /> {{ t("donations.settings.machineOn") }}</label>
    <label class="field narrow"><span>{{ t("donations.settings.machineNotified") }}</span><input v-model="form.machine_notified_on" type="date" /></label>
    <p class="muted small">{{ current.has_facsimile ? t("donations.settings.signatureStored") : t("donations.settings.signatureNone") }}</p>
    <div v-if="drawing">
      <SignaturePad v-model="signature" :label="t('donations.settings.signature')" />
    </div>
    <div class="actions">
      <button v-if="!drawing" type="button" @click="drawing = true">{{ t("donations.settings.draw") }}</button>
      <button v-if="current.has_facsimile" type="button" class="danger" :disabled="busy" @click="clearSignature">{{ t("donations.settings.clearSignature") }}</button>
    </div>
    <div class="actions">
      <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.narrow {
  max-width: 260px;
}
.small {
  font-size: 0.88rem;
}
</style>
