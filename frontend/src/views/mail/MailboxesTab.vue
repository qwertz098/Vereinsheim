<script setup lang="ts">
// Mailboxes of volunteers: create (password shown once, or a link to choose it), lock, unlock, new password,
// delete with the address typed again; mailboxes on the server that Vereinsheim no longer lists.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, call } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction, vReveal } from "../../composables";
import type { MemberHit } from "../../types";
import { type Boxes, copy, type Mailbox, slug } from "./types";

const { t, d } = useI18n();
const boxes = ref<Boxes | null>(null);
const creating = ref<{ member: MemberHit; local: string; quota_mb: number | null } | null>(null);
const secret = ref<{ address: string; password?: string; link?: string; first?: string; until?: string } | null>(null);
const deleting = ref<{ address: string; typed: string; member_id?: number; local?: string } | null>(null);
const { error, busy, run } = useAction();

onMounted(() =>
  run(async () => {
    boxes.value = await api.get<Boxes>("/mail/mailboxes");
  }),
);

function pick(m: MemberHit): void {
  creating.value = { member: m, local: slug(`${m.first_name} ${m.last_name}`, "."), quota_mb: null };
}

const create = () =>
  run(async () => {
    const c = creating.value;
    if (!c) return;
    const r = await api.post<{ mailbox: Mailbox; password: string }>("/mail/mailboxes", {
      member_id: c.member.id,
      local: c.local,
      quota_mb: c.quota_mb ?? undefined,
    });
    secret.value = { address: r.mailbox.address, password: r.password };
    creating.value = null;
    boxes.value = await api.get<Boxes>("/mail/mailboxes");
  });

const setLocked = (b: Mailbox, locked: boolean) =>
  run(async () => {
    boxes.value = await api.patch<Boxes>(`/mail/mailboxes/${b.member_id}`, { locked });
  });

const newPassword = (b: Mailbox) =>
  run(async () => {
    secret.value = await api.post<{ address: string; password: string }>(`/mail/mailboxes/${b.member_id}/password`);
  });

const makeLink = (b: Mailbox) =>
  run(async () => {
    const r = await api.post<{ address: string; path: string; expires_at: string | null }>(`/mail/mailboxes/${b.member_id}/link`);
    secret.value = { address: r.address, link: `${window.location.origin}${r.path}`, first: b.member_name.split(" ")[0], until: r.expires_at?.slice(0, 10) };
  });

const remove = () =>
  run(async () => {
    const x = deleting.value;
    if (!x) return;
    boxes.value =
      x.member_id !== undefined
        ? await call<Boxes>("DELETE", `/mail/mailboxes/${x.member_id}`, { confirm: x.typed })
        : await call<Boxes>("DELETE", "/mail/orphans", { local: x.local, confirm: x.typed });
    deleting.value = null;
  });

const server = (b: Mailbox) => t(`mail.mailboxes.server.${b.on_server}`);
</script>

