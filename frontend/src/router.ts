import { createRouter, createWebHistory } from "vue-router";

import { whenSignedOut } from "./api";
import { loadMe, me } from "./session";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "home", component: () => import("./views/PublicHome.vue") },
    { path: "/admin/login", name: "login", component: () => import("./views/LoginView.vue") },
    { path: "/join", name: "join", component: () => import("./views/public/JoinView.vue") },
    { path: "/consent", name: "consent", component: () => import("./views/public/ConsentView.vue") },
    { path: "/mail-password", name: "mail-password", component: () => import("./views/public/MailPasswordView.vue") },
    { path: "/unsubscribe", name: "unsubscribe", component: () => import("./views/public/UnsubscribeView.vue") },
    { path: "/cancel", name: "cancel", component: () => import("./views/public/CancelView.vue") },
    {
      path: "/admin",
      component: () => import("./views/AdminLayout.vue"),
      meta: { admin: true },
      children: [
        { path: "", redirect: { name: "members" } },
        { path: "members", name: "members", component: () => import("./views/members/MembersView.vue") },
        { path: "members/:id", name: "member", component: () => import("./views/members/MemberEdit.vue") },
        { path: "families", name: "families", component: () => import("./views/members/FamiliesView.vue") },
        { path: "structure", name: "structure", component: () => import("./views/members/StructureView.vue") },
        { path: "portal", name: "portal", component: () => import("./views/portal/PortalView.vue") },
        { path: "consents", name: "consents", component: () => import("./views/portal/ConsentsView.vue") },
        { path: "fees/:tab?", name: "fees", component: () => import("./views/fees/FeesView.vue") },
        { path: "messages/sent/:id(\\d+)", name: "message", component: () => import("./views/messages/MessageDetail.vue") },
        { path: "messages/:tab?", name: "messages", component: () => import("./views/messages/MessagesView.vue") },
        { path: "mail/:tab?", name: "mail", component: () => import("./views/mail/MailView.vue") },
        { path: "settings/:tab?", name: "settings", component: () => import("./views/SettingsView.vue") },
      ],
    },
    { path: "/:rest(.*)*", name: "not-found", component: () => import("./views/NotFound.vue") },
  ],
});

router.beforeEach(async (to) => {
  if (!to.matched.some((r) => r.meta.admin)) return true;
  if (!me.value) await loadMe();
  if (me.value) return true;
  return { name: "login", query: { next: to.fullPath } };
});

// The session ended while working (expired, signed out elsewhere): back to the sign-in, then to the same page.
whenSignedOut(() => {
  const current = router.currentRoute.value;
  if (current.matched.some((r) => r.meta.admin)) {
    void router.replace({ name: "login", query: { next: current.fullPath } });
  }
});
