<script setup lang="ts">
// Settings › VPN (backend app/vpn/admin.py): invite an account's phone or computer with a QR code, block an access. The
// code holds the private key and is in the server's answer only: this page keeps it until it is closed.
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, saveFile } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { me, type Me } from "../../session";

interface Device {
  id: number;
  name: string;
  user_id: number | null;
  user_name: string;
  blocked: boolean;
  account_disabled: boolean;
  account_without_role: boolean;
  last_seen_at: string | null;
  created_at: string;
}
interface Vpn {
  set_up: boolean;
  running: boolean;
  in_effect: boolean;
  endpoint: string;
  local_only: boolean;
  admin_url: string;
  devices: Device[];
}
interface Invitation {
  id: number;
  config: string;
  qr: string;
  filename: string;
}

const { t, d } = useI18n();
const { error, busy, run } = useAction();
const view = ref<Vpn | null>(null);
const users = ref<Me[]>([]);
const form = reactive({ user_id: me.value?.id ?? 0, name: "" });
const invitation = ref<Invitation | null>(null);
const invited = computed(() => view.value?.devices.find((x) => x.id === invitation.value?.id));
let timer: ReturnType<typeof setTimeout> | undefined;
let gone = false;

async function load(): Promise<void> {
  clearTimeout(timer);
  const next = await api.get<Vpn>("/vpn");
  if (gone) return;
  view.value = next;
  // look again soon while a change is on its way or somebody is about to connect for the first time
  const waiting = next.running && (!next.in_effect || (invitation.value && !invited.value?.last_seen_at));
  if (next.set_up) timer = setTimeout(() => void refresh(), waiting ? 2000 : 15000);
}
async function refresh(): Promise<void> {
  try {
    await load();
  } catch (err) {
    error.value = err;
  }
}
onMounted(() =>
  run(async () => {
    await load();
    if (view.value?.set_up) users.value = (await api.get<{ items: Me[] }>("/admin-users")).items.filter((u) => !u.disabled);
  }),
);
onBeforeUnmount(() => {
  gone = true;
  clearTimeout(timer);
});

const show = (ask: () => Promise<Invitation>) =>
  run(async () => {
    invitation.value = await ask();
    await load();
  });
const invite = () =>
  show(async () => {
    const answer = await api.post<Invitation>("/vpn/devices", { ...form });
    form.name = "";
    return answer;
  });
const renew = (x: Device) => show(() => api.post<Invitation>(`/vpn/devices/${x.id}/renew`));
const change = (x: Device, work: () => Promise<unknown>) =>
  run(async () => {
    await work();
    if (invitation.value?.id === x.id) invitation.value = null; // its code no longer works
    await load();
  });
