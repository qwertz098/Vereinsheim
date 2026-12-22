// The unit tests have every language's texts from the start (in the app they are loaded one by one, i18n.ts).
import { loadLocale } from "./i18n";

await Promise.all([loadLocale("en"), loadLocale("de")]);
