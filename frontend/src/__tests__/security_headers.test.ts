import { describe, expect, it } from "vitest";
import nextConfig from "../../next.config";

describe("Next.js security headers (Issue #1: clickjacking protection)", () => {
  it("sets X-Frame-Options: DENY on all routes", async () => {
    expect(typeof nextConfig.headers).toBe("function");
    const rules = await nextConfig.headers!();
    const catchAll = rules.find((r) => r.source === "/(.*)");
    expect(catchAll).toBeDefined();
    expect(catchAll?.headers).toContainEqual({
      key: "X-Frame-Options",
      value: "DENY",
    });
  });
});