const block = (x: Device, blocked: boolean) => change(x, () => api.patch(`/vpn/devices/${x.id}`, { blocked }));
function assign(x: Device, event: Event): Promise<unknown> {
  const select = event.target as HTMLSelectElement;
  const user_id = Number(select.value);
  select.value = ""; // the answer shows the account; refused, there is still none
  return run(async () => {
    await api.patch(`/vpn/devices/${x.id}`, { user_id });
    await load();
  });
}
const remove = (x: Device) => change(x, () => api.del(`/vpn/devices/${x.id}`));
function save(): void {
  if (invitation.value) saveFile({ blob: new Blob([invitation.value.config], { type: "application/octet-stream" }), name: invitation.value.filename });
}
const stateOf = (x: Device) => (x.blocked ? "blocked" : x.account_disabled ? "accountOff" : x.account_without_role ? "noRole" : "allowed");
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="view" class="card stack">
      <h2>VPN</h2>
      <p class="muted">{{ t("settings.vpn.intro") }}</p>
      <p v-if="!view.set_up" class="note" role="status">{{ t("settings.vpn.notSetUp") }}</p>
      <template v-else>
        <p v-if="!view.running" class="note warn" role="alert">{{ t("settings.vpn.notRunning") }}</p>
        <p v-else-if="!view.in_effect" class="note" role="status">{{ t("settings.vpn.applying") }}</p>
        <p v-else role="status">{{ t("settings.vpn.running", { endpoint: view.endpoint }) }}</p>
        <p v-if="view.local_only" class="note warn" role="alert">{{ t("settings.vpn.localOnly", { endpoint: view.endpoint }) }}</p>
        <form class="actions invite" @submit.prevent="invite">
          <label class="field grow">
            <span>{{ t("settings.vpn.account") }}</span>
            <select v-model="form.user_id" required>
              <option v-for="u in users" :key="u.id" :value="u.id">{{ u.name || u.login }}</option>
            </select>
          </label>
          <label class="field grow">
            <span>{{ t("settings.vpn.device") }}</span>
            <input v-model="form.name" required maxlength="200" autocomplete="off" :placeholder="t('settings.vpn.devicePlaceholder')" />
          </label>
          <button class="primary" type="submit" :disabled="busy">{{ t("settings.vpn.invite") }}</button>
        </form>
        <p class="muted">{{ t("settings.vpn.inviteHint") }}</p>
      </template>
    </section>

    <section v-if="view && invitation" v-reveal="invitation.config" class="card stack">
      <h2>{{ t("settings.vpn.codeTitle", { name: invited?.name ?? "" }) }}</h2>
      <p v-if="invited?.last_seen_at" class="note ok" role="status">{{ t("settings.vpn.connected") }}</p>
      <p v-else class="note warn">{{ t("settings.vpn.once") }}</p>
      <div class="code">
        <img :src="invitation.qr" :alt="t('settings.vpn.qrAlt')" />
        <div class="stack">
          <ol>
            <li>{{ t("settings.vpn.step1") }}</li>
            <li>{{ t("settings.vpn.step2") }}</li>
            <li>{{ t("settings.vpn.step3") }}</li>
            <li>
              {{ t(view.admin_url ? "settings.vpn.step4" : "settings.vpn.step4Plain") }}
              <strong v-if="view.admin_url" class="address">{{ view.admin_url }}</strong>
            </li>
          </ol>
          <p class="muted">{{ t("settings.vpn.fileHint") }}</p>
          <div class="actions wrap">
            <button type="button" @click="save">{{ t("settings.vpn.saveFile") }}</button>
            <button type="button" class="primary" @click="invitation = null">{{ t("settings.vpn.done") }}</button>
          </div>
        </div>
      </div>
    </section>

    <section v-if="view?.set_up" class="card stack">
      <h2>{{ t("settings.vpn.listTitle") }}</h2>
      <p v-if="!view.devices.length" class="muted">{{ t("settings.vpn.none") }}</p>
      <p v-if="view.devices.some((x) => x.user_id === null)" class="note warn">{{ t("settings.vpn.assignHint") }}</p>
      <table v-if="view.devices.length" class="list">
        <thead>
          <tr>
            <th>{{ t("settings.vpn.account") }}</th>
            <th>{{ t("settings.vpn.device") }}</th>
            <th>{{ t("settings.vpn.lastSeen") }}</th>
            <th>{{ t("settings.vpn.state") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="x in view.devices" :key="x.id">
            <td :data-label="t('settings.vpn.account')">
              <template v-if="x.user_id !== null">{{ x.user_name }}</template>
              <select v-else :aria-label="t('settings.vpn.assign', { name: x.name })" :disabled="busy" @change="assign(x, $event)">
                <option value="" selected disabled>{{ t("settings.vpn.commandLine") }}</option>
                <option v-for="u in users" :key="u.id" :value="u.id">{{ u.name || u.login }}</option>
              </select>
            </td>
            <td :data-label="t('settings.vpn.device')" class="name">{{ x.name }}</td>
            <td :data-label="t('settings.vpn.lastSeen')" class="num">{{ x.last_seen_at ? d(new Date(x.last_seen_at), "datetime") : t("settings.vpn.never") }}</td>
            <td :data-label="t('settings.vpn.state')">{{ t(`settings.vpn.${stateOf(x)}`) }}</td>
            <td>
              <div class="row-actions">
                <DeleteButton v-if="!x.blocked" tone="" :label="t('settings.vpn.block')" :question="t('settings.vpn.blockAsk', { name: x.name })" :busy="busy" @confirm="block(x, true)" />
                <button v-else type="button" :disabled="busy" @click="block(x, false)">{{ t("settings.vpn.unblock") }}</button>
                <DeleteButton tone="" :label="t('settings.vpn.renew')" :question="t('settings.vpn.renewAsk', { name: x.name })" :busy="busy" @confirm="renew(x)" />
                <DeleteButton :label="t('common.delete')" :question="t('settings.vpn.deleteAsk', { name: x.name })" :busy="busy" @confirm="remove(x)" />
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.invite {
  align-items: flex-end;
}
.grow {
  flex: 1;
  min-width: 200px;
}
.code {
  display: flex;
  flex-wrap: wrap;
  gap: 16px 24px;
}
.code > div {
  flex: 1 1 280px;
  min-width: 0;
}
.code img {
  /* white around it also in the dark: cameras need the edge */
  width: min(320px, 100%);
  align-self: flex-start;
  background: #fff;
}
.code ol {
  margin: 0;
  padding-left: 20px;
}
.address,
.name {
  overflow-wrap: anywhere;
}
</style>
