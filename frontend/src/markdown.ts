// Texts written as Markdown outside the website: their preview (made on the server, backend/app/richtext.py), and
// pictures that belong to one text (`picture:<number>`).
import { api } from "./api";

type Html = { html: string };

/** How a page will look: terms, exercises. */
export const pagePreview = async (text: string): Promise<string> => (await api.post<Html>("/text/preview", { text, kind: "page" })).html;

/** How the text of a message will look, with its pictures from where `src` finds them. */
export async function messagePreview(text: string, src: (n: number) => string | null): Promise<string> {
  const { html } = await api.post<Html>("/text/preview", { text, kind: "message" });
  return html.replace(/src="picture:(\d+)"/g, (_, n: string) => `src="${src(Number(n)) ?? ""}"`);
}

/** Markdown that shows picture `n` of a text; brackets and backslashes in its name would end the name early. */
export function pictureMarkdown(name: string, n: number): string {
  return `![${name.replace(/[[\]\\]/g, (c) => `\\${c}`)}](picture:${n})`;
}

const PICTURE = /!\[(?:\\.|[^\]\\])*\]\(picture:(\d+)\)/g;

/** The numbers of the pictures a text shows. */
export const picturesIn = (text: string): Set<number> => new Set([...text.matchAll(PICTURE)].map((m) => Number(m[1])));

/** The text without picture `n`. */
export function withoutPicture(text: string, n: number): string {
  return text.replace(PICTURE, (all, found: string) => (Number(found) === n ? "" : all)).replace(/\n{3,}/g, "\n\n").trim();
}
