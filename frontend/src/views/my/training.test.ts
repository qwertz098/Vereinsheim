import { expect, test } from "vitest";

import { nextOf, type MySession } from "./training";

const s = (key: string, cancelled = false) => ({ key, cancelled }) as MySession;

test("the start page shows the next trainings up to the first that takes place", () => {
  expect(nextOf([])).toEqual([]);
  expect(nextOf([s("a"), s("b")]).map((x) => x.key)).toEqual(["a"]);
  expect(nextOf([s("a", true), s("b"), s("c")]).map((x) => x.key)).toEqual(["a", "b"]);
  expect(nextOf([s("a", true), s("b", true)]).map((x) => x.key)).toEqual(["a"]); // holidays: one is enough
});
