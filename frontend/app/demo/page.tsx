"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import ScenarioPicker from "@/components/ScenarioPicker";
import UploadForm from "@/components/UploadForm";
import { fetchScenarios, prepareRun } from "@/lib/api";
import type { ScenarioSummary } from "@/lib/types";

export default function DemoPage() {
  const router = useRouter();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [text, setText] = useState("");
  const [loadedFrom, setLoadedFrom] = useState<string | null>(null);
  const formRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchScenarios()
      .then(setScenarios)
      .catch((err) => setLoadError(String(err.message ?? err)));
  }, []);

  function handlePick(scenario: ScenarioSummary) {
    setText(scenario.raw_input_text);
    setLoadedFrom(scenario.title);
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  async function start(uploaded_text: string) {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const { run_id } = await prepareRun({ uploaded_text });
      router.push(`/demo/${run_id}`);
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-6 py-16">
      <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">
        New application
      </p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">Run a loan application</h1>
      <p className="mt-2 text-[var(--muted)]">
        Pick one of the 5 preset scenarios to load it below for review, or write
        your own application from scratch — either way, you can edit every
        detail before running it.
      </p>

      {submitError && (
        <div className="animate-fade-in-up mt-6 rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">
          {submitError}
        </div>
      )}

      {loadError && (
        <div className="animate-fade-in-up mt-6 rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">
          Failed to load scenarios: {loadError}. Is the backend running at the
          configured NEXT_PUBLIC_API_BASE_URL?
        </div>
      )}

      <section className="mt-10">
        <h2 className="flex items-center gap-2 text-sm font-medium text-[var(--muted)]">
          <span className="h-px flex-1 bg-[var(--border)]" />
          Preset scenarios
          <span className="h-px flex-1 bg-[var(--border)]" />
        </h2>
        <div className="mt-4">
          <ScenarioPicker scenarios={scenarios} disabled={submitting} onPick={handlePick} />
        </div>
      </section>

      <section ref={formRef} className="mt-10">
        {loadedFrom && (
          <p className="animate-fade-in-up mb-2 flex items-center gap-2 text-xs text-[var(--muted)]">
            <span className="text-[var(--accent)]">●</span>
            Loaded from <span className="font-medium text-[var(--text)]">{loadedFrom}</span> —
            edit anything below before running it.
          </p>
        )}
        <UploadForm
          value={text}
          onChange={setText}
          disabled={submitting}
          onSubmit={start}
        />
      </section>

      {submitting && (
        <p className="animate-fade-in-up mt-6 flex items-center gap-2 text-sm text-[var(--muted)]">
          <span className="h-2 w-2 animate-pulse rounded-full bg-[var(--accent)]" />
          Starting run…
        </p>
      )}
    </main>
  );
}
