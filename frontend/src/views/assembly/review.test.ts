// Regressions of the review of the assemblies (Fable, 2026-12-21); docs/testing.md maps them to the findings.
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "../../api";
import { i18n } from "../../i18n";
import { modules } from "../../modules";
import { me, type Me } from "../../session";
import AgendaPanel from "./AgendaPanel.vue";
import BodiesTab from "./BodiesTab.vue";
import CheckinPanel from "./CheckinPanel.vue";
import InvitePanel from "./InvitePanel.vue";
import MeetingForm from "./MeetingForm.vue";
import { minutesChange, textsOf } from "./minutes";
import MinutesPanel from "./MinutesPanel.vue";
import SettingsTab from "./SettingsTab.vue";
import VotingPanel from "./VotingPanel.vue";
import type { Body, Checkin, Item, Meeting, Motion } from "./types";

enableAutoUnmount(afterEach);
beforeEach(() => {
  i18n.global.locale.value = "en";
});
afterEach(() => {
  vi.restoreAllMocks();
  me.value = null;
  modules.messages = false;
});
const global = { plugins: [i18n] };

const item = (id: number, extra: Partial<Item> = {}): Item => ({
  id, pos: id * 10, number: id, title: `Item ${id}`, description: "", description_html: "", kind: "resolution", majority: "simple", abstentions_count: null, counts_abstentions: false,
  secret: false, office_id: null, office_name: "", seats: 1, motion_id: null, yes: null, no: null, abstain: null, invalid: null, ballots: null,
  present_votes: null, quorum_met: null, outcome: "", resolution: "", resolution_html: "", notes: "", notes_html: "", rounds: [], voted_at: null, applied_at: null, candidates: [],
  attachments: [], ...extra,
});
const meeting = (extra: Partial<Meeting> = {}): Meeting => ({
  id: 7, body_id: 1, body_name: "General assembly", title: "Sitting", kind: "ordinary", day: "2026-12-21", start_time: "19:00", place: "", online_url: "",
  status: "open", invited_on: null, latest_invite_day: null, late: false, locked: false, end_time: null, invite_forms: [], invite_note: "", invite_note_html: "",
  motion_deadline: null, body_forms: ["post"], proxies: true, proxy_limit: 1, items: [item(1), item(2)], motions: [], attachments: [],
  invitations: { email: 0, post: 0, guardian: 0, printed: 0 }, to_tell: { email: 0, post: 0 }, told_at: null, calendar_id: null, calendar_status: "",
  post_id: null, entitled_count: 5, present_votes: 3, quorum_needed: 0, quorum_met: true, chair_name: "", taker_name: "", minutes_intro: "",
  minutes_intro_html: "", minutes_end: "", minutes_end_html: "", chair_signed: null, taker_signed: null, opened_at: "2026-12-21T18:00:00+00:00", recorded: false, closed_at: null, locked_at: null,
  minutes_sent_at: null, cancel_reason: "", created_by: "anna", ...extra,
});
const cand = (id: number, votes: number | null, elected = false) => ({ id, member_id: id, name: `Cand ${id}`, votes, elected, accepted: false, elected_in: null });
const term = (id: number, name: string) => ({ id, office_id: 1, member_id: id, name, start_on: "2024-01-01", end_on: null, ended_on: null, end_reason: "", meeting_id: null, meeting_title: "", note: "", state: "current" });
const agenda = (extra: Partial<Meeting> = {}) => mount(AgendaPanel, { props: { meeting: meeting({ status: "planned", ...extra }), bodies: [] }, global });
const invitation = (id: number, name: string, extra: object) => ({ id, member_id: id, name, channel: "post", guardian: false, made_on: "2026-12-01", printed_at: null, replaced_day: null, status: "to_print", ...extra });
const body = (id: number, name: string, active: boolean) => ({ id, name, active }) as Body;
const button = (w: ReturnType<typeof mount>, text: string) => {
  const found = w.findAll("button").find((b) => b.text().startsWith(text));
  if (!found) throw new Error(`no button ${text}: ${w.findAll("button").map((b) => b.text()).join(" | ")}`);
  return found;
};

