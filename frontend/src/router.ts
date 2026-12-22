import { createRouter, createWebHistory, type RouteLocationRaw } from "vue-router";

import { whenSignedOut } from "./api";
import { visibleEntries } from "./menu";
import { can, loadMe, me } from "./session";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      // The club's website (module "homepage"); without it "/" is the small public start page.
      path: "/",
      component: () => import("./views/site/SiteLayout.vue"),
      children: [
        // Addresses come from the club's page structure; the server says what each shows (homepage_resolve).
        { path: "", name: "home", component: () => import("./views/site/SiteView.vue") },
        { path: ":path(.*)*", name: "site", component: () => import("./views/site/SiteView.vue") },
      ],
    },
    // the coach's personal link (attendance, address book, messages, statistics, competitions, website); installable
    { path: "/coach", name: "coach", component: () => import("./views/coach/CoachApp.vue") },
    { path: "/admin/login", name: "login", component: () => import("./views/LoginView.vue") },
    // the participants' anonymous feedback on a session (module "training"): /feedback#<token>
    { path: "/feedback", name: "feedback", component: () => import("./views/public/FeedbackView.vue") },
    { path: "/join", name: "join", component: () => import("./views/public/JoinView.vue") },
    { path: "/consent", name: "consent", component: () => import("./views/public/ConsentView.vue") },
    { path: "/mail-password", name: "mail-password", component: () => import("./views/public/MailPasswordView.vue") },
    { path: "/unsubscribe", name: "unsubscribe", component: () => import("./views/public/UnsubscribeView.vue") },
    { path: "/cancel", name: "cancel", component: () => import("./views/public/CancelView.vue") },
    // the club's terms of use, privacy notice and imprint (a page of their own; "terms" is a reserved name)
    { path: "/terms/:doc", name: "terms", component: () => import("./views/public/TermsView.vue") },
    // a member's helper link: shifts to sign up for, the year's hours (module "workhours")
    { path: "/helper", name: "helper", component: () => import("./views/helper/HelperView.vue") },
    // the members' area (module "memberarea"): signing in, /my#<token> from a personal link, and its pages
    { path: "/my/:tab?", name: "my", component: () => import("./views/my/MyApp.vue") },
    {
      path: "/admin",
      component: () => import("./views/AdminLayout.vue"),
      meta: { admin: true },
      children: [
        { path: "", name: "admin-home", redirect: { name: "members" } },
        { path: "members", name: "members", component: () => import("./views/members/MembersView.vue"), meta: { right: "members.read" } },
        { path: "members/archive", name: "member-archive", component: () => import("./views/members/ArchiveView.vue"), meta: { right: "members" } },
        { path: "members/:id", name: "member", component: () => import("./views/members/MemberEdit.vue"), meta: { right: "members.read" } },
        { path: "families", name: "families", component: () => import("./views/members/FamiliesView.vue"), meta: { right: "members.read" } },
        { path: "structure", name: "structure", component: () => import("./views/members/StructureView.vue"), meta: { right: "members.read" } },
        { path: "portal", name: "portal", component: () => import("./views/portal/PortalView.vue"), meta: { right: "members" } },
        { path: "consents", name: "consents", component: () => import("./views/portal/ConsentsView.vue"), meta: { right: "members" } },
        // guided procedures: the list, and one of them step by step (?step=…)
        { path: "guides", name: "guides", component: () => import("./views/guides/GuidesView.vue"), meta: { right: "members" } },
        { path: "guides/:id(\\d+)", name: "guide", component: () => import("./views/guides/GuideRun.vue"), meta: { right: "members" } },
        { path: "fees/:tab?", name: "fees", component: () => import("./views/fees/FeesView.vue"), meta: { right: "fees" } },
        { path: "messages/sent/:id(\\d+)", name: "message", component: () => import("./views/messages/MessageDetail.vue"), meta: { right: "messages" } },
        { path: "messages/:tab?", name: "messages", component: () => import("./views/messages/MessagesView.vue"), meta: { right: "messages" } },
        { path: "reports/:tab?", name: "reports", component: () => import("./views/reports/ReportsView.vue"), meta: { right: "statistics" } },
        { path: "mail/:tab?", name: "mail", component: () => import("./views/mail/MailView.vue"), meta: { right: "club" } },
        { path: "attendance/:tab?", name: "attendance", component: () => import("./views/attendance/AttendanceView.vue"), meta: { right: "attendance" } },
        { path: "assembly/:tab?", name: "assembly", component: () => import("./views/assembly/AssemblyView.vue"), meta: { right: "assembly.minutes" } },
        { path: "competitions/:tab?", name: "competitions", component: () => import("./views/competitions/CompetitionsView.vue"), meta: { right: "competitions" } },
        { path: "training/:tab?", name: "training", component: () => import("./views/training/TrainingView.vue"), meta: { right: "training" } },
        { path: "workhours/:tab?", name: "workhours", component: () => import("./views/workhours/WorkhoursView.vue"), meta: { right: "workhours" } },
        { path: "badges/:tab?", name: "badges", component: () => import("./views/badges/BadgesView.vue"), meta: { right: "badges" } },
        { path: "honours/:tab?", name: "honours", component: () => import("./views/honours/HonoursView.vue"), meta: { right: "honours" } },
        { path: "qualifications/:tab?", name: "qualifications", component: () => import("./views/qualifications/QualificationsView.vue"), meta: { right: "qualifications" } },
        { path: "memberarea/:tab?", name: "memberarea", component: () => import("./views/memberarea/MemberAreaView.vue"), meta: { right: "memberarea" } },
        { path: "pettycash/:tab?", name: "pettycash", component: () => import("./views/pettycash/PettyCashView.vue"), meta: { right: "pettycash" } },
        { path: "donations/:tab?", name: "donations", component: () => import("./views/donations/DonationsView.vue"), meta: { right: "donations" } },
        { path: "facilities/:tab?", name: "facilities", component: () => import("./views/facilities/FacilitiesView.vue"), meta: { right: "facilities" } },
        { path: "coachpay/:tab?", name: "coachpay", component: () => import("./views/coachpay/CoachPayView.vue"), meta: { right: "coachpay" } },
        { path: "homepage/:tab?", name: "homepage", component: () => import("./views/homepage/HomepageView.vue"), meta: { right: "homepage" } },
        { path: "documents", name: "documents", component: () => import("./views/documents/DocumentSearch.vue"), meta: { right: "documents.search" } },
        { path: "settings/:tab?", name: "settings", component: () => import("./views/SettingsView.vue") },
      ],
    },
  ],
});

/** The first page this account may open: the first one its menu shows (a treasurer's, a website editor's, and so on),
 * else the backups for the backup role, else its own account. */
export function startPage(): RouteLocationRaw {
  const first = visibleEntries()[0];
  if (first) return { name: first.key };
  return { name: "settings", params: { tab: can("backup") ? "backup" : "account" } };
}

router.beforeEach(async (to) => {
  if (!to.matched.some((r) => r.meta.admin)) return true;
  if (!me.value) await loadMe();
  if (!me.value) return { name: "login", query: { next: to.fullPath } };
  const right = to.meta.right as string | undefined;
  if (right && !can(right)) return startPage();
  return true;
});

// The session ended while working (expired, signed out elsewhere): back to the sign-in, then to the same page.
whenSignedOut(() => {
  const current = router.currentRoute.value;
  if (current.matched.some((r) => r.meta.admin)) {
    void router.replace({ name: "login", query: { next: current.fullPath } });
  }
});
