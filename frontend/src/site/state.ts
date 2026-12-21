// The website's frame (menu, look), loaded once by SiteLayout and shared by its pages.
import { ref } from "vue";

import { api } from "../api";
import { fullName } from "../theme";
import type { Site } from "./types";

export const site = ref<Site | null>(null);

export async function loadSite(): Promise<Site> {
  site.value = await api.get<Site>("/public/homepage/site");
  return site.value;
}

/** The tab's title and description for a page of the website (the server already sends them for the first page). */
export function setHead(title: string, description = ""): void {
  document.title = title ? `${title} – ${fullName()}` : fullName();
  let meta = document.querySelector<HTMLMetaElement>('meta[name="description"]');
  if (!meta) {
    meta = document.createElement("meta");
    meta.name = "description";
    document.head.appendChild(meta);
  }
  meta.content = description || site.value?.description || "";
}
