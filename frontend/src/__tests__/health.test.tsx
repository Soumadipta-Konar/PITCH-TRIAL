import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { OnboardingForm } from "../components/OnboardingForm";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("OnboardingForm component smoke test", () => {
  it("renders onboarding fields and live implied post-money valuation", () => {
    render(<OnboardingForm />);
    expect(screen.getByText("Enter the Investment Arena")).toBeTruthy();
    expect(screen.getByLabelText("Startup Name")).toBeTruthy();
    // Default 1.5Cr for 800 bps (8%) -> implied ₹18.75 Cr
    expect(screen.getByText(/18\.75 Cr/)).toBeTruthy();

    const toggle = screen.getByText("What do bps & valuation mean?");
    fireEvent.click(toggle);
    expect(screen.getByText(/Basis Points \(bps\):/)).toBeTruthy();
  });
});
