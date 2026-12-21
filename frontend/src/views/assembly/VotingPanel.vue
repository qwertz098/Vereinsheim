<script setup lang="ts">
// Votes and elections per item: counts only (yes, no, abstentions, invalid; never who voted how) with the outcome
// from the item's majority; for an election the candidates, the ballot (with a further round after a tie), who
// accepts, and after a preview the office holders (the board's).
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { can } from "../../session";
import type { Item, Meeting, Term } from "./types";
import { searchPeople } from "./types";

const props = defineProps<{ meeting: Meeting }>();
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const running = computed(() => ["open", "closed"].includes(props.meeting.status) && !props.meeting.locked);
const votable = computed(() => props.meeting.items.filter((i) => i.kind !== "info"));

type Counts = { yes: number; no: number; abstain: number; invalid: number; resolution: string };
const counts = ref<Record<number, Counts>>({});
const ballots = ref<Record<number, { votes: Record<number, number>; no: number; abstain: number; invalid: number; ballots: number | null; new_round: boolean }>>({});
const names = ref<Record<number, string>>({});
const plan = ref<Record<number, { start_on: string; end_on: string | null; new_terms: string[]; ending: Term[] }>>({});

function countsOf(i: Item): Counts {
  return (counts.value[i.id] ??= { yes: i.yes ?? 0, no: i.no ?? 0, abstain: i.abstain ?? 0, invalid: i.invalid ?? 0, resolution: i.resolution });
}
function ballotOf(i: Item) {
  return (ballots.value[i.id] ??= {
    votes: Object.fromEntries(i.candidates.map((c) => [c.id, c.votes ?? 0])), no: i.no ?? 0, abstain: i.abstain ?? 0, invalid: i.invalid ?? 0,
    ballots: i.ballots, new_round: false,
  });
}
async function apply(work: () => Promise<Meeting>): Promise<void> {
  const got = await run(work);
  if (got) {
    counts.value = {};
    ballots.value = {};
    emit("update", got);
  }
}
const vote = (i: Item, clear = false) => apply(() => api.post<Meeting>(`/assembly/items/${i.id}/vote`, clear ? { clear: true } : countsOf(i)));
const elect = (i: Item, clear = false) => {
  const b = ballotOf(i);
  const body = clear ? { clear: true } : { ...b, ballots: b.ballots === null || String(b.ballots) === "" ? null : Number(b.ballots), votes: Object.fromEntries(Object.entries(b.votes).map(([k, v]) => [k, Number(v) || 0])) };
  return apply(() => api.post<Meeting>(`/assembly/items/${i.id}/election`, body));
};
const setCandidates = (i: Item, list: { member_id?: number | null; name?: string }[]) => apply(() => api.post<Meeting>(`/assembly/items/${i.id}/candidates`, { candidates: list }));
const current = (i: Item) => i.candidates.map((c) => (c.member_id ? { member_id: c.member_id } : { name: c.name }));
const accept = (id: number, accepted: boolean) => apply(() => api.post<Meeting>(`/assembly/candidates/${id}/accept`, { accepted }));
async function preview(i: Item): Promise<void> {
  const got = await run(() => api.post<{ start_on: string; end_on: string | null; new_terms: string[]; ending: Term[] }>(`/assembly/items/${i.id}/apply`, {}));
  if (got) plan.value[i.id] = got;
}
async function confirmApply(i: Item): Promise<void> {
  const got = await run(() => api.post<{ meeting: Meeting }>(`/assembly/items/${i.id}/apply`, { confirm: true }));
  if (got) {
    delete plan.value[i.id];
    emit("update", got.meeting);
  }
}
</script>

