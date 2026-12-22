<script setup lang="ts">
// A guided procedure step by step: the list of steps with how far each is, and the open step with what it is about, what
// the data says and the tools for it. The open step is in the address, so the back button and a link from elsewhere
// come back to it. Steps the data shows as done need no tick; everything can be done in any order, left and taken up
// again, also by somebody else.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { onBeforeRouteLeave, onBeforeRouteUpdate, type RouteLocationRaw, useRoute, useRouter } from "vue-router";

import { api, whenChanged } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import WbIcon from "../../components/WbIcon.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { keepGuide } from "../../guides";
import { modules } from "../../modules";
import { can } from "../../session";
import PeopleForm from "./PeopleForm.vue";
import { type GuideLink, TOOLS } from "./tools";
import { type Guide, type GuideStep, peopleText } from "./types";

const { t, te, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const guide = ref<Guide | null>(null);
const editingPeople = ref(false);
const content = useTemplateRef<HTMLElement>("content");
const END = "end"; // after the last step: what is still open, and finishing

const settled = (s: GuideStep) => s.state === "done" || s.state === "skipped";
const steps = computed(() => guide.value?.steps ?? []);
const key = computed(() => {
  const asked = route.query.step;
  if (typeof asked === "string" && (asked === END || steps.value.some((s) => s.key === asked))) return asked;
  return steps.value.find((s) => !settled(s) && s.state !== "waiting")?.key ?? END;
});
const index = computed(() => steps.value.findIndex((s) => s.key === key.value)); // -1: the end
const step = computed(() => steps.value[index.value] ?? null);
const open = computed(() => steps.value.filter((s) => !settled(s)));
const title = computed(() => (guide.value ? t(`guides.kinds.${guide.value.kind}.name`) : ""));
const text = (s: GuideStep, part: string) => `guides.steps.${guide.value?.kind}.${s.key}.${part}`;
const points = (s: GuideStep) => (te(text(s, "points")) ? t(text(s, "points")).split("\n") : []);
const here = computed(() => (guide.value && step.value ? TOOLS[`${guide.value.kind}.${step.value.key}`] : undefined));
const usable = computed(() => !guide.value?.finished_on && step.value?.may);
const links = computed(() =>
  (here.value?.links ?? []).flatMap((l: GuideLink) => {
    const to = guide.value && can(l.right) && (!l.module || modules[l.module]) ? l.to(guide.value) : null;
    return to ? [{ text: l.text, to }] : [];
  }),
);

const load = async () => {
  guide.value = await api.get<Guide>(`/guides/${route.params.id}`);
  // the open step goes into the address: it stays open when what is saved in it makes it done
  if (route.name === "guide" && route.query.step !== key.value) await router.replace(at(key.value));
};
// what is done in a step's tools shows in the list at once
let again: ReturnType<typeof setTimeout> | undefined;
const stop = whenChanged((path) => {
  if (/\/(preview|lead-check|test|invite)$/.test(path)) return; // only looked at, nothing saved
  // only the form somebody just worked in was saved; what is typed in another one of the step is not. The page's own
  // changes (a tick, the people) and a backup save nothing that is typed
  if (last && path !== "/backup/run" && !/^\/guides\/\d+(\/steps\/.*|\/people)?$/.test(path))
    for (const el of dirty) if (!el.isConnected || el.contains(last) || last.contains(el)) dirty.delete(el);
  clearTimeout(again);
  again = setTimeout(() => void run(load), 150);
});
onBeforeUnmount(() => {
  stop();
  clearTimeout(again);
});

// --- going on ---
// typed into a tool and not saved: asked about before the step is left
const dirty = new Set<Element>(); // the forms with it
let last: Element | null = null; // the form last worked in, null outside the step's tools
const formOf = (el: Element) => el.closest("form") ?? el.closest(".card") ?? el;
const tools = useTemplateRef<HTMLElement>("tools");
function touched(event: Event): void {
  const el = event.target;
  last = el instanceof Element && tools.value?.contains(el) ? formOf(el) : null;
}
for (const type of ["pointerdown", "keydown"]) window.addEventListener(type, touched, true);
onBeforeUnmount(() => {
  for (const type of ["pointerdown", "keydown"]) window.removeEventListener(type, touched, true);
});
const asking = shallowRef<(() => unknown) | null>(null); // what goes on once they agree
let sure = false;
function typed(event: Event): void {
  const el = event.target as HTMLInputElement;
  if (el.closest("[data-not-saved]")) return; // typed for a test, not to be kept
  if (el.type !== "search" && el.type !== "file" && !el.readOnly) dirty.add(formOf(el));
}
/** Forms that went (closed, saved) no longer count. */
function unsaved(): boolean {
  for (const el of dirty) if (!el.isConnected) dirty.delete(el);
  return dirty.size > 0;
}
const warn = (event: BeforeUnloadEvent) => unsaved() && event.preventDefault();
window.addEventListener("beforeunload", warn);
onBeforeUnmount(() => window.removeEventListener("beforeunload", warn));
let moved = 0; // the browser's back or forward button: how far
onBeforeUnmount(router.options.history.listen((_to, _from, info) => void (moved = info.delta)));
function guard(to: { fullPath: string; name?: unknown }): boolean {
  const by = moved;
  moved = 0;
  if (sure || !unsaved() || to.name === "login") return true; // signed out: nothing can be saved any more
  asking.value = by ? () => goBy(by) : () => router.push(to.fullPath);
  return false;
}
const goBy = (by: number) =>
  new Promise<void>((resolve) => {
    const off = router.afterEach(() => {
      off();
      resolve();
    });
    router.go(by);
  });
onBeforeRouteLeave((to) => {
  if (!guard(to)) return false;
  // on another page the administration shows the way back
  if (guide.value && !guide.value.finished_on && to.name !== "guides" && to.name !== "login")
    keepGuide({ id: guide.value.id, step: key.value, kind: guide.value.kind });
  return true;
});
onBeforeRouteUpdate(guard);
async function leaveAnyway(): Promise<void> {
  const goOn = asking.value;
  asking.value = null;
  sure = true;
  try {
    await goOn?.();
  } finally {
    sure = false;
  }
}
watch(key, async (_now, before) => {
  dirty.clear();
  asking.value = null;
  if (!before || !guide.value) return;
  await nextTick();
  content.value?.focus({ preventScroll: true });
  const top = content.value?.getBoundingClientRect().top ?? 0;
  if (top < 0 || top > window.innerHeight / 2) content.value?.scrollIntoView({ block: "start" });
});

// on a phone the steps are one row that scrolls: the open one in the middle
const list = useTemplateRef<HTMLElement>("list");
watch([key, () => !!guide.value], async () => {
  await nextTick();
  const [nav, now] = [list.value, list.value?.querySelector<HTMLElement>("[aria-current]")];
  if (nav && now) nav.scrollLeft += now.getBoundingClientRect().left - nav.getBoundingClientRect().left - (nav.clientWidth - now.offsetWidth) / 2;
});

const at = (to: string): RouteLocationRaw => ({ name: "guide", params: { id: route.params.id }, query: { step: to } });
const next = computed(() => steps.value[index.value + 1]?.key ?? END);
const before = computed(() => (step.value ? steps.value[index.value - 1]?.key : steps.value.at(-1)?.key));
const mark = (state: "done" | "skipped" | "open", goOn = true): Promise<unknown> =>
  run(async () => {
    if (!step.value || !guide.value) return;
    const to = next.value;
    if (goOn && !sure && unsaved()) {
      asking.value = () => mark(state); // first about what is not saved; the tick waits for it
      return;
    }
    guide.value = await api.patch<Guide>(`/guides/${guide.value.id}/steps/${step.value.key}`, { state });
    if (goOn) await router.push(at(to));
  });
const finish = (finished: boolean) =>
  run(async () => {
    if (!guide.value) return;
    guide.value = await api.patch<Guide>(`/guides/${guide.value.id}`, { finished });
    if (finished) await router.push({ name: "guides" });
  });
const people = useAction(); // its own errors, shown in the form
const savePeople = (sides: { leaving: number[]; joining: number[] }) =>
  people.run(async () => {
    if (!guide.value) return;
    guide.value = await api.put<Guide>(`/guides/${guide.value.id}/people`, sides);
    editingPeople.value = false;
  });
const peopleChange = computed(() => guide.value && !guide.value.finished_on && guide.value.kind !== "setup" && !guide.value.people_fixed);

onMounted(() => {
  keepGuide(null);
  void run(load);
});
watch(() => route.params.id, () => route.name === "guide" && void run(load));
</script>

<template>
  <p class="back"><RouterLink :to="{ name: 'guides' }">{{ t("guides.all") }}</RouterLink></p>
  <ErrorNote :error="error" />
  <template v-if="guide">
    <div class="title-row">
      <h1>{{ title }}</h1>
      <span class="muted num">{{ t("guides.progress", [guide.done ?? 0, guide.steps_total ?? 0]) }}</span>
    </div>
    <div v-if="guide.kind !== 'setup' && !editingPeople" class="about">
      <span>{{ peopleText(guide) || t("guides.people.nobody") }}</span>
      <button v-if="peopleChange" type="button" @click="editingPeople = true">{{ t("guides.people.change") }}</button>
    </div>
    <section v-if="editingPeople" class="card stack people-form">
      <h2>{{ t("guides.people.change") }}</h2>
      <PeopleForm :kind="guide.kind" :leaving="guide.leaving" :joining="guide.joining" :lock-leaving="guide.given.length > 0" :submit="t('common.save')" :busy="people.busy.value" @save="savePeople" @cancel="editingPeople = false" />
      <ErrorNote :error="people.error.value" />
    </section>
    <p v-if="guide.finished_on" class="note ok finished">
      {{ t("guides.finishedOn", [formatDay(guide.finished_on, locale)]) }}
      <button type="button" :disabled="busy" @click="finish(false)">{{ t("guides.reopen") }}</button>
    </p>

    <div class="guide">
      <nav ref="list" class="card steps" :aria-label="t('guides.steps.label')">
        <ol>
          <li v-for="(s, i) in steps" :key="s.key" :class="s.state">
            <RouterLink :to="at(s.key)" :aria-current="s.key === key ? 'step' : undefined">
              <span class="mark" aria-hidden="true"><WbIcon v-if="s.state === 'done'" name="check" /><template v-else-if="s.state === 'skipped'">–</template><template v-else>{{ i + 1 }}</template></span>
              <span>{{ t(text(s, "title")) }}<span class="sr-only"> ({{ t(`guides.states.${s.state}`) }})</span></span>
            </RouterLink>
          </li>
          <li>
            <RouterLink :to="at(END)" :aria-current="key === END ? 'step' : undefined"><span class="mark" aria-hidden="true" /><span>{{ t("guides.end.title") }}</span></RouterLink>
          </li>
        </ol>
      </nav>

      <div ref="content" class="content stack" tabindex="-1">
        <template v-if="step">
          <section class="card stack">
            <p class="muted small count">{{ t("guides.stepOf", [index + 1, steps.length]) }}</p>
            <h2>{{ t(text(step, "title")) }}</h2>
            <p>{{ t(text(step, "text")) }}</p>
            <ul v-if="points(step).length" class="points">
              <li v-for="p in points(step)" :key="p">{{ p }}</li>
            </ul>
            <p v-if="step.detail" class="note detail" :class="{ ok: step.auto }" role="status">{{ step.detail }}</p>
            <p v-if="step.on" class="muted small">{{ t(`guides.marked.${step.state}`, [formatDay(step.on, locale), step.by]) }}</p>
            <p v-if="!step.may && !settled(step)" class="note warn">{{ t("guides.notYours") }}</p>
            <div v-if="step.may && links.length && !guide.finished_on" class="actions">
              <RouterLink v-for="l in links" :key="l.text" class="button" :to="l.to">{{ t(l.text) }}</RouterLink>
            </div>
          </section>
          <div v-if="usable && here?.tools" :key="`${guide.id}-${step.key}`" ref="tools" class="stack tools" @input="typed">
            <component :is="tool.component" v-for="(tool, i) in here.tools" :key="i" v-bind="tool.props?.(guide)" />
          </div>
        </template>
        <section v-else class="card stack">
          <h2>{{ t("guides.end.title") }}</h2>
          <template v-if="open.length">
            <p>{{ t("guides.end.open") }}</p>
            <ul class="points">
              <li v-for="s in open" :key="s.key"><RouterLink :to="at(s.key)">{{ t(text(s, "title")) }}</RouterLink></li>
            </ul>
            <p class="muted">{{ t("guides.end.later") }}</p>
          </template>
          <p v-else>{{ t(`guides.end.${guide.kind}`) }}</p>
        </section>

        <ConfirmBox v-if="asking" :text="t('guides.unsaved')" :yes="t('guides.goOnAnyway')" :no="t('guides.stay')" @yes="leaveAnyway" @no="asking = null" />
        <!-- kept, so that the focus can go back to what asked; no v-show: that would show it only after the focus moved -->
        <div class="actions bar" :style="asking ? { display: 'none' } : undefined">
          <RouterLink v-if="before" class="button" :to="at(before)">{{ t("guides.back") }}</RouterLink>
          <span class="spacer" />
          <template v-if="step && !guide.finished_on">
            <button v-if="step.on" type="button" :disabled="busy" @click="mark('open', false)">{{ t("guides.unmark") }}</button>
            <template v-if="settled(step)">
              <RouterLink class="button primary" :to="at(next)">{{ t("guides.next") }}</RouterLink>
            </template>
            <template v-else>
              <button type="button" :disabled="busy" @click="mark('skipped')">{{ t("guides.skip") }}</button>
              <RouterLink class="button" :to="at(next)">{{ t("guides.later") }}</RouterLink>
              <button class="primary" type="button" :disabled="busy" @click="mark('done')">{{ t("guides.done") }}</button>
            </template>
          </template>
          <RouterLink v-else-if="step" class="button" :to="at(next)">{{ t("guides.next") }}</RouterLink>
          <button v-else-if="!guide.finished_on" class="primary" type="button" :disabled="busy" @click="finish(true)">{{ t("guides.finish") }}</button>
        </div>
      </div>
    </div>
  </template>
</template>

<style scoped>
.back {
  margin: 0 0 8px;
}
.about {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  margin-bottom: 12px;
  overflow-wrap: anywhere;
}
.people-form {
  margin-bottom: 12px;
}
.finished {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
}
.guide {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.steps {
  padding: 8px;
}
/* beside the steps a table has less room than the window tells: its buttons stand under each other if they must */
.guide :deep(table.list .row-actions) {
  flex-wrap: wrap;
}
.steps ol {
  list-style: none;
  margin: 0;
  padding: 0;
}
.steps a {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 4px 8px;
  border-radius: var(--radius);
  color: var(--fg);
  text-decoration: none;
}
.steps a:hover {
  background: var(--panel2);
}
.steps a[aria-current] {
  background: var(--accent-soft);
  font-weight: 600;
}
.mark {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border: 1px solid var(--line);
  border-radius: 50%;
  font-size: 0.8rem;
  font-weight: 400;
  font-variant-numeric: tabular-nums;
}
.done .mark {
  border-color: var(--ok);
  color: var(--ok);
}
.skipped {
  color: var(--muted);
}
.content {
  min-width: 0;
}
.content > .card {
  overflow-wrap: anywhere;
}
.content:focus {
  outline: none;
}
.count {
  margin: 0;
}
.count + h2 {
  margin-top: 0;
}
.small {
  font-size: 0.85rem;
}
.detail {
  white-space: pre-line;
}
.points {
  margin: 0;
  padding-left: 20px;
}
.points li + li {
  margin-top: 4px;
}
@media (max-width: 479px) {
  .bar > .primary {
    order: -1;
    flex: 1 0 100%;
    justify-content: center;
  }
}
@media (max-width: 859px) {
  .guide {
    grid-template-columns: minmax(0, 1fr);
  }
  /* the steps in one row that scrolls: numbers, and the open one with its name */
  .steps {
    position: relative; /* holds the hidden names, else they widen the page */
    overflow-x: auto;
  }
  .steps ol {
    display: flex;
    gap: 2px;
  }
  .steps a {
    padding: 4px 6px;
    white-space: nowrap;
  }
  .steps a:not([aria-current]) > :last-child {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
  }
}
</style>
