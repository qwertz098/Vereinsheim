// A file from a link command (the token goes in the body, never in an address): fetched, then saved by the browser.
import { ApiError } from "../../api";
import { currentLocale } from "../../i18n";

export async function downloadPost(path: string, body: unknown, fallbackName: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Vereinsheim": "1", "Accept-Language": currentLocale() },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "offline", "");
  }
  if (!response.ok) {
    const err = (await response.json().catch(() => ({}))) as { code?: string; detail?: string };
    throw new ApiError(response.status, err.code ?? "internal", err.detail ?? "");
  }
  const name = /filename="?([^";]+)"?/.exec(response.headers.get("content-disposition") ?? "")?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
