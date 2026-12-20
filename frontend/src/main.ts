import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "./vendor/wb-icons.css";
import "./vendor/wb-icons.js";
import "./styles.css";

import { createApp } from "vue";

import App from "./App.vue";
import { currentLocale, i18n } from "./i18n";
import { router } from "./router";
import { loadLook } from "./theme";

document.documentElement.lang = currentLocale();
document.documentElement.dataset.icons = "fine";
void loadLook();
createApp(App).use(i18n).use(router).mount("#app");
