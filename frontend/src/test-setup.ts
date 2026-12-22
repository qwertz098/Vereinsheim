// The unit tests have every language's texts from the start (in the app they are loaded one by one, i18n.ts).
import "./vendor/wb-icons.js"; // the icon set, as main.ts loads it
import { loadLocale } from "./i18n";

await Promise.all([loadLocale("en"), loadLocale("de")]);
