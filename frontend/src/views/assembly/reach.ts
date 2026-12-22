import type { InvitePreview } from "./types";

/** Who gets an e-mail and who a letter. Without a mail server nobody gets an e-mail: inviting turns them into letters
 * when the body allows letters (assembly_invite). */
export function reachOf(p: InvitePreview | null): { emails: number; letters: number } {
  if (!p) return { emails: 0, letters: 0 };
  if (!p.email_ready && p.forms.includes("post")) return { emails: 0, letters: p.letters + p.emails };
  return { emails: p.emails, letters: p.letters };
}
