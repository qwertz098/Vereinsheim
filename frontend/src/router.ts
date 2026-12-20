import { createRouter, createWebHistory } from "vue-router";

import { access, loadMe, me } from "./session";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "home", component: () => import("./views/PublicHome.vue") },
    { path: "/admin/login", name: "login", component: () => import("./views/LoginView.vue") },
    {
      path: "/admin",
      component: () => import("./views/AdminLayout.vue"),
      meta: { admin: true },
      children: [
        { path: "", redirect: { name: "settings" } },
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
  return { name: "login", query: access.value === "unreachable" ? { unreachable: "1" } : { next: to.fullPath } };
});
