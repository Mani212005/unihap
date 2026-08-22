import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

describe("SITE_URL", () => {
  const originalValue = process.env.NEXT_PUBLIC_SITE_URL;

  beforeEach(() => {
    vi.resetModules();
  });

  afterEach(() => {
    if (originalValue === undefined) {
      delete process.env.NEXT_PUBLIC_SITE_URL;
    } else {
      process.env.NEXT_PUBLIC_SITE_URL = originalValue;
    }
  });

  it("falls back to localhost when the env var is an empty string", async () => {
    process.env.NEXT_PUBLIC_SITE_URL = "";
    const { SITE_URL } = await import("./constants");
    expect(SITE_URL).toBe("http://localhost:3000");
    expect(() => new URL(SITE_URL)).not.toThrow();
  });

  it("falls back to localhost when the env var is unset", async () => {
    delete process.env.NEXT_PUBLIC_SITE_URL;
    const { SITE_URL } = await import("./constants");
    expect(SITE_URL).toBe("http://localhost:3000");
  });

  it("uses the env var when it is a real value", async () => {
    process.env.NEXT_PUBLIC_SITE_URL = "https://example.com";
    const { SITE_URL } = await import("./constants");
    expect(SITE_URL).toBe("https://example.com");
  });
});
