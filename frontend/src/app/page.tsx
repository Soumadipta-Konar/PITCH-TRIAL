"use client";

import { useEffect, useState } from "react";

interface HealthPayload {
  status: string;
  service: string;
  offline_mode: boolean;
  simulation: boolean;
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function HomePage() {
  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/health`)
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return (await res.json()) as HealthPayload;
      })
      .then((data) => {
        if (active) {
          setHealth(data);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Backend unreachable");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="mx-auto max-w-4xl px-6 py-16">
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-arena-accent">
        Stage 01 Foundation
      </p>
      <h1 className="mt-3 font-editorial text-4xl font-semibold tracking-tight text-arena-ink">
        PitchTrial Investment Arena
      </h1>
      <p className="mt-4 max-w-2xl text-base leading-relaxed text-arena-muted">
        Don&apos;t ask AI for validation. Fight for it. Every claim is challenged against
        evidence and governed by deterministic negotiation rules.
      </p>

      <section
        aria-label="Backend health status"
        className="mt-10 rounded-lg border border-arena-border bg-arena-navy p-6"
      >
        <h2 className="text-sm font-semibold uppercase tracking-wider text-arena-muted">
          System Health Check
        </h2>
        {health ? (
          <dl className="mt-4 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-arena-muted">Status</dt>
              <dd className="mt-1 font-mono text-arena-success">{health.status}</dd>
            </div>
            <div>
              <dt className="text-arena-muted">Service</dt>
              <dd className="mt-1 font-mono">{health.service}</dd>
            </div>
            <div>
              <dt className="text-arena-muted">Offline Mode</dt>
              <dd className="mt-1 font-mono">{String(health.offline_mode)}</dd>
            </div>
            <div>
              <dt className="text-arena-muted">Simulation</dt>
              <dd className="mt-1 font-mono text-arena-accent">{String(health.simulation)}</dd>
            </div>
          </dl>
        ) : error ? (
          <p className="mt-3 text-sm text-arena-danger" role="alert">
            Backend unreachable ({error}). Start the FastAPI server on {API_BASE}.
          </p>
        ) : (
          <p className="mt-3 text-sm text-arena-muted">Checking backend connection…</p>
        )}
      </section>
    </main>
  );
}
