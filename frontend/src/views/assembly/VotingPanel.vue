<script setup lang="ts">
// Votes and elections per item: counts only (yes, no, abstentions, invalid; never who voted how) with the outcome
// from the item's majority; for an election the candidates, the ballot (with a further round after a tie), who
// accepts, and after a preview the office holders (the board's).
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { ApiError, api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { can } from "../../session";
import type { Candidate, Item, Meeting, Term } from "./types";
import { searchPeople } from "./types";

const props = defineProps<{ meeting: Meeting }>();
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const running = computed(() => ["open", "closed"].includes(props.meeting.status) && !props.meeting.locked);
const votable = computed(() => props.meeting.items.filter((i) => i.kind !== "info"));

type Counts = { yes: number; no: number; abstain: number; invalid: number; present: number | null; resolution: string; was: string }; // was: the wording as read
type Plan = { start_on: string; end_on: string | null; new_terms: string[]; ending: Term[]; running: Term[]; must_end: number; leave: number[] };
const counts = ref<Record<number, Counts>>({});
const ballots = ref<Record<number, { votes: Record<number, number>; no: number; abstain: number; invalid: number; ballots: number | null; present: number | null; new_round: boolean }>>({});
const names = ref<Record<number, string>>({});
const plan = ref<Record<number, Plan>>({});
const unsure = ref<number | null>(null); // the item whose vote was refused without a quorum: asked once more

function countsOf(i: Item): Counts {
  return (counts.value[i.id] ??= { yes: i.yes ?? 0, no: i.no ?? 0, abstain: i.abstain ?? 0, invalid: i.invalid ?? 0, present: i.present_votes, resolution: i.resolution, was: i.resolution });
}
/** The wording saved elsewhere meanwhile (the minutes on another device) shows, unless it was edited here. */
watch(
  () => props.meeting,
  (m) => {
    for (const i of m.items) {
      const c = counts.value[i.id];
      if (!c) continue;
      if (c.resolution === c.was) c.resolution = i.resolution;
      c.was = i.resolution;
    }
  },
);
/** Who stands in the running ballot: those an earlier one elected keep their seat. */
const standing = (i: Item) => i.candidates.filter((c) => c.elected_in === null);
function ballotOf(i: Item) {
  return (ballots.value[i.id] ??= {
    votes: Object.fromEntries(standing(i).map((c) => [c.id, c.votes ?? 0])), no: i.no ?? 0, abstain: i.abstain ?? 0, invalid: i.invalid ?? 0,
    ballots: i.ballots, present: i.present_votes, new_round: false,
  });
}
/** Send a change of one item; only this item's fields are read anew, what is typed for the others stays. */
async function apply(i: Item, work: () => Promise<Meeting>): Promise<boolean> {
  const got = await run(work);
  unsure.value = error.value instanceof ApiError && error.value.code === "asm_no_quorum" ? i.id : null;
  if (!got) return false;
  delete counts.value[i.id];
  delete ballots.value[i.id];
  delete plan.value[i.id];
  emit("update", got);
  return true;
}
const number = (v: unknown) => Number(v) || 0; // an emptied field counts as none
const optional = (v: unknown) => (v === null || String(v) === "" ? null : Number(v));
const vote = (i: Item, clear = false) => {
  const c = countsOf(i);
  const body = clear ? { clear: true } : { yes: number(c.yes), no: number(c.no), abstain: number(c.abstain), invalid: number(c.invalid), present_votes: optional(c.present), quorum_ok: unsure.value === i.id,
    ...(c.resolution === c.was ? {} : { resolution: c.resolution }) };
  return apply(i, () => api.post<Meeting>(`/assembly/items/${i.id}/vote`, body));
};
const elect = (i: Item, clear = false) => {
  const b = ballotOf(i);
  const body = clear ? { clear: true } : {
    no: number(b.no), abstain: number(b.abstain), invalid: number(b.invalid), new_round: b.new_round, quorum_ok: unsure.value === i.id,
    // a further ballot counts those present now, unless told otherwise
    present_votes: b.new_round && b.present === i.present_votes ? null : optional(b.present), ballots: optional(b.ballots), 
    votes: Object.fromEntries(i.candidates.filter((c) => !seated(i, c)).map((c) => [c.id, number(b.votes[c.id])])),
  };
  return apply(i, () => api.post<Meeting>(`/assembly/items/${i.id}/election`, body));
};
const setCandidates = (i: Item, list: { member_id?: number | null; name?: string }[], new_round = false) => apply(i, () => api.post<Meeting>(`/assembly/items/${i.id}/candidates`, { candidates: list, new_round }));
/** Elected in an earlier ballot, or in the one that "a further ballot" now makes the earlier one while seats are open. */
const seated = (i: Item, c: Candidate) => c.elected_in !== null || (c.elected && ballotOf(i).new_round && i.candidates.filter((x) => x.elected).length < i.seats);
const asInput = (c: Candidate) => (c.member_id ? { member_id: c.member_id } : { name: c.name });
const current = (i: Item) => standing(i).map(asInput);
/** Who goes on after a tie: those with equal votes for the last seat (who is elected already keeps the seat). */
const runOffList = (i: Item): Candidate[] => {
  const open = standing(i).filter((c) => !c.elected);
  const most = Math.max(...open.map((c) => c.votes ?? 0));
  return open.filter((c) => (c.votes ?? 0) === most);
};
const canRunOff = (i: Item) => running.value && i.outcome === "tie" && !i.applied_at;
const runOff = (i: Item) => setCandidates(i, runOffList(i).map(asInput), true);
async function accept(i: Item, id: number, box: HTMLInputElement): Promise<void> {
  const accepted = box.checked;
  if (!(await apply(i, () => api.post<Meeting>(`/assembly/candidates/${id}/accept`, { accepted })))) box.checked = !accepted;
}
async function addName(i: Item): Promise<void> {
  const name = names.value[i.id]?.trim();
  if (name && (await setCandidates(i, [...current(i), { name }]))) names.value[i.id] = "";
}
async function preview(i: Item): Promise<void> {
  const got = await run(() => api.post<Omit<Plan, "leave">>(`/assembly/items/${i.id}/apply`, {}));
  if (got) plan.value[i.id] = { ...got, leave: got.ending.filter((x) => got.running.some((r) => r.id === x.id)).map((x) => x.id) };
}
/** More terms are running than seats are needed: the board says whose term ends. */
const choice = (p: Plan) => p.must_end > 0 && p.running.length > p.must_end;
const renewed = (p: Plan) => (choice(p) ? p.ending.filter((x) => !p.running.some((r) => r.id === x.id)) : p.ending);
async function confirmApply(i: Item): Promise<void> {
  const p = plan.value[i.id];
  if (!p) return;
  const got = await run(() => api.post<{ meeting: Meeting }>(`/assembly/items/${i.id}/apply`, { confirm: true, ...(choice(p) ? { end_terms: p.leave } : {}) }));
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
    <p v-if="running && !meeting.quorum_met" class="note warn">{{ t("assembly.noQuorumNow", [meeting.quorum_needed]) }}</p>
    <p v-if="!votable.length" class="muted">{{ t("assembly.noVotes") }}</p>
    <article v-for="i in votable" :key="i.id" class="card stack">
      <h3>{{ i.number }}. {{ i.title }}</h3>
      <p class="muted small">
        {{ [t(`assembly.itemKinds.${i.kind}`), t(`assembly.majorities.${i.majority}`), i.counts_abstentions ? t("assembly.abstentionsCount") : t("assembly.abstentionsNot"), i.secret ? t("assembly.secret") : t("assembly.openVote")].join(" · ") }}
      </p>
      <p v-if="i.outcome" class="outcome">
        <span class="state" :class="['adopted', 'elected'].includes(i.outcome) ? 'paid' : 'returned'">{{ t(`assembly.outcome.${i.outcome}`) }}</span>
        <span v-if="i.kind !== 'election'" class="muted">{{ t("assembly.result", [i.yes, i.no, i.abstain]) }}</span>
        <span v-if="i.present_votes !== null" class="muted"> · {{ t("assembly.ofPresent", [i.present_votes]) }}</span>
        <span v-if="i.quorum_met === false" class="warn"> · {{ t("assembly.withoutQuorum") }}</span>
      </p>

      <template v-if="i.kind !== 'election'">
        <form v-if="running" class="stack" @submit.prevent="vote(i)">
          <div class="fields counts">
            <label class="field"><span>{{ t("assembly.yes") }}</span><input v-model.number="countsOf(i).yes" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.no") }}</span><input v-model.number="countsOf(i).no" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.abstain") }}</span><input v-model.number="countsOf(i).abstain" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.invalid") }}</span><input v-model.number="countsOf(i).invalid" type="number" min="0" inputmode="numeric" /></label>
            <label class="field"><span>{{ t("assembly.present") }}</span><input v-model.number="countsOf(i).present" type="number" min="0" inputmode="numeric" :placeholder="String(meeting.present_votes)" /></label>
          </div>
          <label class="field"><span>{{ t("assembly.resolution") }}</span><textarea v-model="countsOf(i).resolution" rows="2" /></label>
          <div class="actions">
            <button type="submit" class="primary" :disabled="busy">{{ unsure === i.id ? t("assembly.recordAnyway") : t("assembly.record") }}</button>
            <button v-if="i.voted_at" type="button" :disabled="busy" @click="vote(i, true)">{{ t("assembly.takeBack") }}</button>
          </div>
        </form>
        <p v-else-if="i.resolution" class="pre">{{ i.resolution }}</p>
      </template>

      <template v-else>
        <p class="muted">{{ t("assembly.electionFor", [i.office_name, i.seats]) }}</p>
        <div v-if="canRunOff(i)" class="actions"><button type="button" :disabled="busy" @click="runOff(i)">{{ t("assembly.runOff", [runOffList(i).map((c) => c.name).join(", ")]) }}</button></div>
        <p v-for="(r, n) in i.rounds" :key="n" class="muted small">{{ t("assembly.round", [n + 1]) }}: {{ r.candidates.map((c) => `${c.name} ${c.votes}`).join(", ") }}</p>
        <ul class="plain">
          <li v-for="c in i.candidates" :key="c.id" class="cand">
            <span class="cname">{{ c.name }}</span>
            <input v-if="running && !i.applied_at && !seated(i, c)" v-model.number="ballotOf(i).votes[c.id]" type="number" min="0" inputmode="numeric" :aria-label="t('assembly.votesFor', [c.name])" />
            <span v-else class="num">{{ c.votes ?? "–" }}</span>
            <span v-if="c.elected" class="state paid">{{ c.elected_in === null ? t("assembly.elected") : t("assembly.electedIn", [c.elected_in]) }}</span>
            <label v-if="c.elected && !i.applied_at && running" class="check"><input type="checkbox" :checked="c.accepted" @change="accept(i, c.id, $event.target as HTMLInputElement)" /> {{ t("assembly.accepts") }}</label>
            <span v-else-if="c.accepted" class="muted">{{ t("assembly.accepted") }}</span>
            <button v-if="!i.voted_at && !meeting.locked && c.elected_in === null" type="button" class="quiet" @click="setCandidates(i, standing(i).filter((x) => x.id !== c.id).map(asInput))">{{ t("common.remove") }}</button>
          </li>
        </ul>
        <div v-if="!i.voted_at && !meeting.locked" class="stack">
          <MemberPicker :label="t('assembly.addCandidate')" :search="searchPeople" :detail="() => ''" @pick="(p) => setCandidates(i, [...current(i), { member_id: p.id }])" />
          <form class="actions name-form" @submit.prevent="addName(i)">
            <label class="field"><span>{{ t("assembly.candidateName") }}</span><input v-model="names[i.id]" maxlength="200" /></label>
            <button type="submit">{{ t("common.add") }}</button>
          </form>
        </div>
        <form v-if="running && !i.applied_at && standing(i).length" class="stack" @submit.prevent="elect(i)">
          <div class="fields counts">
            <label v-if="standing(i).length === 1" class="field"><span>{{ t("assembly.no") }}</span><input v-model.number="ballotOf(i).no" type="number" min="0" /></label>
            <label class="field"><span>{{ t("assembly.abstain") }}</span><input v-model.number="ballotOf(i).abstain" type="number" min="0" /></label>
            <label class="field"><span>{{ t("assembly.invalid") }}</span><input v-model.number="ballotOf(i).invalid" type="number" min="0" /></label>
            <label class="field"><span>{{ t("assembly.present") }}</span><input v-model.number="ballotOf(i).present" type="number" min="0" :placeholder="String(meeting.present_votes)" /></label>
            <label v-if="i.seats > 1" class="field"><span>{{ t("assembly.ballots") }}</span><input v-model.number="ballotOf(i).ballots" type="number" min="0" /></label>
          </div>
          <label v-if="i.voted_at" class="check"><input v-model="ballotOf(i).new_round" type="checkbox" /> {{ t("assembly.newRound") }}</label>
          <div class="actions">
            <button type="submit" class="primary" :disabled="busy">{{ unsure === i.id ? t("assembly.recordAnyway") : t("assembly.record") }}</button>
            <button v-if="i.voted_at" type="button" :disabled="busy" @click="elect(i, true)">{{ t("assembly.takeBack") }}</button>
          </div>
        </form>
        <template v-if="can('assembly') && i.voted_at && !i.applied_at && i.candidates.some((c) => c.elected)">
          <div v-if="!plan[i.id]" class="actions"><button type="button" :disabled="busy" @click="preview(i)">{{ t("assembly.applyPreview") }}</button></div>
          <div v-else class="inline-box stack">
            <p>{{ t("assembly.applyNew", [plan[i.id]!.new_terms.join(", "), formatDay(plan[i.id]!.start_on, locale), plan[i.id]!.end_on ? formatDay(plan[i.id]!.end_on, locale) : t("assembly.open")]) }}</p>
            <p v-if="renewed(plan[i.id]!).length">{{ t("assembly.applyEnding", [renewed(plan[i.id]!).map((x) => x.name).join(", ")]) }}</p>
            <fieldset v-if="choice(plan[i.id]!)" class="checks">
              <legend>{{ t("assembly.whoLeaves", [plan[i.id]!.must_end]) }}</legend>
              <label v-for="x in plan[i.id]!.running" :key="x.id" class="check"><input v-model="plan[i.id]!.leave" type="checkbox" :value="x.id" /> {{ x.name }} ({{ t("assembly.since", [formatDay(x.start_on, locale)]) }})</label>
            </fieldset>
            <div class="actions">
              <button type="button" class="primary" :disabled="busy || (choice(plan[i.id]!) && plan[i.id]!.leave.length !== plan[i.id]!.must_end)" @click="confirmApply(i)">{{ t("assembly.applyConfirm") }}</button>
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
.checks {
  border: 0;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.warn {
  color: var(--warn);
}
.outcome .state {
  margin-right: 8px;
}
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
