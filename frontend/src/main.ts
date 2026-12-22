import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "./vendor/wb-icons.css";
import "./vendor/wb-icons.js";
import "./styles.css";

import { createApp } from "vue";

import App from "./App.vue";
import { i18n, startLocale } from "./i18n";
import { router } from "./router";
import { loadLook } from "./theme";

document.documentElement.dataset.icons = "fine";
void loadLook();
const app = createApp(App).use(i18n).use(router); // the first page loads beside the texts
void startLocale().then(() => app.mount("#app"));
