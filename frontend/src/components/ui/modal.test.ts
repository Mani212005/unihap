import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// Modal must portal to document.body: rendered inline under an ancestor with
// backdrop-filter/filter/transform (e.g. the landing header), `position: fixed`
// anchors to that ancestor instead of the viewport.
describe("Modal", () => {
  it("renders through a portal into document.body", () => {
    const source = readFileSync(new URL("./modal.tsx", import.meta.url), "utf8");
    expect(source).toMatch(/createPortal\(/);
    expect(source).toMatch(/document\.body/);
  });
});
