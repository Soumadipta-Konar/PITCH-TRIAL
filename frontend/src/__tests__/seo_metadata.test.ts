import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { metadata } from "../app/layout";
import robots from "../app/robots";
import sitemap from "../app/sitemap";

describe("SEO & Open Graph metadata (ArgosX #2-#5)", () => {
  it("defines canonical link and complete Open Graph tags with existing public image", () => {
    expect(metadata.metadataBase?.toString()).toBe("https://pitch-trail.vercel.app/");
    expect(metadata.alternates?.canonical).toBe("/");
    expect(metadata.openGraph).toMatchObject({
      title: expect.stringContaining("PitchTrial"),
      description: expect.stringContaining("Fight for it"),
      type: "website",
    });

    const images = Array.isArray(metadata.openGraph?.images)
      ? metadata.openGraph.images
      : [];
    expect(images.length).toBeGreaterThan(0);

    const ogImagePath = path.resolve(process.cwd(), "public/og-image.png");
    expect(fs.existsSync(ogImagePath)).toBe(true);
  });

  it("exposes /robots.txt pointing to sitemap and protecting private session paths", () => {
    const config = robots();
    expect(config.sitemap).toBe("https://pitch-trail.vercel.app/sitemap.xml");
    const firstRule = Array.isArray(config.rules) ? config.rules[0] : config.rules;
    expect(firstRule.allow).toBe("/");
    expect(firstRule.disallow).toEqual(["/arena/", "/api/"]);
  });

  it("exposes /sitemap.xml containing the root canonical URL", () => {
    const entries = sitemap();
    expect(entries.length).toBeGreaterThanOrEqual(1);
    expect(entries[0].url).toBe("https://pitch-trail.vercel.app");
  });
});