<template>
  <section class="stack">
    <ErrorNote :error="error" />
    <p v-if="!running && !meeting.locked" class="note warn">{{ t("assembly.openFirst") }}</p>
    <p class="muted">{{ t("assembly.votesPresentNow", [meeting.present_votes]) }}</p>
    <p v-if="!votable.length" class="muted">{{ t("assembly.noVotes") }}</p>
    <article v-for="i in votable" :key="i.id" class="card stack">
      <h3>{{ i.number }}. {{ i.title }}</h3>
      <p class="muted small">
        {{ [t(`assembly.itemKinds.${i.kind}`), t(`assembly.majorities.${i.majority}`), i.counts_abstentions ? t("assembly.abstentionsCount") : t("assembly.abstentionsNot"), i.secret ? t("assembly.secret") : t("assembly.openVote")].join(" · ") }}
      </p>
      <p v-if="i.outcome" class="outcome">
        <span class="state" :class="['adopted', 'elected'].includes(i.outcome) ? 'paid' : 'returned'">{{ t(`assembly.outcome.${i.outcome}`) }}</span>
        <span v-if="i.kind !== 'election'" class="muted"> {{ t("assembly.result", [i.yes, i.no, i.abstain]) }}</span>
        <span v-if="i.present_votes !== null" class="muted"> · {{ t("assembly.ofPresent", [i.present_votes]) }}</span>
      </p>

      <template v-if="i.kind !== 'election'">
        <form v-if="running" class="stack" @submit.prevent="vote(i)">
          <div class="fields counts">
            <label class="field"><span>{{ t("assembly.yes") }}</span><input v-model.number="countsOf(i).yes" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.no") }}</span><input v-model.number="countsOf(i).no" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.abstain") }}</span><input v-model.number="countsOf(i).abstain" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.invalid") }}</span><input v-model.number="countsOf(i).invalid" type="number" min="0" inputmode="numeric" /></label>
          </div>
          <label class="field"><span>{{ t("assembly.resolution") }}</span><textarea v-model="countsOf(i).resolution" rows="2" /></label>
          <div class="actions">
            <button type="submit" class="primary" :disabled="busy">{{ t("assembly.record") }}</button>
            <button v-if="i.voted_at" type="button" :disabled="busy" @click="vote(i, true)">{{ t("assembly.takeBack") }}</button>
          </div>
        </form>
        <p v-else-if="i.resolution" class="pre">{{ i.resolution }}</p>
      </template>

      <template v-else>
        <p class="muted">{{ t("assembly.electionFor", [i.office_name, i.seats]) }}</p>
        <p v-for="(r, n) in i.rounds" :key="n" class="muted small">{{ t("assembly.round", [n + 1]) }}: {{ r.candidates.map((c) => `${c.name} ${c.votes}`).join(", ") }}</p>
        <ul class="plain">
          <li v-for="c in i.candidates" :key="c.id" class="cand">
            <span class="cname">{{ c.name }}</span>
            <input v-if="running && !i.applied_at" v-model.number="ballotOf(i).votes[c.id]" type="number" min="0" inputmode="numeric" :aria-label="t('assembly.votesFor', [c.name])" />
            <span v-else class="num">{{ c.votes ?? "–" }}</span>
            <span v-if="c.elected" class="state paid">{{ t("assembly.elected") }}</span>
            <label v-if="c.elected && !i.applied_at && running" class="check"><input type="checkbox" :checked="c.accepted" @change="accept(c.id, ($event.target as HTMLInputElement).checked)" /> {{ t("assembly.accepts") }}</label>
            <span v-else-if="c.accepted" class="muted">{{ t("assembly.accepted") }}</span>
            <button v-if="!i.voted_at && !meeting.locked" type="button" class="quiet" @click="setCandidates(i, current(i).filter((_, n) => i.candidates[n]?.id !== c.id))">{{ t("common.remove") }}</button>
          </li>
        </ul>
        <div v-if="!i.voted_at && !meeting.locked" class="stack">
          <MemberPicker :label="t('assembly.addCandidate')" :search="searchPeople" :detail="() => ''" @pick="(p) => setCandidates(i, [...current(i), { member_id: p.id }])" />
          <form class="actions name-form" @submit.prevent="names[i.id] && setCandidates(i, [...current(i), { name: names[i.id] }]).then(() => (names[i.id] = ''))">
            <label class="field"><span>{{ t("assembly.candidateName") }}</span><input v-model="names[i.id]" maxlength="200" /></label>
            <button type="submit">{{ t("common.add") }}</button>
          </form>
        </div>
        <form v-if="running && !i.applied_at && i.candidates.length" class="stack" @submit.prevent="elect(i)">
          <div class="fields counts">
            <label v-if="i.candidates.length === 1" class="field"><span>{{ t("assembly.no") }}</span><input v-model.number="ballotOf(i).no" type="number" min="0" /></label>
            <label class="field"><span>{{ t("assembly.abstain") }}</span><input v-model.number="ballotOf(i).abstain" type="number" min="0" /></label>
            <label class="field"><span>{{ t("assembly.invalid") }}</span><input v-model.number="ballotOf(i).invalid" type="number" min="0" /></label>
            <label v-if="i.seats > 1" class="field"><span>{{ t("assembly.ballots") }}</span><input v-model.number="ballotOf(i).ballots" type="number" min="0" /></label>
          </div>
          <label v-if="i.voted_at" class="check"><input v-model="ballotOf(i).new_round" type="checkbox" /> {{ t("assembly.newRound") }}</label>
          <div class="actions">
            <button type="submit" class="primary" :disabled="busy">{{ t("assembly.record") }}</button>
            <button v-if="i.voted_at" type="button" :disabled="busy" @click="elect(i, true)">{{ t("assembly.takeBack") }}</button>
          </div>
        </form>
        <template v-if="can('assembly') && i.voted_at && !i.applied_at && i.candidates.some((c) => c.elected)">
          <div v-if="!plan[i.id]" class="actions"><button type="button" :disabled="busy" @click="preview(i)">{{ t("assembly.applyPreview") }}</button></div>
          <div v-else class="inline-box stack">
            <p>{{ t("assembly.applyNew", [plan[i.id]!.new_terms.join(", "), formatDay(plan[i.id]!.start_on, locale), plan[i.id]!.end_on ? formatDay(plan[i.id]!.end_on, locale) : t("assembly.open")]) }}</p>
            <p v-if="plan[i.id]!.ending.length">{{ t("assembly.applyEnding", [plan[i.id]!.ending.map((x) => x.name).join(", ")]) }}</p>
            <div class="actions">
              <button type="button" class="primary" :disabled="busy" @click="confirmApply(i)">{{ t("assembly.applyConfirm") }}</button>
              <button type="button" @click="delete plan[i.id]">{{ t("common.cancel") }}</button>
            </div>
          </div>
        </template>
        <p v-if="i.applied_at" class="note ok">{{ t("assembly.applied") }}</p>
      </template>
    </article>
  </section>
</template>

<style scoped>
.fields.counts {
  grid-template-columns: repeat(auto-fill, minmax(88px, 140px));
}
.name-form {
  align-items: end;
}
.plain {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.cand {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.cname {
  min-width: 140px;
  overflow-wrap: anywhere;
}
.cand input[type="number"] {
  width: 90px;
}
.pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.85rem;
}
.quiet {
  background: none;
}
h3 {
  margin: 0;
  overflow-wrap: anywhere;
}
</style>
