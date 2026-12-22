<script setup lang="ts">
// Settings › Docs (backend app/docslink/admin.py): connect the club's own document archive, choose which kinds of
// documents get a readable copy there, disconnect. The originals stay here either way.
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { look } from "../../theme";

interface Kind {
  kind: string;
  module: string;
  module_on: boolean;
  on: boolean;
  stored: number;
  waiting: number;
  refused: number;
}
interface Link {
  connected: boolean;
  url: string;
  own_url: string;
  web_url: string;
  paused: boolean;
  leaving: boolean;
  kinds: Kind[];
  copies: number;
  refused: { kind: string; name: string; reason: string }[];
  last_ok_at: string;
  error: string;
  next_try_at: string;
  asked_at: string;
}

const { t, d } = useI18n();
const { error, busy, run } = useAction();
const view = ref<Link | null>(null);
const changing = ref(false);
// the addresses when both run on one server (compose.docs.yaml)
const form = reactive({ url: "http://docs:8080", own_url: "http://vereinsheim:8000", web_url: "", token: "", read_token: "" });
// Docs holds documents this database does not know: how many, and what goes on once the board agrees
const continuing = ref(false); // asks before a paused link goes on
const chosen = reactive<Record<string, boolean>>({}); // before connecting: what is to be sent
const unknown = ref<{ count: number; go: () => Promise<unknown> } | null>(null);
let timer: ReturnType<typeof setTimeout> | undefined;

const when = (at: string) => d(new Date(at), "datetime");
const moving = computed(() => !!view.value?.connected && !view.value.paused && (view.value.leaving || view.value.kinds.some((k) => k.waiting)));

function show(next: Link): void {
  view.value = next;
  if (next.connected) for (const key of Object.keys(chosen)) delete chosen[key];
  clearTimeout(timer);
  // the copies go in the background: follow them while there is something to do, else look now and then
  if (next.connected) timer = setTimeout(() => void refresh(), moving.value && !next.error ? 2000 : 15000);
}
async function refresh(): Promise<void> {
  try {
    show(await api.get<Link>("/docs/link"));
  } catch (err) {
    error.value = err;
  }
}
const load = async () => show(await api.get<Link>("/docs/link"));

onMounted(() => {
  if (!look.demo) void run(load);
});
onBeforeUnmount(() => clearTimeout(timer));

/** Runs a step the server may answer with "Docs holds unknown documents": then it asks, and goes on with the yes. */
const asking = (step: (removeUnknown: boolean) => Promise<unknown>) =>
  run(async () => {
    unknown.value = null;
    try {
      await step(false);
    } catch (err) {
      if (!(err instanceof ApiError) || err.code !== "docs_unknown_documents") throw err;
      unknown.value = { count: Number(err.args[0]), go: () => run(() => step(true)) };
    }
  });

const connect = () =>
  asking(async (remove_unknown) => {
    await api.post("/docs/link", { ...form, kinds: chosen, remove_unknown });
    Object.assign(form, { token: "", read_token: "" });
    unknown.value = null;
    changing.value = false;
    await load();
  });
const runNow = () =>
  asking(async (remove_unknown) => {
    await api.post("/docs/link/run", { remove_unknown });
    unknown.value = null;
    await load();
  });
function goOn(): void {
  continuing.value = false;
  void runNow();
}
const toggle = (k: Kind, on: boolean) => {
  if (!view.value?.connected) chosen[k.kind] = on;
  else void run(async () => show(await api.patch<Link>("/docs/link", { kinds: { [k.kind]: on } })));
};
const disconnect = (leave_copies: boolean) =>
  run(async () => {
    unknown.value = null;
    changing.value = false;
    show(await api.post<Link>("/docs/link/disconnect", { leave_copies }));
  });

function change(): void {
  if (view.value) Object.assign(form, { url: view.value.url, own_url: view.value.own_url, web_url: view.value.web_url, token: "", read_token: "" });
  changing.value = true;
}
</script>

