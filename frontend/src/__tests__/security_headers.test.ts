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

  it("sets Content-Security-Policy header covering API and Gnani blob media (Issue #3)", async () => {
    const rules = await nextConfig.headers!();
    const catchAll = rules.find((r) => r.source === "/(.*)");
    const csp = catchAll?.headers.find((h) => h.key === "Content-Security-Policy");
    expect(csp).toBeDefined();
    expect(csp?.value).toContain("default-src 'self'");
    expect(csp?.value).toContain("frame-ancestors 'none'");
    expect(csp?.value).toContain("object-src 'none'");
    expect(csp?.value).toContain("media-src 'self' blob:");
  });

  it("sets X-Content-Type-Options: nosniff on all routes (Issue #4)", async () => {
    const rules = await nextConfig.headers!();
    const catchAll = rules.find((r) => r.source === "/(.*)");
    expect(catchAll?.headers).toContainEqual({
      key: "X-Content-Type-Options",
      value: "nosniff",
    });
  });

  it("sets Permissions-Policy preserving self microphone for voice mode (Issue #5)", async () => {
    const rules = await nextConfig.headers!();
    const catchAll = rules.find((r) => r.source === "/(.*)");
    expect(catchAll?.headers).toContainEqual({
      key: "Permissions-Policy",
      value: "camera=(), geolocation=(), microphone=(self)",
    });
  });

  it("sets Referrer-Policy header on all routes (Batch 2 Issue #1)", async () => {
    const rules = await nextConfig.headers!();
    const catchAll = rules.find((r) => r.source === "/(.*)");
    expect(catchAll?.headers).toContainEqual({
      key: "Referrer-Policy",
      value: "strict-origin-when-cross-origin",
    });
  });
});
