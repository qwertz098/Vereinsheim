<script setup lang="ts">
// On every page of the administration: that this computer only reads, why, and what can be done about it.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { useAction } from "../composables";
import { ask, followShared, outdated, shared, stopShared } from "../shared";
import ConfirmBox from "./ConfirmBox.vue";
import ErrorNote from "./ErrorNote.vue";

const { t, d } = useI18n();
const route = useRoute();
const { busy, error, run } = useAction();
const asking = ref(""); // take, or the id of a choice ("own": this computer's)
const key = ref("");
onMounted(followShared);
onBeforeUnmount(stopShared);

const s = computed(() => shared.value);
const time = (at: string): string => (at ? d(new Date(at), "datetime") : "–");
const onItsPage = computed(() => route.name === "settings" && route.params.tab === "shared");
const setUp = computed(() => s.value?.mode === "off" && s.value.folder && !s.value.left && !onItsPage.value);
const UNREADABLE = ["key", "too_new", "damaged"];
/** the newest data in the folder cannot be read here: this computer's can count instead */
const unreadable = computed(() => [s.value?.reason, s.value?.held].find((r) => r && UNREADABLE.includes(r)) ?? "");
const text = computed(() => {
  const v = s.value;
  if (!v || v.mode === "off") return "";
  if (v.mode === "working") return v.held && !v.unreachable ? t(`shared.held.${v.held}`, [v.choices[0]?.computer ?? ""]) : "";
  if (v.reason === "busy" && v.other) {
    const clock = v.other.clock ? ` ${t("shared.note.clock")}` : "";
    return t(v.other.stale ? "shared.note.stale" : "shared.note.busy", [v.other.computer, time(v.other.since), time(v.other.seen)]) + clock;
  }
  return t(`shared.note.${v.reason || "arriving"}`);
});
const mayTake = computed(() => s.value?.mode === "reading" && ["busy", "free", "offline", "arriving", "empty"].includes(s.value.reason));
const question = computed(() => {
  const v = s.value;
  if (v?.reason === "busy") return t("shared.ask.busy", [v.other?.computer]);
  return t(`shared.ask.${v?.reason}`);
});
const changes = (n: number | null, at: string): string => (n ? t("shared.choice.changes", { n, at: time(at) }, n) : "");
const wrongKey = computed(() => s.value?.problem_code === "shared_wrong_key");

async function take(): Promise<void> {
  asking.value = "";
  await run(() => ask("take"));
}
async function choose(id: string): Promise<void> {
  asking.value = "";
  await run(() => ask("choose", { state: id === "own" ? "" : id, shown: s.value?.choices.map((c) => c.id) ?? [], passphrase: key.value || null }));
  key.value = "";
}
const reload = (): void => window.location.reload();
</script>

<template>
  <div v-if="s && (text || setUp || s.busy || s.unreachable || s.unsent_count || outdated.page || (s.problem && !onItsPage) || error)" class="shared stack" :class="{ sticky: s.mode === 'reading' && s.reason !== 'conflict' && !asking }">
    <p v-if="s.busy" class="note" role="status">{{ t(`shared.running.${s.busy}`) }}</p>
    <template v-else>
      <div v-if="text" class="note stack" :class="{ warn: s.reason !== 'free' && s.held !== 'arriving' }">
        <span role="status">{{ text }}</span>
        <template v-if="s.reason === 'conflict'">
          <ul class="choices">
            <li v-if="s.own_choice">
              <span>
                <strong>{{ t("shared.choice.own", [s.computer]) }}</strong><br />
                {{ changes(s.own_changes, s.own_changed) || t("shared.choice.changed", [time(s.own_changed)]) }}
              </span>
              <button v-if="asking !== 'own'" type="button" :disabled="busy" :aria-label="`${t('shared.choice.use')}: ${s.computer}`" @click="asking = 'own'">{{ t("shared.choice.use") }}</button>
              <ConfirmBox v-else :text="t('shared.choice.sureOwn')" :yes="t('shared.choice.yes')" danger @yes="choose('own')" @no="asking = ''" />
            </li>
            <li v-for="c in s.choices" :key="c.id">
              <span>
                <strong>{{ c.computer }}</strong><br />
                {{ changes(c.changes, c.changed_at) || t("shared.choice.written", [time(c.at)]) }}
              </span>
              <button v-if="asking !== c.id" type="button" :disabled="busy" :aria-label="`${t('shared.choice.use')}: ${c.computer}`" @click="asking = c.id">{{ t("shared.choice.use") }}</button>
              <ConfirmBox v-else :text="t(s.own_choice ? 'shared.choice.sureOther' : 'shared.choice.sureOwn', [c.computer])" :yes="t('shared.choice.yes')" danger @yes="choose(c.id)" @no="asking = ''" />
            </li>
          </ul>
          <label v-if="wrongKey" class="field">
            <span>{{ t("shared.choice.key") }}</span>
            <input v-model="key" type="password" autocomplete="off" />
          </label>
        </template>
        <div v-else-if="mayTake" class="actions wrap">
          <button v-if="s.reason === 'free'" type="button" class="primary" :disabled="busy" @click="take">{{ t("shared.take") }}</button>
          <button v-else-if="asking !== 'take'" type="button" :disabled="busy" @click="asking = 'take'">{{ t("shared.takeAnyway") }}</button>
          <ConfirmBox v-else :text="question" :yes="t('shared.takeAnyway')" danger @yes="take" @no="asking = ''" />
        </div>
        <div v-else-if="unreadable" class="actions wrap">
          <RouterLink v-if="s.reason === 'key' && !onItsPage" :to="{ name: 'settings', params: { tab: 'shared' } }">{{ t("shared.enterKey") }}</RouterLink>
          <button v-if="asking !== 'own'" type="button" :disabled="busy" @click="asking = 'own'">{{ t("shared.choice.useOwn") }}</button>
          <ConfirmBox v-else :text="t('shared.choice.sureUnread', [s.choices[0]?.computer ?? '', time(s.choices[0]?.at ?? '')])" :yes="t('shared.choice.yes')" danger @yes="choose('own')" @no="asking = ''" />
        </div>
      </div>
      <p v-else-if="setUp" class="note">
        {{ t("shared.note.setUp") }} <RouterLink :to="{ name: 'settings', params: { tab: 'shared' } }">{{ t("shared.setUp") }}</RouterLink>
      </p>
      <p v-if="s.unreachable" class="note warn" role="status">{{ t("shared.note.unreachable") }}</p>
      <div v-if="s.unsent_count" class="note warn">
        <span role="status">{{ t("shared.note.unsent", s.unsent_count) }}</span>
        <ul>
          <li v-for="path in s.unsent" :key="path" class="wrap">{{ path }}</li>
        </ul>
      </div>
      <div v-if="outdated.page" class="note actions wrap">
        <span role="status">{{ t("shared.note.replaced", [s.by]) }}</span>
        <button type="button" @click="reload">{{ t("shared.reload") }}</button>
      </div>
      <p v-if="s.problem && !onItsPage" class="note error" role="alert">{{ s.problem }}</p>
    </template>
    <ErrorNote :error="error" />
  </div>
</template>

<style scoped>
.shared {
  margin: 0 0 12px;
}
.shared.sticky {
  position: sticky; /* whoever fills in a form further down still sees that nothing is saved */
  top: 0;
  z-index: 5;
}
.shared p,
.shared ul {
  margin: 0;
}
.shared .choices {
  display: grid;
  gap: 8px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}
.choices li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  padding: 8px 12px;
  border-radius: var(--radius);
  background: var(--panel);
  color: var(--fg);
}
</style>
