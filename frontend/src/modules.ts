// Which optional modules the club uses (Settings › Modules); the app shows only those.
import { reactive } from "vue";

import { api } from "./api";

export const modules = reactive<Record<string, boolean>>({});

export async function loadModules(): Promise<void> {
  Object.assign(modules, await api.get<Record<string, boolean>>("/public/club/modules"));
}
