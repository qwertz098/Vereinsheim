<script setup lang="ts">
// Sign-ups: personal links for new members, and what came back through them.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { publicBase } from "../../theme";

interface Link {
  id: number;
  label: string;
  created_at: string;
  expires_at: string | null;
  used_at: string | null;
  revoked: boolean;
  path?: string;
}
interface Row {
  id: number;
  display_name: string;
  created_at: string;
  link_label: string;
  member_id: number | null;
  accepted_at: string | null;
}
interface Detail extends Row {
  person: (Record<string, string> & { contacts: { kind: string; name: string; phone: string; email: string }[] }) | null;
  wants_to_join_on: string | null;
  account_holder: string;
  iban_masked: string;
  account_masked: string;
  mandate_agreed: boolean;
  payment_agreed: boolean;
  answers: { id: number; title: string; version: number; current: boolean; agreed: boolean }[];
  message: string;
  possible_duplicates: { id: number; name: string; member_no: string | null; archived: boolean }[];
}
interface Settings {
  prefill_answers: boolean;
  return_fee_clause: boolean;
  keep_days: number;
  prefill_forced: boolean;
}

const { t, d, locale } = useI18n();
const links = ref<Link[]>([]);
const apps = ref<Row[]>([]);
const waiting = ref(0);
const keepDays = ref(90);
const settings = ref<Settings | null>(null);
// "a · b · c" without the gaps of empty values
const joined = (...parts: (string | null | undefined)[]) => parts.filter(Boolean).join(" · ") || "–";
const open = ref<Detail | null>(null);
const label = ref("");
const fresh = ref("");
const freshUntil = ref("");
const joinedOn = ref("");
const { error, busy, run } = useAction();
const linkState = (l: Link) =>
  l.revoked ? "revoked" : l.used_at ? "used" : l.expires_at && l.expires_at < new Date().toISOString() ? "expired" : "open";

async function load(): Promise<void> {
  const [l, a, s] = await Promise.all([
    api.get<{ items: Link[] }>("/portal/links"),
    api.get<{ items: Row[]; waiting: number; keep_days: number }>("/portal/applications"),
    api.get<Settings>("/portal/settings"),
  ]);
  links.value = l.items;
  apps.value = a.items;
  waiting.value = a.waiting;
  keepDays.value = a.keep_days;
  settings.value = s;
}

const create = () =>
  run(async () => {
    const made = await api.post<Link>("/portal/links", { label: label.value });
    fresh.value = `${publicBase()}${made.path}`;
    freshUntil.value = made.expires_at?.slice(0, 10) ?? "";
    label.value = "";
    await load();
  });

const revoke = (l: Link) => run(async () => { await api.post(`/portal/links/${l.id}/revoke`); await load(); });
const forget = (l: Link) =>
  run(async () => {
    await api.del(`/portal/links/${l.id}`);
    await load();
  });
const saveSettings = () =>
  run(async () => {
    if (settings.value) settings.value = await api.patch<Settings>("/portal/settings", { prefill_answers: settings.value.prefill_answers, keep_days: settings.value.keep_days, return_fee_clause: settings.value.return_fee_clause });
  });
const show = (id: number) => run(async () => { open.value = await api.get(`/portal/applications/${id}`); joinedOn.value = open.value?.wants_to_join_on ?? ""; });
const accept = () =>
  run(async () => {
    if (!open.value) return;
    await api.post(`/portal/applications/${open.value.id}/accept`, joinedOn.value ? { joined_on: joinedOn.value } : {});
    await show(open.value.id);
    await load();
  });
const remove = () =>
  run(async () => {
    if (!open.value) return;
    await api.del(`/portal/applications/${open.value.id}`);
    open.value = null;
    await load();
  });

onMounted(() => run(load));
</script>