describe("the minutes send only what was changed here (5)", () => {
  it("finds the changes", () => {
    const before = textsOf(meeting({ items: [item(1, { resolution: "old" }), item(2)] }));
    const now = structuredClone(before);
    now.items[2]!.notes = "talk";
    now.end = "21:00";
    expect(minutesChange(before, now)).toEqual({ end: "21:00", items: [{ id: 2, notes: "talk" }] });
    expect(minutesChange(before, structuredClone(before))).toEqual({ items: [] });
  });
  it("does not put back the wording of another device", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue(meeting());
    const panel = mount(MinutesPanel, { props: { meeting: meeting() }, global });
    await panel.findAll("textarea")[1]!.setValue("A long talk."); // the notes of item 1
    await panel.get("form").trigger("submit");
    expect(post.mock.calls[0]).toEqual(["/assembly/meetings/7/minutes", { items: [{ id: 1, notes: "A long talk." }] }]);
  });
  it("sends the wording with a vote only when it was edited, and shows one saved elsewhere", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue(meeting());
    const panel = mount(VotingPanel, { props: { meeting: meeting({ items: [item(1, { resolution: "old" })] }) }, global });
    await panel.setProps({ meeting: meeting({ items: [item(1, { resolution: "from the minutes" })] }) });
    expect(panel.get("textarea").element.value).toBe("from the minutes");
    await panel.get("form").trigger("submit");
    expect(post.mock.calls[0]?.[1]).not.toHaveProperty("resolution");
    await flushPromises();
    await panel.get("textarea").setValue("edited here");
    await panel.setProps({ meeting: meeting({ items: [item(1, { resolution: "again elsewhere" })] }) });
    expect(panel.get("textarea").element.value).toBe("edited here");
    await panel.get("form").trigger("submit");
    expect(post.mock.calls[1]?.[1]).toMatchObject({ resolution: "edited here" });
  });
});

it("warns of a missing quorum and records only after asking once more (4)", async () => {
  const post = vi.spyOn(api, "post").mockRejectedValueOnce(new ApiError(409, "asm_no_quorum", "No quorum: 3 votes present, 4 needed."));
  const panel = mount(VotingPanel, { props: { meeting: meeting({ quorum_needed: 4, quorum_met: false, items: [item(1)] }) }, global });
  expect(panel.text()).toContain("No quorum: 4 votes are needed.");
  await panel.findAll("input")[0]!.setValue(3);
  await panel.findAll("input")[4]!.setValue(3); // votes present, said by hand
  await panel.get("form").trigger("submit");
  await flushPromises();
  expect(post.mock.calls[0]?.[1]).toMatchObject({ yes: 3, present_votes: 3, quorum_ok: false });
  post.mockResolvedValue(meeting({ quorum_needed: 4, quorum_met: false, items: [item(1, { yes: 3, present_votes: 3, quorum_met: false, outcome: "adopted" })] }));
  expect(panel.get('button[type="submit"]').text()).toBe("Record anyway");
  await panel.get("form").trigger("submit");
  await flushPromises();
  expect(post.mock.calls[1]?.[1]).toMatchObject({ quorum_ok: true });
  await panel.setProps({ meeting: panel.emitted<[Meeting]>("update")![0]![0] });
  expect(panel.get(".outcome").text()).toContain("without a quorum");
});

it("offers the further ballot between those tied; who is elected keeps the seat and stands no more (18)", async () => {
  const before = item(1, { kind: "election", seats: 2, voted_at: "x", outcome: "tie", present_votes: 3, candidates: [cand(1, 3, true), cand(2, 1), cand(3, 1), cand(4, 0)] });
  const after = item(1, { kind: "election", seats: 2, candidates: [{ ...cand(1, 3, true), elected_in: 1 }, cand(12, null), cand(13, null)] });
  const post = vi.spyOn(api, "post").mockResolvedValue(meeting({ items: [after] }));
  const panel = mount(VotingPanel, { props: { meeting: meeting({ items: [before] }), onUpdate: (m: Meeting) => void panel.setProps({ meeting: m }) }, global });
  await button(panel, "Further ballot between Cand 2, Cand 3").trigger("click");
  await flushPromises();
  expect(post.mock.calls[0]).toEqual(["/assembly/items/1/candidates", { candidates: [{ member_id: 2 }, { member_id: 3 }], new_round: true }]);
  expect(panel.findAll<HTMLInputElement>("li.cand input[type=number]").map((x) => x.element.value)).toEqual(["0", "0"]);
  expect(panel.findAll("li.cand")[0]!.text()).toContain("elected in ballot 1");
  await panel.get("form.stack").trigger("submit");
  await flushPromises();
  expect(post.mock.calls[1]?.[1]).toMatchObject({ votes: { 12: 0, 13: 0 } });
});

it("a further ballot ticked in the form leaves out who is elected while a seat is open", async () => {
  const before = item(1, { kind: "election", seats: 2, voted_at: "x", outcome: "elected", present_votes: 3, candidates: [cand(1, 3, true), cand(2, 1), cand(3, 1)] });
  const post = vi.spyOn(api, "post").mockResolvedValue(meeting({ items: [before] }));
  const panel = mount(VotingPanel, { props: { meeting: meeting({ items: [before] }) }, global });
  const box = panel.findAll<HTMLInputElement>("form.stack input[type=checkbox]").at(-1)!;
  await box.setValue(true);
  expect(panel.findAll("li.cand input[type=number]")).toHaveLength(2);
  await panel.findAll("form.stack").at(-1)!.trigger("submit");
  await flushPromises();
  expect(post.mock.calls[0]?.[1]).toMatchObject({ new_round: true, votes: { 2: 1, 3: 1 } });
});

