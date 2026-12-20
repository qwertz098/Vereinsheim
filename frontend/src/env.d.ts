/// <reference types="vite/client" />

declare module "*.vue" {
  import type { DefineComponent } from "vue";
  const component: DefineComponent<object, object, unknown>;
  export default component;
}

interface WbIcon {
  (name: string, extraClass?: string): string;
  names: string[];
  style(choice: string, scheme: string): string;
}

interface Window {
  wbIcon: WbIcon;
}