<template>
  <section v-if="look.demo" class="card stack">
    <h2>Docs</h2>
    <p class="note" role="status">{{ t("settings.docs.demo") }}</p>
  </section>
  <div v-else class="stack">
    <ErrorNote :error="error" />

    <section v-if="view" class="card stack">
      <h2>Docs</h2>
      <p class="muted">{{ t("settings.docs.intro") }}</p>
      <template v-if="view.connected">
        <p v-if="view.leaving" class="note" role="status">{{ t("settings.docs.leaving", { n: view.copies }, view.copies) }}</p>
        <p v-else-if="view.paused" class="note warn" role="alert">{{ t("settings.docs.paused") }}</p>
        <p v-else>{{ t("settings.docs.state", { url: view.url }) }}</p>
        <p v-if="view.error" class="note error" role="alert">
          {{ view.next_try_at ? t("settings.docs.failed", { error: view.error, at: when(view.next_try_at) }) : t("settings.docs.failedNow", { error: view.error }) }}
        </p>
        <p v-else-if="!view.paused && !view.leaving" class="muted">
          {{ view.last_ok_at ? t("settings.docs.lastOk", { at: when(view.last_ok_at) }) : t("settings.docs.neverRan") }}
          <template v-if="view.asked_at"><br />{{ t("settings.docs.asked", { at: when(view.asked_at) }) }}</template>
        </p>
        <p v-if="view.web_url && !view.leaving">
          <a :href="`${view.web_url}/documents?app=vereinsheim`" target="_blank" rel="noopener noreferrer">{{ t("settings.docs.open") }}</a>
        </p>
      </template>

      <form v-if="!view.connected || changing" class="stack" @submit.prevent="connect">
        <p v-if="!view.connected" class="note">{{ t("settings.docs.steps") }} {{ t("settings.docs.chooseFirst") }}</p>
        <div class="fields">
          <label class="field">
            <span>{{ t("settings.docs.url") }}</span>
            <input v-model.trim="form.url" required maxlength="300" inputmode="url" autocomplete="off" spellcheck="false" />
          </label>
          <label class="field">
            <span>{{ t("settings.docs.token") }}</span>
            <input v-model.trim="form.token" type="password" autocomplete="off" maxlength="500" :required="!view.connected" :placeholder="view.connected ? t('settings.docs.tokenKept') : ''" />
          </label>
          <label class="field">
            <span>{{ t("settings.docs.ownUrl") }}</span>
            <input v-model.trim="form.own_url" required maxlength="300" inputmode="url" autocomplete="off" spellcheck="false" />
          </label>
          <label class="field">
            <span>{{ t("settings.docs.webUrl") }}</span>
            <input v-model.trim="form.web_url" maxlength="300" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://" />
          </label>
        </div>
        <p v-if="view.paused" class="note warn">{{ t("settings.docs.continueAsk") }}</p>
        <details class="plain">
          <summary>{{ t("settings.docs.more") }}</summary>
          <label class="field">
            <span>{{ t("settings.docs.readToken") }}</span>
            <input v-model.trim="form.read_token" type="password" autocomplete="off" maxlength="500" />
          </label>
        </details>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ view.paused ? t("settings.docs.saveContinue") : view.connected ? t("common.save") : t("settings.docs.connect") }}</button>
          <button v-if="changing" type="button" @click="changing = false">{{ t("common.cancel") }}</button>
        </div>
      </form>

      <ConfirmBox
        v-if="unknown"
        :text="t('settings.docs.unknown', { n: unknown.count }, unknown.count)"
        :yes="t('settings.docs.unknownYes')"
        danger
        :busy="busy"
        @yes="unknown.go()"
        @no="unknown = null"
      >
        <span>{{ t("settings.docs.unknownHint") }}</span>
      </ConfirmBox>
      <ConfirmBox v-if="continuing" :text="t('settings.docs.continueAsk')" :yes="t('settings.docs.continue')" :busy="busy" @yes="goOn" @no="continuing = false" />
      <div v-if="view.connected && !changing" class="actions wrap">
        <button v-if="view.paused" type="button" class="primary" :disabled="busy || continuing" @click="continuing = true">{{ t("settings.docs.continue") }}</button>
        <button v-else-if="!view.leaving" type="button" :disabled="busy" @click="runNow">{{ t("settings.docs.runNow") }}</button>
        <!-- a trial copy of the club must not clear the club's documents: no "Disconnect" while paused -->
        <DeleteButton v-if="view.paused" tone="" :label="t('settings.docs.forgetHere')" :question="t('settings.docs.forgetHereAsk')" :busy="busy" @confirm="disconnect(true)" />
        <button v-if="!view.leaving" type="button" @click="change">{{ t("settings.docs.change") }}</button>
        <DeleteButton v-if="!view.leaving && !view.paused" :label="t('settings.docs.disconnect')" :question="t('settings.docs.disconnectAsk')" :busy="busy" @confirm="disconnect(false)" />
        <!-- a way out when Docs is gone for good: only once it did not answer -->
        <DeleteButton
          v-if="view.error && !view.paused"
          :label="t('settings.docs.forget')"
          :question="t('settings.docs.forgetAsk')"
          :yes="t('settings.docs.forgetYes')"
          :busy="busy"
          @confirm="disconnect(true)"
        />
      </div>
    </section>

    <section v-if="view && !view.leaving" class="card stack">
      <h2>{{ t("settings.docs.kindsTitle") }}</h2>
      <p class="note warn">{{ t("settings.docs.readable") }}</p>
      <p class="muted">{{ t("settings.docs.rights") }} {{ t("settings.docs.never") }}</p>
      <p v-if="view.connected" class="muted">{{ t("settings.docs.kindsIntro") }}</p>
      <label v-for="k in view.kinds" :key="k.kind" class="kind">
        <input type="checkbox" :checked="chosen[k.kind] ?? k.on" :disabled="busy" @change="toggle(k, ($event.target as HTMLInputElement).checked)" />
        <span>
          <strong>{{ t(`settings.docs.kinds.${k.kind}.name`) }}</strong>
          <span class="muted">{{ t(`settings.docs.kinds.${k.kind}.text`) }}</span>
          <span v-if="k.stored || k.waiting || k.refused" class="counts">
            <span v-if="k.stored">{{ t("settings.docs.stored", { n: k.stored }) }}</span>
            <span v-if="k.waiting">{{ t("settings.docs.waiting", { n: k.waiting }) }}</span>
            <span v-if="k.refused">{{ t("settings.docs.refused", { n: k.refused }) }}</span>
          </span>
          <span v-if="!k.module_on && k.on" class="muted">{{ t("settings.docs.moduleOff") }}</span>
        </span>
      </label>
    </section>

    <section v-if="view?.refused.length" class="card stack">
      <h2>{{ t("settings.docs.refusedTitle") }}</h2>
      <p class="muted">{{ t("settings.docs.refusedIntro") }}</p>
      <ul class="refused">
        <li v-for="(r, i) in view.refused" :key="i">
          <strong>{{ t(`settings.docs.kinds.${r.kind}.name`) }}</strong> · {{ r.name }}<br /><span class="muted">{{ r.reason }}</span>
        </li>
      </ul>
      <p v-if="view.refused.length < view.kinds.reduce((n, k) => n + k.refused, 0)" class="muted">
        {{ t("settings.docs.refusedMore", { n: view.refused.length }) }}
      </p>
    </section>
  </div>
</template>

<style scoped>
.kind {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}
.kind input {
  margin-top: 4px;
}
.kind > span {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.counts {
  display: flex;
  flex-wrap: wrap;
  gap: 0 12px;
}
.refused {
  margin: 0;
  padding-left: 20px;
}
.refused li {
  overflow-wrap: anywhere;
}
</style>