<template>
  <h1>{{ t("nav.portal") }}</h1>
  <ErrorNote :error="error" />
  <div class="stack">
    <form class="card stack" @submit.prevent="create">
      <h2>{{ t("portal.newLink") }}</h2>
      <p class="muted">{{ t("portal.newLinkIntro") }}</p>
      <div class="actions row">
        <input v-model="label" maxlength="200" :placeholder="t('portal.labelPlaceholder')" :aria-label="t('portal.label')" />
        <button class="primary" type="submit" :disabled="busy">{{ t("portal.make") }}</button>
      </div>
      <CopyLink v-if="fresh" :link="fresh" :intro="t('portal.copyNow')" :invite="{ code: 'own_invite_join', valid_until: freshUntil }" />
    </form>

    <section v-if="open" class="card stack">
      <div class="title">
        <h2>{{ open.display_name }}</h2>
        <span class="spacer" />
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
      </div>
      <p v-if="open.possible_duplicates.length" class="note">
        {{ t("portal.duplicates") }}
        <template v-for="(m, i) in open.possible_duplicates" :key="m.id">
          <template v-if="i">, </template><RouterLink :to="{ name: 'member', params: { id: m.id } }">{{ m.name }}<template v-if="m.member_no"> ({{ m.member_no }})</template></RouterLink>
          <span v-if="m.archived" class="muted"> · {{ t("archive.statusArchived") }}</span>
        </template>
        <template v-if="open.possible_duplicates.some((m) => m.archived)"><br />{{ t("portal.duplicateArchived") }}</template>
      </p>
      <dl class="facts">
        <template v-if="open.person">
          <dt>{{ t("members.birthDate") }}</dt><dd>{{ joined(formatDay(open.person.birth_date, locale), open.person.gender ? t(`members.genders.${open.person.gender}`) : "") }}</dd>
          <dt>{{ t("members.address") }}</dt><dd>{{ joined(open.person.street, `${open.person.postcode} ${open.person.city}`.trim(), open.person.country) }}</dd>
          <dt>{{ t("members.contactWays") }}</dt><dd>{{ joined(open.person.phone, open.person.email) }}</dd>
          <template v-for="c in open.person.contacts" :key="c.name"><dt>{{ t(`members.kinds.${c.kind}`) }}</dt><dd>{{ joined(c.name, c.phone, c.email) }}</dd></template>
        </template>
        <template v-if="open.wants_to_join_on"><dt>{{ t("join.joinOn") }}</dt><dd>{{ formatDay(open.wants_to_join_on, locale) }}</dd></template>
        <dt>{{ t("members.bank") }}</dt>
        <dd v-if="open.payment_agreed">{{ joined(open.account_holder, open.iban_masked || open.account_masked, t("portal.paymentYes")) }}</dd>
        <dd v-else>{{ open.iban_masked ? joined(open.account_holder, open.iban_masked, open.mandate_agreed ? t("portal.mandateYes") : t("portal.mandateNo")) : "–" }}</dd>
        <template v-for="a in open.answers" :key="a.id">
          <dt>{{ a.title }}</dt>
          <dd>{{ a.agreed ? t("consents.yes") : t("consents.no") }} <span v-if="!a.current" class="muted">({{ t("portal.olderVersion", [a.version]) }})</span></dd>
        </template>
        <template v-if="open.message"><dt>{{ t("join.message") }}</dt><dd class="msg">{{ open.message }}</dd></template>
      </dl>
      <p v-if="!open.person" class="muted">{{ t("portal.acceptedKeeps") }}</p>
      <div v-if="open.member_id" class="actions">
        <RouterLink class="button" :to="{ name: 'member', params: { id: open.member_id } }">{{ t("portal.toMember") }}</RouterLink>
      </div>
      <div v-else class="actions accept">
        <label class="field"><span>{{ t("members.joinedOn") }}</span><input v-model="joinedOn" type="date" /></label>
        <button class="primary" type="button" :disabled="busy" @click="accept">{{ t("portal.accept") }}</button>
      </div>
      <div class="actions"><DeleteButton :key="open.id" :label="t('portal.delete')" :question="t('portal.confirmDelete', [open.display_name])" :busy="busy" @confirm="remove" /></div>
    </section>

    <section class="card">
      <h2>{{ t("portal.applications") }} <span v-if="waiting" class="tag">{{ t("portal.waitingCount", [waiting]) }}</span></h2>
      <p class="muted">{{ t("portal.keepHint", [keepDays]) }}</p>
      <p v-if="!apps.length" class="muted">{{ t("portal.noApplications") }}</p>
      <table v-else class="list">
        <tbody>
          <tr v-for="a in apps" :key="a.id">
            <td><a href="#" @click.prevent="show(a.id)">{{ a.display_name }}</a></td>
            <td class="muted">{{ a.link_label }}</td>
            <td class="num">{{ d(new Date(a.created_at), "datetime") }}</td>
            <td><span class="tag" :class="{ done: a.accepted_at }">{{ a.accepted_at ? t("portal.accepted") : t("portal.waiting") }}</span></td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="card">
      <h2>{{ t("portal.links") }}</h2>
      <p v-if="!links.length" class="muted">{{ t("portal.noLinks") }}</p>
      <table v-else class="list">
        <tbody>
          <tr v-for="l in links" :key="l.id" :class="{ muted: linkState(l) !== 'open' }">
            <td>{{ l.label || "–" }}</td>
            <td class="num">{{ d(new Date(l.created_at), "date") }}</td>
            <td>{{ t(`portal.linkState.${linkState(l)}`) }}</td>
            <td class="row-actions">
              <DeleteButton v-if="linkState(l) === 'open'" :label="t('portal.revoke')" :question="t('portal.confirmRevoke', [l.label || '–'])" :busy="busy" @confirm="revoke(l)" />
              <DeleteButton :label="t('common.delete')" :question="t('portal.confirmDeleteLink', [l.label || '–'])" :busy="busy" @confirm="forget(l)" />
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <form v-if="settings" class="card stack" @submit.prevent="saveSettings">
      <h2>{{ t("portal.settings") }}</h2>
      <label class="check">
        <input v-model="settings.prefill_answers" type="checkbox" :disabled="settings.prefill_forced" /> {{ t("portal.prefill") }}
      </label>
      <p v-if="settings.prefill_forced" class="muted">{{ t("portal.prefillForced") }}</p>
      <label class="check"><input v-model="settings.return_fee_clause" type="checkbox" /> {{ t("portal.returnFeeClause") }}</label>
      <label class="field narrow"><span>{{ t("portal.keepDays") }}</span><input v-model.number="settings.keep_days" type="number" min="7" max="3650" required /></label>
      <div class="actions"><button type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
    </form>
  </div>
</template>

<style scoped>
.row input {
  flex: 1;
  min-width: 200px;
}
.link {
  display: block;
  word-break: break-all;
  user-select: all;
}
.title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.title h2 {
  margin: 0;
}
.spacer {
  flex: 1;
}
.facts {
  display: grid;
  grid-template-columns: minmax(120px, max-content) 1fr;
  gap: 6px 16px;
  margin: 0;
}
.facts dt {
  color: var(--muted);
}
.facts dd {
  margin: 0;
}
.msg {
  white-space: pre-wrap;
}
.accept {
  align-items: flex-end;
}
.tag {
  font-size: 0.75rem;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--accent-soft);
}
.row-actions {
  display: flex;
  gap: 6px;
  justify-content: flex-end;
}
.tag.done {
  background: var(--panel2);
}
</style>
