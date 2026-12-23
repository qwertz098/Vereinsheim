// Texts about a message shared by the log and the detail page (from what the server sends, no logic of its own).
import { i18n } from "../../i18n";
import { heldText, isHeld } from "../../releases";
import type { Message } from "./types";

export function audienceText(m: Message): string {
  const t = i18n.global.t;
  const kind = t(`messages.audience.${m.audience_kind}`);
  return m.audience_names.length ? `${kind}: ${m.audience_names.join(", ")}` : kind;
}

/** The sending job's state, or the counts per status when nothing runs. */
export function stateText(m: Message): string {
  const t = i18n.global.t;
  if (isHeld(m.release)) return heldText(m.release);
  const job = m.job;
  if (job && (job.status === "queued" || job.status === "running")) return t(`messages.job.${job.status}`);
  const parts = Object.entries(m.counts).map(([status, n]) => `${n} ${t(`messages.status.${status}`)}`);
  if (job && job.status !== "done") parts.unshift(t(`messages.job.${job.status}`, { error: job.error }));
  return parts.join(" · ");
}
