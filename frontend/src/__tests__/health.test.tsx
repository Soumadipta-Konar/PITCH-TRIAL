import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import HomePage from "../app/page";

describe("HomePage health smoke test", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          service: "pitchtrial-backend",
          offline_mode: true,
          simulation: true,
        }),
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders PitchTrial heading and backend health status", async () => {
    render(<HomePage />);
    expect(screen.getByText("PitchTrial Investment Arena")).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByText("pitchtrial-backend")).toBeTruthy();
    });
  });
});
