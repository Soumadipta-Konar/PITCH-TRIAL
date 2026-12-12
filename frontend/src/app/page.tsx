import { OnboardingForm } from "@/components/OnboardingForm";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="mb-8">
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-arena-accent">
          Adversarial Investment Simulation
        </p>
        <h1 className="mt-2 font-editorial text-4xl font-semibold tracking-tight text-arena-ink sm:text-5xl">
          Don&apos;t ask AI for validation. Fight for it.
        </h1>
        <p className="mt-3 max-w-2xl text-base leading-relaxed text-arena-muted">
          Present your startup to a panel of skeptical investors with hidden agendas, finite
          budgets, persistent objections, and deterministic deal rules.
        </p>
      </div>
      <OnboardingForm />
    </main>
  );
}
