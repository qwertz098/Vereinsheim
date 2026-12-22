// What stands ready in each step of a guided procedure: the page's own component right in the step, and links to the
// pages where the rest is done. The texts are under "guides.steps", which steps there are says the server.
import { type Component, defineAsyncComponent } from "vue";
import type { RouteLocationRaw } from "vue-router";

import { look } from "../../theme";
import type { Guide } from "./types";

interface Tool {
  component: Component;
  props?: (g: Guide) => Record<string, unknown>;
}
export interface GuideLink {
  /** key of its text */
  text: string;
  to: (g: Guide) => RouteLocationRaw | null;
  right: string;
  module?: string;
}
interface StepTools {
  tools?: Tool[];
  links?: GuideLink[];
}

const lazy = (load: () => Promise<Component>, props?: Tool["props"]): Tool => ({ component: defineAsyncComponent(load), props });
const embedded = () => ({ embedded: true });
const tab = (text: string, name: string, tabName: string, right: string, module?: string): GuideLink => ({
  text, right, module, to: () => ({ name, params: { tab: tabName } }),
});
const member = (side: "leaving" | "joining"): GuideLink => ({
  text: `guides.links.${side}`, right: "members.read",
  to: (g) => (g[side][0] ? { name: "member", params: { id: g[side][0].member_id } } : null),
});
const ids = (people: Guide["joining"]) => people.map((p) => p.member_id);

const accounts = () => lazy(() => import("../settings/AdminUsers.vue"));
const backup = () => lazy(() => import("../settings/BackupSettings.vue"));
const structure = () => lazy(() => import("../members/StructureView.vue"), embedded);
const groups = () => lazy(() => import("./GroupsForm.vue"), (g) => ({ guide: g }));
const proof: StepTools = { tools: [lazy(() => import("../qualifications/PersonPanel.vue"), (g) => ({ memberId: g.joining[0]?.member_id, embedded: true }))], links: [tab("guides.links.qualTypes", "qualifications", "types", "qualifications", "qualifications")] };
const pay: StepTools = { links: [member("joining"), tab("guides.links.rates", "coachpay", "rates", "coachpay", "coachpay"), tab("guides.links.coachpayPeople", "coachpay", "people", "coachpay", "coachpay")] };
const keys: StepTools = { links: [tab("guides.links.keys", "facilities", "keys", "facilities", "facilities"), tab("guides.links.inventory", "facilities", "inventory", "facilities", "facilities")] };
const newLink: StepTools = { tools: [lazy(() => import("../../components/CoachLinks.vue"), (g) => ({ only: ids(g.joining) }))] };
// the desktop app has no public pages, so no imprint
// (asked when a step is shown: the look may arrive after this file is read)
const papers = () => [...(look.local ? [] : [tab("guides.links.imprint", "settings", "terms", "club")]), tab("guides.links.privacy", "settings", "privacy", "club")];

export const TOOLS: Record<string, StepTools> = {
  "setup.file": { tools: [lazy(() => import("../settings/SetupView.vue"), embedded)] },
  "setup.look": { tools: [lazy(() => import("../settings/LookSettings.vue"))] },
  "setup.modules": { tools: [lazy(() => import("../settings/ModuleSettings.vue"))] },
  "setup.letterhead": { tools: [lazy(() => import("../settings/LetterheadSettings.vue"))], links: [tab("guides.links.texts", "settings", "texts", "club")] },
  "setup.structure": { tools: [structure()] },
  "setup.members": {
    tools: [lazy(() => import("../settings/MemberImport.vue"))],
    links: [{ text: "members.new", right: "members", to: () => ({ name: "member", params: { id: "new" } }) }],
  },
  "setup.fees": { tools: [lazy(() => import("../fees/FeeSettings.vue")), lazy(() => import("../fees/FeeRates.vue"))] },
  "setup.messages": { tools: [lazy(() => import("../messages/MessageSettings.vue"))] },
  "setup.legal": { get links() { return papers(); } },
  "setup.accounts": { tools: [accounts()] },
  "setup.backup": { tools: [backup()] },
  "coach_new.person": { links: [member("joining")] },
  "coach_new.proof": proof,
  "coach_new.groups": { tools: [groups()] },
  "coach_new.pay": pay,
  "coach_new.keys": keys,
  "coach_new.link": newLink,
  "coach_change.proof": proof,
  "coach_change.handover": { tools: [groups()] },
  "coach_change.contacts": { tools: [structure()] },
  "coach_change.pay": pay,
  "coach_change.settle": { links: [tab("guides.links.runs", "coachpay", "runs", "coachpay", "coachpay")] },
  "coach_change.return": keys,
  "coach_change.link": newLink,
  "coach_change.old_link": {
    tools: [lazy(() => import("../../components/CoachLinks.vue"), (g) => ({ only: ids(g.leaving) }))],
    links: [tab("guides.links.websiteCoaches", "homepage", "coaches", "homepage", "homepage")],
  },
  "coach_change.inform": { links: [tab("guides.links.message", "messages", "new", "messages", "messages")] },
  "board_change.offices": { links: [tab("guides.links.bodies", "assembly", "bodies", "assembly", "assembly"), tab("guides.links.meetings", "assembly", "meetings", "assembly", "assembly")] },
  "board_change.accounts": { tools: [accounts()] },
  "board_change.backup_access": { tools: [backup()] },
  "board_change.cash": { links: [tab("guides.links.boxes", "pettycash", "boxes", "pettycash.all", "pettycash")] },
  "board_change.contacts": { tools: [structure()] },
  "board_change.papers": { get links() { return [tab("guides.links.letterhead", "settings", "letterhead", "club"), ...papers()]; } },
  "board_change.mail": { links: [tab("guides.links.mailAddresses", "mail", "addresses", "club", "mail")] },
  "board_change.return": keys,
};
