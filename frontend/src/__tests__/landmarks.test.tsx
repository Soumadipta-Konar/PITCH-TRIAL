import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import RootLayout from "../app/layout";

describe("RootLayout landmark accessibility (Issue #2: WCAG region)", () => {
  it("contains the top simulation banner inside a banner/header landmark", () => {
    render(
      <RootLayout>
        <main>Main content</main>
      </RootLayout>,
    );
    const banner = screen.getByRole("banner");
    expect(banner.textContent).toContain("Simulation");
    expect(banner.textContent).toContain("Not financial advice");
  });
});
