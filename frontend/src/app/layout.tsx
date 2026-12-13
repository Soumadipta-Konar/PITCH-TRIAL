import type { Metadata } from "next";
import "./globals.css";

const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.trim() || "https://pitch-trail.vercel.app";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: "PitchTrial — Adversarial Investment Arena",
  description:
    "Don't ask AI for validation. Fight for it. Simulated multi-agent startup pitch arena with skeptical AI investors, evidence-gated persuasion, and deterministic deal math.",
  alternates: {
    canonical: "/",
  },
  openGraph: {
    title: "PitchTrial — Adversarial Investment Arena",
    description:
      "Don't ask AI for validation. Fight for it. Pitch to skeptical AI investors enforcing finite budgets, hidden agendas, and deterministic INR/BPS deal math.",
    url: "/",
    siteName: "PitchTrial",
    type: "website",
    images: [
      {
        url: "/og-image.png",
        width: 1280,
        height: 720,
        alt: "PitchTrial — Adversarial Investment Arena",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "PitchTrial — Adversarial Investment Arena",
    description:
      "Don't ask AI for validation. Fight for it. Simulated multi-agent startup pitch arena.",
    images: ["/og-image.png"],
  },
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
