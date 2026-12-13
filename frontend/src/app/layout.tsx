import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PitchTrial — Adversarial Investment Arena",
  description:
    "Don't ask AI for validation. Fight for it. Simulated multi-agent startup pitch arena.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-arena-ground text-arena-ink antialiased font-sans">
        <header className="border-b border-arena-border bg-arena-navy px-4 py-2 text-xs text-arena-muted flex items-center justify-between">
          <span className="font-mono uppercase tracking-widest text-arena-accent">
            Simulation
          </span>
          <span>
            All investments, equity, and negotiations in PitchTrial are simulated. Not financial advice.
          </span>
        </header>
        {children}
      </body>
    </html>
  );
}
