<script setup lang="ts">
// One donation: who gave (a member, a known donor or a new external donor), money (with the way it came), in kind
// (exact description, value, origin, how it was valued) or an expense waiver with its prerequisites. From a row of a
// bank statement the amount and day are the bank's; a row that looks like a membership fee needs a confirmation.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import SearchSelect from "../../components/SearchSelect.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money, toMinor } from "../../money";
import type { MemberHit } from "../../types";
import type { BankRow, Donation, Donor, Kind } from "./types";

const props = defineProps<{ donation?: Donation | null; bankRow?: BankRow | null }>();
const emit = defineEmits<{ saved: []; cancel: [] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const donors = ref<Donor[]>([]);
const who = ref<"member" | "donor" | "new">(props.donation ? "donor" : "member");
const memberId = ref<number | null>(null);
const memberName = ref("");
const donorId = ref<number | null>(props.donation?.donor_id ?? null);
const fresh = ref({ name: "", street: "", postcode: "", city: "" });
const suggestion = ref(""); // a guess from the sender's name, to be checked
const d = props.donation;
const form = ref({
  kind: (d?.kind ?? "money") as Kind,
  received_on: d?.received_on ?? props.bankRow?.booked_on ?? todayIso(),
  amount: d ? fromMinor(d.amount) : props.bankRow ? fromMinor(props.bankRow.amount) : "",
  way: d?.way ?? "transfer",
  description: d?.description ?? "",
  origin: d?.origin ?? "",
  valuation: d?.valuation ?? "",
  valuation_documents: d?.valuation_documents ?? false,
  claim_basis: d?.claim_basis ?? "statute",
  claim_granted_on: d?.claim_granted_on ?? "",
  claim_due_on: d?.claim_due_on ?? "",
  claim_regular: d?.claim_regular ?? false,
  claim_earnest: !!d && d.kind === "expense",
  club_able: !!d && d.kind === "expense",
  note: d?.note ?? (props.bankRow?.remittance.slice(0, 500) ?? ""),
  confirm_not_fee: false,
});
const fixed = computed(() => !!props.bankRow || !!d?.from_bank);
const options = computed(() => donors.value.filter((x) => !x.anonymised).map((x) => ({ id: x.id, label: x.name + (x.city ? ` (${x.city})` : "") })));

onMounted(() =>
  run(async () => {
    donors.value = (await api.get<{ items: Donor[] }>("/donations/donors")).items;
    const row = props.bankRow;
    if (!row) return;
    fresh.value.name = row.counterparty;
    const { donors: known, members } = row;
    who.value = known.length ? "donor" : members.length ? "member" : "new";
    const names = [...known, ...members].map((x) => x.name);
    if (names.length === 1) {
      suggestion.value = t("donations.form.suggestion", names);
      if (known[0]) donorId.value = known[0].id;
      else if (members[0]) pickHit(members[0].id, members[0].name);
    } else if (names.length) suggestion.value = t("donations.form.suggestions", [names.join(", ")]);
  }),
);

function pickHit(id: number, name: string): void {
  memberId.value = id;
  memberName.value = name;
}
const pick = (m: MemberHit) => pickHit(m.id, `${m.first_name} ${m.last_name}`);

async function save(): Promise<void> {
  const f = form.value;
  const amount = toMinor(String(f.amount));
  const done = await run(async () => {
    let donor: Record<string, number> = {};
    if (who.value === "member" && memberId.value) donor = { member_id: memberId.value };
    else if (who.value === "donor" && donorId.value) donor = { donor_id: donorId.value };
    else if (who.value === "new" && fresh.value.name.trim()) {
      const added = await api.post<Donor>("/donations/donors", fresh.value);
      donor = { donor_id: added.id };
      // if the donation is refused, saving again must not add the donor once more
      donors.value.push(added);
      donorId.value = added.id;
      who.value = "donor";
    }
    const body: Record<string, unknown> = { ...donor, ...f, amount: amount ?? 0 };
    for (const key of ["claim_granted_on", "claim_due_on"]) if (!body[key]) delete body[key];
    if (f.kind !== "expense") delete body.claim_basis;
    if (f.kind !== "in_kind") delete body.origin;
    if (props.bankRow) body.import_entry_id = props.bankRow.id;
    else delete body.confirm_not_fee;
    if (d) {
      delete body.confirm_not_fee;
      await api.put(`/donations/${d.id}`, body);
    } else await api.post("/donations", body);
    return true;
  });
  if (done) emit("saved");
}
</script>

<template>
  <form class="card stack" @submit.prevent="save">
    <ErrorNote :error="error" />
    <p v-if="bankRow" class="note">
      {{ t("donations.form.fromBank", [formatDay(bankRow.booked_on, locale), money(bankRow.amount, locale, bankRow.currency), bankRow.counterparty]) }}
      <span class="muted small block">{{ bankRow.remittance }}</span>
    </p>
    <fieldset class="choice">
      <legend>{{ t("donations.form.who") }}</legend>
      <label class="check"><input v-model="who" type="radio" value="member" /> {{ t("donations.form.member") }}</label>
      <label class="check"><input v-model="who" type="radio" value="donor" /> {{ t("donations.form.knownDonor") }}</label>
      <label class="check"><input v-model="who" type="radio" value="new" /> {{ t("donations.form.newDonor") }}</label>
    </fieldset>
    <p v-if="suggestion" class="note">{{ suggestion }}</p>
    <template v-if="who === 'member'">
      <MemberPicker :label="t('donations.form.member')" @pick="pick" />
      <p v-if="memberName" class="small">{{ t("donations.form.chosen", [memberName]) }}</p>
    </template>
    <SearchSelect v-else-if="who === 'donor'" v-model="donorId" :options="options" :label="t('donations.form.knownDonor')" />
    <div v-else class="fields">
      <label class="field"><span>{{ t("donations.donors.name") }}</span><input v-model="fresh.name" maxlength="200" required /></label>
      <label class="field"><span>{{ t("donations.settings.street") }}</span><input v-model="fresh.street" maxlength="200" /></label>
      <label class="field"><span>{{ t("donations.settings.postcode") }}</span><input v-model="fresh.postcode" maxlength="20" /></label>
      <label class="field"><span>{{ t("donations.settings.city") }}</span><input v-model="fresh.city" maxlength="200" /></label>
    </div>
    <div class="fields">
      <label class="field">
        <span>{{ t("donations.kind") }}</span>
        <select v-model="form.kind" :disabled="fixed">
          <option v-for="k in ['money', 'in_kind', 'expense']" :key="k" :value="k">{{ t(`donations.kinds.${k}`) }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ form.kind === "expense" ? t("donations.form.waivedOn") : t("donations.form.day") }}</span>
        <input v-model="form.received_on" type="date" required :disabled="fixed" />
      </label>
      <label class="field">
        <span>{{ form.kind === "in_kind" ? t("donations.form.value") : t("donations.amount") }}</span>
        <input v-model="form.amount" inputmode="decimal" required :disabled="fixed" />
      </label>
      <label v-if="form.kind === 'money'" class="field">
        <span>{{ t("donations.form.way") }}</span>
        <select v-model="form.way" :disabled="fixed">
          <option v-for="w in ['transfer', 'cash', 'debit', 'other']" :key="w" :value="w">{{ t(`donations.ways.${w}`) }}</option>
        </select>
      </label>
    </div>
    <template v-if="form.kind === 'in_kind'">
      <label class="field"><span>{{ t("donations.form.description") }}</span><textarea v-model="form.description" maxlength="1000" rows="2" required /></label>
      <fieldset class="choice">
        <legend>{{ t("donations.form.origin") }}</legend>
        <label v-for="o in ['private', 'business', 'unknown']" :key="o" class="check"><input v-model="form.origin" type="radio" :value="o" required /> {{ t(`donations.origins.${o}`) }}</label>
      </fieldset>
      <label class="field"><span>{{ t("donations.form.valuation") }}</span><input v-model="form.valuation" maxlength="1000" /></label>
      <label class="check"><input v-model="form.valuation_documents" type="checkbox" /> {{ t("donations.form.documents") }}</label>
      <p class="muted small">{{ t("donations.form.inKindHint") }}</p>
    </template>
    <template v-if="form.kind === 'expense'">
      <label class="field"><span>{{ t("donations.form.expenseWhat") }}</span><input v-model="form.description" maxlength="1000" /></label>
      <div class="fields">
        <label class="field">
          <span>{{ t("donations.form.basis") }}</span>
          <select v-model="form.claim_basis">
            <option value="statute">{{ t("donations.bases.statute") }}</option>
            <option value="contract">{{ t("donations.bases.contract") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("donations.form.grantedOn") }}</span><input v-model="form.claim_granted_on" type="date" required /></label>
        <label class="field"><span>{{ t("donations.form.dueOn") }}</span><input v-model="form.claim_due_on" type="date" required /></label>
      </div>
      <label class="check"><input v-model="form.claim_regular" type="checkbox" /> {{ t("donations.form.regular") }}</label>
      <label class="check"><input v-model="form.claim_earnest" type="checkbox" /> {{ t("donations.form.earnest") }}</label>
      <label class="check"><input v-model="form.club_able" type="checkbox" /> {{ t("donations.form.able") }}</label>
      <p class="muted small">{{ t("donations.form.expenseHint") }}</p>
    </template>
    <label class="field"><span>{{ t("donations.note") }}</span><input v-model="form.note" maxlength="500" /></label>
    <template v-if="bankRow?.maybe_fee">
      <p class="note warn">{{ t("donations.form.maybeFee") }}</p>
      <label class="check"><input v-model="form.confirm_not_fee" type="checkbox" /> {{ t("donations.form.notFee") }}</label>
    </template>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </form>
</template>

<style scoped>
.choice {
  border: 0;
  padding: 0;
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
}
.choice legend {
  font-weight: 600;
  margin-bottom: 4px;
}
.block {
  display: block;
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
</style>