it("lets the board choose whose term ends (9)", async () => {
  me.value = { rights: ["assembly"] } as Me;
  const post = vi.spyOn(api, "post").mockResolvedValueOnce({
    start_on: "2026-12-21", end_on: null, new_terms: ["Cand 1"], ending: [term(5, "Ben")], running: [term(5, "Ben"), term(6, "Cem")], must_end: 1,
  });
  const panel = mount(VotingPanel, { props: { meeting: meeting({ items: [item(1, { kind: "election", voted_at: "x", outcome: "elected", candidates: [cand(1, 3, true)] })] }) }, global });
  await button(panel, "Apply to the office").trigger("click");
  await flushPromises();
  const [ben, cem] = panel.findAll<HTMLInputElement>(".inline-box input[type=checkbox]");
  expect([ben!.element.checked, cem!.element.checked]).toEqual([true, false]);
  await cem!.setValue(true);
  expect(button(panel, "Apply").attributes("disabled")).toBeDefined(); // two chosen, one ends
  await ben!.setValue(false);
  post.mockResolvedValueOnce({ meeting: meeting() });
  await button(panel, "Apply").trigger("click");
  expect(post.mock.calls[1]).toEqual(["/assembly/items/1/apply", { confirm: true, end_terms: [6] }]);
});

describe("the agenda", () => {
  it("a change of the statutes needs three quarters (15)", async () => {
    const w = agenda();
    await button(w, "Add an item").trigger("click");
    const [kind] = w.findAll("form select");
    await kind!.setValue("statute");
    const majority = w.findAll<HTMLSelectElement>("form select")[1]!;
    expect(majority.element.value).toBe("three_quarters");
    await kind!.setValue("resolution");
    expect(w.findAll<HTMLSelectElement>("form select")[1]!.element.value).toBe("simple");
  });
  it("a name typed takes the member of a motion off (16)", async () => {
    const post = vi.spyOn(api, "post").mockResolvedValue(meeting());
    const motion: Motion = { id: 4, item_id: null, member_id: 9, name: "Cem Cetin", title: "Pitch", text: "", text_html: "", received_on: "2026-12-01", late: false, status: "received" };
    const w = agenda({ motions: [motion] });
    await w.findAll("section")[1]!.findAll("button").find((b) => b.text() === "Edit")!.trigger("click");
    await w.findAll("form input[maxlength]")[0]!.setValue("Judo");
    await w.get("form").trigger("submit");
    expect(post.mock.calls[0]?.[1]).toMatchObject({ member_id: null, name: "Judo" });
  });
  it("asks before an item with a result goes (11)", async () => {
    const del = vi.spyOn(api, "del").mockResolvedValue(meeting());
    const w = agenda({ items: [item(1, { voted_at: "x", outcome: "adopted" })] });
    await button(w, "Remove").trigger("click");
    expect(del).not.toHaveBeenCalled();
    expect(w.text()).toContain("with its result, wording and notes?");
    await button(w, "Cancel").trigger("click");
    expect(del).not.toHaveBeenCalled();
    await button(w, "Remove").trigger("click");
    await button(w, "Remove").trigger("click");
    expect(del).toHaveBeenCalledWith("/assembly/items/1");
  });
  it("reaches the file buttons with the keyboard (31)", () => {
    for (const input of agenda().findAll("input[type=file]")) expect(input.classes()).toContain("sr-only");
  });
});

it("takes the counts from the check-in, and takes off who is no longer entitled (8, 12, 32)", async () => {
  const list: Checkin = {
    meeting_id: 7, status: "open", locked: false, entitled: 2, present_votes: 1, quorum_needed: 2, quorum_met: false, proxies: false, proxy_limit: 1,
    people: [], guests: [{ attendee_id: 3, name: "Press", left: false }], others: [{ attendee_id: 4, name: "Ann", left: false, member_id: 9, role: "member" }],
  };
  const get = vi.spyOn(api, "get").mockResolvedValue(list);
  const post = vi.spyOn(api, "post").mockResolvedValue({ ...list, present_votes: 0, others: [] });
  const w = mount(CheckinPanel, { props: { meeting: meeting() }, global });
  await flushPromises();
  const [others, guests] = w.findAll("section.card");
  await button(others as never, "Remove").trigger("click");
  await flushPromises();
  expect(post.mock.calls[0]).toEqual(["/assembly/meetings/7/checkin", { member_id: 9, state: "absent" }]);
  expect(w.emitted<[Checkin]>("update")?.[0]?.[0].present_votes).toBe(0);
  expect(get).toHaveBeenCalledTimes(1);
  await button(guests as never, "Leaves").trigger("click");
  expect(post.mock.calls[1]).toEqual(["/assembly/meetings/7/guests", { attendee_id: 3, left: true, remove: false }]);
});

