<script setup lang="ts">
// Everybody who may use the members' area, with the state of their access: invite by e-mail (one or all), make a link
// to hand out (shown once), block and allow again.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, useLatest, vReveal } from "../../composables";
import { formatDay } from "../../dates";
import { publicBase } from "../../theme";
import { type AccessPage, type AccessRow, type AreaSettings, type LinkMade, STATES } from "./types";

const PAGE = 50;
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const settings = ref<AreaSettings | null>(null);
const page = ref<AccessPage | null>(null);
const filter = ref({ q: "", state: "" });
const shown = ref(PAGE);
const invited = ref<number | null>(null);
const made = ref<{ key: string; link: string; intro: string } | null>(null);

const ask = () => api.get<AccessPage>("/memberarea/access", { ...filter.value, limit: Math.min(shown.value, 200) });
const list = useLatest(async () => {
  const first = await ask();
  // more than one answer holds: the rest page by page
  while (first.items.length < Math.min(shown.value, first.total)) {
    const next = await api.get<AccessPage>("/memberarea/access", { ...filter.value, offset: first.items.length, limit: 200 });
    if (!next.items.length) break;
    first.items.push(...next.items);
  }
  return first;
}, (p) => (page.value = p));
watch(filter, () => {
  shown.value = PAGE;
  list.soon();
}, { deep: true });
onMounted(() => run(async () => {
  settings.value = await api.get<AreaSettings>("/memberarea/settings");
  await list.now();
}));
const everybody = computed(() => Object.values(page.value?.counts ?? {}).reduce((a, b) => a + b, 0));

function more(): void {
  shown.value += PAGE;
  void list.now();
}
const invite = (body: { keys?: string[]; everybody?: boolean }) =>
  run(async () => {
    invited.value = null;
    invited.value = (await api.post<{ sent: number }>("/memberarea/invite", body)).sent;
    await list.now();
  });
const makeLink = (row: AccessRow) =>
  run(async () => {
    made.value = null;
    const m = await api.post<LinkMade>("/memberarea/link", { key: row.key });
    const until = formatDay(m.expires_at?.slice(0, 10), locale.value);
    made.value = { key: row.key, link: publicBase() + m.path, intro: t(m.once ? "memberarea.linkMadeOnce" : "memberarea.linkMade", [m.name, until]) };
    await list.now();
  });
const block = (row: AccessRow, on: boolean) =>
  run(async () => {
    if (made.value?.key === row.key) made.value = null;
    await api.post(`/memberarea/accounts/${row.account_id}/${on ? "block" : "unblock"}`);
    await list.now();
  });
</script>

<template>
  <div class="stack">
    <p v-if="settings" class="muted">{{ t("memberarea.intro", [`${publicBase()}/my`, settings.min_age]) }}</p>
    <p v-if="settings && !settings.mail_ready" class="note">{{ t("memberarea.noMail") }}</p>
    <ErrorNote :error="error ?? list.error.value" />
    <p v-if="invited !== null" class="note ok" role="status">{{ t("memberarea.invited", [invited]) }}</p>
    <div v-if="settings?.mail_ready && page?.invitable" class="actions">
      <DeleteButton tone="primary" :label="t('memberarea.inviteAll', [page.invitable])" :question="t('memberarea.inviteAllAsk', [page.invitable])" :yes="t('memberarea.inviteYes')" :busy="busy" @confirm="invite({ everybody: true })" />
    </div>
    <section v-if="page" class="card stack">
      <div class="fields">
        <label class="field"><span>{{ t("memberarea.search") }}</span><input v-model="filter.q" type="search" maxlength="100" /></label>
        <label class="field">
          <span>{{ t("memberarea.state") }}</span>
          <select v-model="filter.state">
            <option value="">{{ t("memberarea.any", [everybody]) }}</option>
            <option v-for="s in STATES" :key="s" :value="s">{{ t(`memberarea.count.${s}`, [page.counts[s]]) }}</option>
          </select>
        </label>
      </div>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("memberarea.person") }}</th>
            <th>{{ t("memberarea.email") }}</th>
            <th>{{ t("memberarea.state") }}</th>
            <th>{{ t("memberarea.lastUsed") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <template v-for="r in page.items" :key="r.key">
            <tr>
              <td class="wrap">
                <RouterLink :to="{ name: 'member', params: { id: r.member_id } }">{{ r.name }}</RouterLink>
                <div v-if="r.children.length" class="muted small">{{ t(r.guardian ? "memberarea.parentOf" : "memberarea.alsoFor", [r.children.join(", ")]) }}</div>
              </td>
              <td class="wrap" :class="{ muted: !r.email }" :data-label="t('memberarea.email')">{{ r.email || t("memberarea.noEmail") }}</td>
              <td :data-label="t('memberarea.state')">{{ t(`memberarea.states.${r.state}`) }}<template v-if="r.password">, {{ t("memberarea.withPassword") }}</template></td>
              <td :data-label="t('memberarea.lastUsed')">{{ formatDay(r.last_used_at?.slice(0, 10), locale) || "–" }}</td>
              <td>
                <div class="row-actions">
                  <button v-if="r.state === 'blocked'" type="button" :disabled="busy" @click="block(r, false)">{{ t("memberarea.unblock") }}</button>
                  <template v-else>
                    <button v-if="settings?.mail_ready && r.email" type="button" :disabled="busy" @click="invite({ keys: [r.key] })">{{ r.state === "none" ? t("memberarea.invite") : t("memberarea.inviteAgain") }}</button>
                    <button v-if="r.state === 'none'" type="button" :disabled="busy" @click="makeLink(r)">{{ t("memberarea.link") }}</button>
                    <DeleteButton v-else tone="" :label="t('memberarea.link')" :question="t('memberarea.linkAsk', [r.name])" :busy="busy" @confirm="makeLink(r)" />
                    <DeleteButton v-if="r.account_id !== null" :label="t('memberarea.block')" :question="t('memberarea.blockAsk', [r.name])" :busy="busy" @confirm="block(r, true)" />
                  </template>
                </div>
              </td>
            </tr>
            <tr v-if="made?.key === r.key"><td colspan="5"><CopyLink v-reveal="made.link" :link="made.link" :intro="made.intro" /></td></tr>
          </template>
          <tr v-if="!page.items.length"><td colspan="5" class="muted">{{ t("common.noHits") }}</td></tr>
        </tbody>
      </table>
      <div v-if="page.items.length < page.total" class="actions"><button type="button" @click="more">{{ t("memberarea.more") }}</button></div>
    </section>
  </div>
</template>

<style scoped>
.small {
  font-size: 0.88rem;
}
.wrap {
  overflow-wrap: anywhere;
}
</style>
