// Texts with pictures of their own (messages): the numbers in the text and the preview.
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";
import { messagePreview, pictureMarkdown, picturesIn, withoutPicture } from "./markdown";

afterEach(() => vi.restoreAllMocks());

describe("pictures of a text", () => {
  it("writes, finds and removes them, whatever their names", () => {
    const text = `Hello\n\n${pictureMarkdown("Plan [new] \\", 2)}\n\n${pictureMarkdown("Hall", 12)}\n\nBye`;
    expect([...picturesIn(text)]).toEqual([2, 12]);
    expect(withoutPicture(text, 2)).toBe("Hello\n\n![Hall](picture:12)\n\nBye");
    expect(withoutPicture(text, 1)).toBe(text);
  });

  it("puts them into the preview; one that is gone loads nothing", async () => {
    vi.spyOn(api, "post").mockResolvedValue({ html: '<img src="picture:1"><img src="picture:2">' });
    expect(await messagePreview("x", (n) => (n === 1 ? "data:image/jpeg;base64,AA" : null))).toBe('<img src="data:image/jpeg;base64,AA"><img src="">');
  });
});