<template>
  <p class="muted">{{ t("mail.mailboxes.intro") }}</p>
  <ErrorNote :error="error" />
  <p v-if="boxes?.server_error" class="note error">{{ boxes.server_error }}</p>

  <section v-if="secret" class="note ok stack" role="status">
    <template v-if="secret.password">
      <p>{{ t("mail.mailboxes.passwordOnce", [secret.address]) }}</p>
      <p class="secret"><code>{{ secret.password }}</code> <button type="button" @click="copy(secret.password)">{{ t("mail.copy") }}</button></p>
    </template>
    <template v-else-if="secret.link">
      <CopyLink
        :link="secret.link"
        :intro="t('mail.mailboxes.linkOnce', [secret.address])"
        :invite="{ code: 'own_invite_password', first_name: secret.first, address: secret.address, valid_until: secret.until }"
      />
    </template>
    <button type="button" @click="secret = null">{{ t("mail.mailboxes.noted") }}</button>
  </section>

  <section v-if="boxes?.host" class="card phone">
    <h2>{{ t("mail.mailboxes.phoneTitle") }}</h2>
    <dl>
      <dt>{{ t("mail.mailboxes.phoneServer") }}</dt>
      <dd><code>{{ boxes.host }}</code></dd>
      <dt>IMAP</dt>
      <dd>993 · SSL/TLS</dd>
      <dt>SMTP</dt>
      <dd>465 · SSL/TLS</dd>
      <dt>{{ t("mail.mailboxes.phoneUser") }}</dt>
      <dd>{{ t("mail.mailboxes.phoneUserText") }}</dd>
    </dl>
    <p class="muted">{{ t("mail.mailboxes.phoneHint") }}</p>
  </section>

  <section class="card stack">
    <h2>{{ t("mail.mailboxes.add") }}</h2>
    <MemberPicker v-if="!creating" :label="t('mail.mailboxes.member')" :exclude="boxes?.items.map((b) => b.member_id)" @pick="pick" />
    <form v-else class="stack" @submit.prevent="create">
      <p><strong>{{ creating.member.first_name }} {{ creating.member.last_name }}</strong></p>
      <div class="fields">
        <label class="field">
          <span>{{ t("mail.address") }}</span>
          <input v-model="creating.local" required maxlength="64" pattern="[A-Za-z0-9][A-Za-z0-9._\-]*" autocapitalize="off" />
        </label>
        <label class="field">
          <span>{{ t("mail.mailboxes.quota") }}</span>
          <input v-model.number="creating.quota_mb" type="number" min="0" :placeholder="t('mail.mailboxes.quotaDefault')" />
        </label>
      </div>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("mail.mailboxes.create") }}</button>
        <button type="button" @click="creating = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
  </section>

  <form v-if="deleting" v-reveal="deleting" class="card stack danger-zone" @submit.prevent="remove">
    <p>{{ t("mail.mailboxes.confirmDelete", [deleting.address]) }}</p>
    <label class="field">
      <span>{{ t("mail.address") }}</span>
      <input v-model="deleting.typed" autocapitalize="off" autocomplete="off" />
    </label>
    <div class="actions">
      <button type="submit" class="danger" :disabled="busy || deleting.typed.trim().toLowerCase() !== deleting.address">{{ t("mail.mailboxes.deleteForGood") }}</button>
      <button type="button" @click="deleting = null">{{ t("common.cancel") }}</button>
    </div>
  </form>

  <div v-if="boxes?.items.length" class="card">
    <table class="list">
      <thead>
        <tr>
          <th>{{ t("mail.address") }}</th>
          <th>{{ t("mail.mailboxes.member") }}</th>
          <th>{{ t("mail.mailboxes.size") }}</th>
          <th>{{ t("mail.mailboxes.state") }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <tr v-for="b in boxes.items" :key="b.member_id">
          <td :data-label="t('mail.address')">
            <strong>{{ b.address }}</strong>
            <div v-if="b.created_at" class="muted small">{{ t("mail.mailboxes.since", [d(new Date(b.created_at), "date")]) }}</div>
          </td>
          <td :data-label="t('mail.mailboxes.member')">
            <RouterLink v-if="b.member_status !== 'deleted'" :to="{ name: 'member', params: { id: b.member_id } }">{{ b.member_name }}</RouterLink>
            <span v-if="b.member_status !== 'current'" class="bad"> {{ t(`mail.mailboxes.status.${b.member_status}`) }}</span>
          </td>
          <td :data-label="t('mail.mailboxes.size')" class="num">{{ b.quota_mb ? `${b.quota_mb} MB` : "–" }}</td>
          <td :data-label="t('mail.mailboxes.state')">
            <span :class="{ bad: b.locked_effective }">{{ b.locked_effective ? t("mail.mailboxes.locked") : t("mail.mailboxes.open") }}</span>
            <div class="muted small">{{ t("mail.mailboxes.onServer", [server(b)]) }}</div>
            <div v-if="b.locked_effective && !b.locked" class="muted small">{{ t("mail.mailboxes.lockedLeft") }}</div>
          </td>
          <td>
            <div class="row-actions">
              <button v-if="b.locked" type="button" @click="setLocked(b, false)">{{ t("mail.mailboxes.unlock") }}</button>
              <button v-else-if="!b.locked_effective" type="button" @click="setLocked(b, true)">{{ t("mail.mailboxes.lock") }}</button>
              <button type="button" @click="makeLink(b)">{{ t("mail.mailboxes.link") }}</button>
              <DeleteButton :label="t('mail.mailboxes.newPassword')" :question="t('mail.mailboxes.confirmPassword', [b.address])" tone="" :busy="busy" @confirm="newPassword(b)" />
              <button type="button" class="danger" @click="deleting = { address: b.address, typed: '', member_id: b.member_id }">{{ t("common.delete") }}</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-else-if="boxes" class="muted">{{ t("mail.mailboxes.none") }}</p>

  <section v-if="boxes?.orphans.length" class="card stack orphans">
    <h2>{{ t("mail.mailboxes.orphans") }}</h2>
    <p class="muted">{{ t("mail.mailboxes.orphansText") }}</p>
    <ul>
      <li v-for="o in boxes.orphans" :key="o">
        <code>{{ o }}</code>
        <button type="button" class="danger" @click="deleting = { address: o, typed: '', local: o.split('@')[0] }">{{ t("common.delete") }}</button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
section,
form.card {
  margin-bottom: 12px;
}
.secret code {
  font-size: 1.1rem;
  user-select: all;
  word-break: break-all;
}
.phone dl {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 4px 16px;
  margin: 8px 0;
}
.phone dt {
  color: var(--muted);
}
.phone dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.danger-zone {
  border-color: var(--danger);
}
.bad {
  color: var(--danger);
}
.small {
  font-size: 0.85rem;
}
.orphans li {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin: 4px 0;
}
.orphans {
  margin-top: 12px;
}
</style>
