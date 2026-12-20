import { describe, expect, it } from "vitest";

import { signatureProblem } from "./signature";

describe("signatureProblem", () => {
  it("refuses a dot", () => {
    expect(signatureProblem([[[0.5, 0.5]]], 3)).toBe("empty");
    expect(signatureProblem([[[0.5, 0.5], [0.5, 0.5]]], 3)).toBe("empty");
  });
  it("refuses a tiny scribble", () => {
    expect(signatureProblem([[[0.5, 0.5], [0.52, 0.51], [0.53, 0.5]]], 3)).toBe("small");
  });
  it("accepts a fifth of the width", () => {
    expect(signatureProblem([[[0.1, 0.5], [0.3, 0.5]]], 3)).toBeNull();
  });
  it("accepts a long path in a small box", () => {
    const zigzag: [number, number][] = Array.from({ length: 40 }, (_, i) => [0.5 + (i % 2) * 0.05, 0.5]);
    expect(signatureProblem([zigzag], 3)).toBeNull();
  });
  it("measures height in units of the width", () => {
    // 0.25 of a 3:1 pad's height is 0.083 of its width: too small
    expect(signatureProblem([[[0.5, 0.4], [0.5, 0.65]]], 3)).toBe("small");
    expect(signatureProblem([[[0.5, 0.2], [0.5, 0.65]]], 2)).toBeNull();
  });
});
