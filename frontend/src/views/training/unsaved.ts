// Ask before a page with a plan that is not saved is left: by a link of the app, a reload or closing the tab. The page
// asks `mayLeave` itself before its own "back".
import { onBeforeUnmount } from "vue";
import { useI18n } from "vue-i18n";
import { onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";

export function useUnsaved(unsaved: () => boolean): { mayLeave: () => boolean } {
  const { t } = useI18n();
  const mayLeave = () => !unsaved() || confirm(t("common.discardChanges"));
  function warn(event: BeforeUnloadEvent): void {
    if (unsaved()) event.preventDefault();
  }
  window.addEventListener("beforeunload", warn);
  onBeforeUnmount(() => window.removeEventListener("beforeunload", warn));
  onBeforeRouteLeave(mayLeave);
  onBeforeRouteUpdate(mayLeave);
  return { mayLeave };
}
