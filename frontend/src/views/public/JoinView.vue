<script setup lang="ts">
// The sign-up page of a personal link (/join#<token>). It shows nothing about members: only the club, the texts and
// the mandate wording (or, without direct debit, how fees are paid); what is entered goes to the board, nothing comes
// back.
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ConsentTexts, { type PublicText } from "../../components/ConsentTexts.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import { useAction } from "../../composables";
import { todayIso } from "../../dates";
import { currentLocale } from "../../i18n";
import { loadPortalTexts, portalHtml } from "../../portalTexts";
import { EMAIL_PATTERN, PHONE_PATTERN, forgetLink, linkToken, loadDraft, saveDraft } from "../../publicLink";

interface Page {
  club: string;
  texts: PublicText[];
  mandate: { creditor_name: string; creditor_address: string; creditor_id: string; mandate_text: string } | null;
  /** without direct debit: pay by transfer after a payment request (agreed instead of a mandate) */
  payment: { text: string; currency: string } | null;
  sepa: boolean;
  whatsapp: { adult: string; guardian: string } | null;
}

const KIND = "join";
const { t } = useI18n();
const token = linkToken(KIND, useRouter());
const page = ref<Page | null>(null);
const state = ref<"loading" | "form" | "sent" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const { error, busy, run } = useAction();
const draft = reactive({
  person: { first_name: "", last_name: "", birth_date: "", gender: "", street: "", postcode: "", city: "", country: "DE", phone: "", email: "" },
  guardian: { name: "", phone: "", email: "" },
  bank: { account_holder: "", iban: "", mandate_agreed: false, details: "", payment_agreed: false },
  joinOn: "",
  message: "",
  whatsapp: false,
  signature: null as Signature | null,
  // who signs: an adult signs for themselves (prefilled); for a child a guardian, or someone else by name
  signer: "",
  signerOther: false,
  place: "",
  // the mandate needs the account holder's signature: the signer, or the account holder signs here too
  holderIsSigner: true,
  holderSignature: null as Signature | null,
});
Object.assign(draft, loadDraft<typeof draft>(KIND) ?? {});
watch(draft, () => saveDraft(KIND, draft), { deep: true });
const answers = reactive<Record<number, boolean | null>>({});
// Plain names for inputs the server may refuse (see ErrorNote).
const labels = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {};
  for (const k of ["first_name", "last_name", "birth_date", "street", "postcode", "city", "country", "phone", "email"])
    out[`person.${k}`] = t(`members.${{ first_name: "firstName", last_name: "lastName", birth_date: "birthDate" }[k] ?? k}`);
  for (const k of ["name", "phone", "email"]) out[`person.contacts.0.${k}`] = `${t("join.guardian")}: ${t(`members.${k}`)}`;
  Object.assign(out, {
    account_holder: t("members.accountHolder"), iban: t("members.iban"), account_details: t("members.accountDetails"),
    payment_agreed: t("join.paymentTitle"), wants_to_join_on: t("join.joinOn"), message: t("join.message"),
    signed_by: t("join.signer"), place: t("join.place"), whatsapp: "WhatsApp", signature: t("join.sign"), holder_signature: t("join.holderSign"),
  });
  return out;
});
const fullName = () => `${draft.person.first_name} ${draft.person.last_name}`.trim();
// the name under the signature: an adult's own name, a guardian's, or one typed in
const signerName = computed(() => {
  if (!isChild()) return draft.signer.trim() || fullName();
  return draft.signerOther ? draft.signer.trim() : draft.guardian.name.trim();
});
// an adult's own name, kept in step with the name fields until changed by hand
watch(fullName, (now, before) => {
  if (!isChild() && (!draft.signer || draft.signer === before)) draft.signer = now;
});
const holderName = computed(() => (draft.holderIsSigner ? signerName.value : draft.bank.account_holder));
const isChild = () => {
  if (!draft.person.birth_date) return false;
  const [y, m, d] = draft.person.birth_date.split("-").map(Number) as [number, number, number];
  const [ty, tm, td] = todayIso().split("-").map(Number) as [number, number, number];
  return ty - y - (tm < m || (tm === m && td < d) ? 1 : 0) < 18;
};
const monthAgo = () => {
  const d = new Date(`${todayIso()}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 31);
  return d.toISOString().slice(0, 10);
};

async function load(): Promise<void> {
  state.value = "loading";
  loadError.value = null;
  if (!token) {
    state.value = "invalid";
    return;
  }
  try {
    page.value = await api.post<Page>("/public/join/page", { token });
    for (const text of page.value.texts) if (!(text.id in answers)) answers[text.id] = null;
    state.value = "form";
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      forgetLink(KIND);
      state.value = "invalid";
    } else {
      loadError.value = err;
      state.value = "failed";
    }
  }
}

onMounted(() => {
  void loadPortalTexts();
  void load();
});

async function send(): Promise<void> {
  const { guardian, bank, person } = draft;
  const contacts = isChild() && guardian.name ? [{ kind: "guardian", name: guardian.name, phone: guardian.phone, email: guardian.email }] : [];
  await run(() =>
    api.post("/public/join/submit", {
      token,
      person: { ...person, language: currentLocale(), contacts },
      wants_to_join_on: draft.joinOn || null,
      ...(page.value?.mandate && bank.iban
        ? {
            iban: bank.iban, mandate_agreed: bank.mandate_agreed, account_holder: holderName.value, holder_is_signer: draft.holderIsSigner,
            holder_signature: draft.holderIsSigner ? null : draft.holderSignature,
          }
        : {}),
      // without direct debit: an IBAN (any country) or other account details, and the agreement to pay by transfer
      ...(page.value?.payment
        ? {
            payment_agreed: bank.payment_agreed,
            ...(bank.iban ? { iban: bank.iban } : bank.details ? { account_details: bank.details } : {}),
            ...(bank.iban || bank.details ? { account_holder: bank.account_holder || signerName.value } : {}),
          }
        : {}),
      answers: Object.fromEntries(Object.entries(answers).filter(([, v]) => v !== null)),
      message: draft.message,
      whatsapp: draft.whatsapp,
      signature: draft.signature,
      signed_by: signerName.value,
      place: draft.place || person.city,
    }),
  );
  if (!error.value) {
    forgetLink(KIND);
    state.value = "sent";
  } else if (error.value instanceof ApiError && error.value.code === "consent_outdated") {
    for (const key of Object.keys(answers)) delete answers[Number(key)];
    await load(); // the new texts are shown; the server's text asks to answer them again
  }
}
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("join.invalid") }}</p>
    </div>
    <div v-else-if="state === 'failed'" class="card stack">
      <ErrorNote :error="loadError" />
      <div class="actions"><button class="primary" type="button" @click="load">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="state === 'sent'" class="card">
      <h1>{{ t("join.sentTitle") }}</h1>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
      <div class="prose" v-html="portalHtml('own_join_done')" />
    </div>
    <form v-else-if="page" class="stack" @submit.prevent="send">
      <h1>{{ t("join.title", [page.club]) }}</h1>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
      <div class="muted prose" v-html="portalHtml('own_join_intro')" />
      <section class="card stack">
        <h2>{{ t("members.person") }}</h2>
        <div class="fields">
          <label class="field"><span>{{ t("members.firstName") }}</span><input v-model="draft.person.first_name" required maxlength="200" autocomplete="given-name" /></label>
          <label class="field"><span>{{ t("members.lastName") }}</span><input v-model="draft.person.last_name" required maxlength="200" autocomplete="family-name" /></label>
          <label class="field"><span>{{ t("members.birthDate") }}</span><input v-model="draft.person.birth_date" type="date" required :max="todayIso()" autocomplete="bday" /></label>
          <label class="field">
            <span>{{ t("members.gender") }}</span>
            <select v-model="draft.person.gender">
              <option value="">–</option>
              <option value="f">{{ t("members.genders.f") }}</option>
              <option value="m">{{ t("members.genders.m") }}</option>
              <option value="d">{{ t("members.genders.d") }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("members.street") }}</span><input v-model="draft.person.street" required maxlength="200" autocomplete="street-address" /></label>
          <label class="field"><span>{{ t("members.postcode") }}</span><input v-model="draft.person.postcode" required maxlength="12" autocomplete="postal-code" /></label>
          <label class="field"><span>{{ t("members.city") }}</span><input v-model="draft.person.city" required maxlength="200" autocomplete="address-level2" /></label>
          <label class="field">
            <span>{{ t("members.country") }}</span>
            <input v-model="draft.person.country" required maxlength="2" minlength="2" pattern="[A-Za-z]{2}" autocomplete="country" :title="t('join.countryHint')" />
          </label>
          <label class="field">
            <span>{{ t("members.phone") }}</span>
            <input v-model="draft.person.phone" type="tel" maxlength="40" :pattern="PHONE_PATTERN" :title="t('join.phoneHint')" autocomplete="tel" />
          </label>
          <label class="field"><span>{{ t("members.email") }}</span><input v-model="draft.person.email" type="email" maxlength="254" :pattern="EMAIL_PATTERN" autocomplete="email" /></label>
          <label class="field"><span>{{ t("join.joinOn") }}</span><input v-model="draft.joinOn" type="date" :min="monthAgo()" /></label>
        </div>
      </section>
      <section v-if="isChild()" class="card stack">
        <h2>{{ t("join.guardian") }}</h2>
        <p class="muted">{{ t("join.guardianIntro") }}</p>
        <div class="fields">
          <label class="field"><span>{{ t("members.name") }}</span><input v-model="draft.guardian.name" required maxlength="200" /></label>
          <label class="field"><span>{{ t("members.phone") }}</span><input v-model="draft.guardian.phone" type="tel" maxlength="40" :pattern="PHONE_PATTERN" :title="t('join.phoneHint')" /></label>
          <label class="field"><span>{{ t("members.email") }}</span><input v-model="draft.guardian.email" type="email" maxlength="254" :pattern="EMAIL_PATTERN" /></label>
        </div>
      </section>
      <section v-if="page.mandate" class="card stack">
        <h2>{{ t("join.mandateTitle") }}</h2>
        <p class="muted">{{ t("join.ibanOptional") }}</p>
        <div class="fields">
          <label class="field"><span>{{ t("members.iban") }}</span><input v-model="draft.bank.iban" autocomplete="off" spellcheck="false" maxlength="42" placeholder="DE00 0000 0000 0000 0000 00" /></label>
        </div>
        <label class="check"><input v-model="draft.holderIsSigner" type="checkbox" /> {{ t("join.holderIsSigner") }}</label>
        <p v-if="draft.holderIsSigner" class="muted small">{{ t("join.holderIsSignerHint", [signerName || "…"]) }}</p>
        <label v-else class="field"><span>{{ t("members.accountHolder") }}</span><input v-model="draft.bank.account_holder" :required="!!draft.bank.iban" maxlength="200" /></label>
        <p class="mandate">{{ page.mandate.mandate_text }}</p>
        <p class="mandate">{{ page.mandate.creditor_address
              ? t("join.creditor", [page.mandate.creditor_name, page.mandate.creditor_address, page.mandate.creditor_id])
              : t("join.creditorNoAddress", [page.mandate.creditor_name, page.mandate.creditor_id]) }}</p>
        <label class="check"><input v-model="draft.bank.mandate_agreed" type="checkbox" :required="!!draft.bank.iban" /> {{ t(isChild() ? "join.mandateAgreeGuardian" : "join.mandateAgree") }}</label>
        <div v-if="draft.bank.iban && !draft.holderIsSigner" class="stack">
          <SignaturePad v-model="draft.holderSignature" :label="t('join.holderSign')" :name="draft.bank.account_holder" />
          <p class="muted small">{{ t("join.holderSignHint") }}</p>
        </div>
      </section>
      <section v-if="page.payment" class="card stack">
        <h2>{{ t("join.paymentTitle") }}</h2>
        <p class="mandate">{{ page.payment.text }}</p>
        <label class="check"><input v-model="draft.bank.payment_agreed" type="checkbox" required /> {{ t(isChild() ? "join.paymentAgreeGuardian" : "join.paymentAgree") }}</label>
        <p class="muted">{{ t("join.accountOptional") }}</p>
        <div class="fields">
          <label class="field"><span>{{ t("members.iban") }}</span><input v-model="draft.bank.iban" autocomplete="off" spellcheck="false" maxlength="42" :disabled="!!draft.bank.details" /></label>
          <label class="field">
            <span>{{ t("members.accountDetails") }}</span>
            <input v-model="draft.bank.details" autocomplete="off" spellcheck="false" maxlength="200" :disabled="!!draft.bank.iban" :placeholder="t('members.accountDetailsExample')" />
          </label>
          <label class="field"><span>{{ t("members.accountHolder") }}</span><input v-model="draft.bank.account_holder" maxlength="200" :placeholder="signerName" /></label>
        </div>
      </section>
      <ConsentTexts :texts="page.texts" :answers="answers" />
      <section class="card stack">
        <label v-if="page.whatsapp" class="check"><input v-model="draft.whatsapp" type="checkbox" /> {{ isChild() ? page.whatsapp.guardian : page.whatsapp.adult }}</label>
        <label class="field"><span>{{ t("join.message") }}</span><textarea v-model="draft.message" rows="3" maxlength="2000" /></label>
      </section>
      <section class="card stack">
        <div class="fields">
          <label v-if="!isChild()" class="field">
            <span>{{ t("join.signer") }}</span>
            <input v-model="draft.signer" required maxlength="200" />
          </label>
          <template v-else>
            <label class="field">
              <span>{{ t("join.signer") }}</span>
              <select v-model="draft.signerOther" required>
                <option :value="false">{{ draft.guardian.name || t("join.guardian") }}</option>
                <option :value="true">{{ t("join.signerOther") }}</option>
              </select>
            </label>
            <label v-if="draft.signerOther" class="field"><span>{{ t("join.signerName") }}</span><input v-model="draft.signer" required maxlength="200" /></label>
          </template>
          <label class="field"><span>{{ t("join.place") }}</span><input v-model="draft.place" maxlength="200" :placeholder="draft.person.city" /></label>
        </div>
        <SignaturePad v-model="draft.signature" :label="t(isChild() ? 'join.signGuardian' : 'join.sign')" :name="signerName" />
        <p class="muted small">{{ t((isChild() ? "join.signHintChild" : "join.signHint") + (page.mandate ? "" : "NoMandate"), [fullName() || "…"]) }}</p>
      </section>
      <ErrorNote :error="error" :labels="labels" />
      <div class="actions"><button class="primary" type="submit" :disabled="busy || !draft.signature || !signerName || (!!page.mandate && !!draft.bank.iban && !draft.holderIsSigner && !draft.holderSignature)">{{ t("join.send") }}</button></div>
      <p v-if="!draft.signature" class="muted small">{{ t("join.signFirst") }}</p>
    </form>
  </PublicFrame>
</template>

<style scoped>
.mandate {
  font-size: 0.9rem;
  color: var(--muted);
}
</style>