it("names letters without an address, failed e-mails and replaced invitations (19, 20, 21)", async () => {
  vi.spyOn(api, "get").mockImplementation(async (path: string) => (path.endsWith("/invitations")
    ? { items: [invitation(1, "Ben", {}), invitation(2, "Ann", { channel: "email", status: "failed" }), invitation(3, "Ben", { status: "printed", replaced_day: "2026-12-10" })] }
    : { forms: ["post"], deadlines: {}, latest: null, today: "2026-12-01", late: false, voters: 2, through_guardian: 0, copies: 0, emails: 1, letters: 1, letters_without_address: 1,
        without: 0, no_birth_date: 0, excluded: {}, invited: 2, email_ready: true, website_ready: true, may_send: true }) as never);
  const w = mount(InvitePanel, { props: { meeting: meeting({ status: "invited", invitations: { email: 1, post: 1, guardian: 0, printed: 0 } }) }, global });
  await flushPromises();
  expect(w.text()).toContain("1 of the letters have no complete address");
  expect(w.text()).toContain("1 e-mails did not go out");
  expect(w.text()).toContain("for 12/10/2026, replaced since the meeting moved");
  expect(w.findAll("button").map((b) => b.text())).toContain("Letters to print (PDF): 1");
  expect(w.text()).not.toContain("All letters again"); // the printed one was for the old day
});

it("asks before the minutes go out a second time (6)", async () => {
  me.value = { rights: ["assembly", "messages"] } as Me;
  modules.messages = true;
  const sent = meeting({ status: "closed", locked: true, locked_at: "x", minutes_sent_at: "2026-12-21T20:00:00+00:00" });
  const post = vi.spyOn(api, "post").mockResolvedValue({ emails: 2, without_email: 0, opted_out: 1, meeting: sent });
  const w = mount(MinutesPanel, { props: { meeting: sent }, global });
  expect(w.text()).toContain("Sent on");
  await button(w, "Send by e-mail").trigger("submit");
  expect(post).not.toHaveBeenCalled();
  await button(w, "Send again").trigger("submit");
  await flushPromises();
  expect(post.mock.calls[0]?.[1]).toEqual({ to: "present", again: true });
  expect(w.text()).toContain("1 do not want information by e-mail.");
});

it("offers no switched-off body for a new meeting (31)", () => {
  const bodies = [body(1, "Old", false), body(2, "Board", true)];
  const options = (props: object) => mount(MeetingForm, { props: { bodies, ...props }, global }).findAll("select")[0]!.findAll("option").map((o) => o.text());
  expect(options({})).toEqual(["Board"]);
  expect(options({ value: { body_id: 1, title: "x", kind: "ordinary", day: "2026-12-21", start_time: null, end_time: null, place: "", online_url: "", invite_note: "" } })).toEqual(["Old", "Board"]);
});

it("takes the state's holidays and own days as dates (30)", async () => {
  const stored = { national_holidays: true, state: "", extra_holidays: ["2027-06-03"], workday: true, post_days: 3, remind_days: 90 };
  vi.spyOn(api, "get").mockResolvedValue(stored);
  const patch = vi.spyOn(api, "patch").mockResolvedValue(stored);
  const w = mount(SettingsTab, { global });
  await flushPromises();
  await w.get("select").setValue("NW");
  await button(w, "Add a day").trigger("click");
  expect(w.findAll('input[type="date"]')).toHaveLength(2);
  await w.findAll('input[type="date"]')[1]!.setValue("2027-02-08");
  await w.get("form").trigger("submit");
  expect(patch.mock.calls[0]?.[1]).toMatchObject({ state: "NW", extra_holidays: ["2027-06-03", "2027-02-08"] });
});

describe("a new body", () => {
  it("starts with 18 years for a general assembly, 16 for others, and keeps a typed age", async () => {
    me.value = { rights: ["assembly"] } as unknown as Me;
    vi.spyOn(api, "get").mockResolvedValue({ items: [], expiring: [], departments: [], groups: [] });
    const tab = mount(BodiesTab, { global });
    await flushPromises();
    await tab.get("button.primary").trigger("click");
    const age = () => (tab.findAll("label.field").find((l) => l.text().startsWith("From age"))!.get("input").element as HTMLInputElement);
    const kind = tab.get("select");
    expect(age().value).toBe("18");
    await kind.setValue("youth");
    expect(age().value).toBe("16");
    await tab.findAll("label.field").find((l) => l.text().startsWith("From age"))!.get("input").setValue("12");
    await kind.setValue("general");
    expect(age().value).toBe("12");
  });
});
