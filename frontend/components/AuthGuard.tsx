"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";

import { fetchMe } from "@/lib/api";
import { clearSession, getToken } from "@/lib/auth";

type Status = "checking" | "ok" | "error";

export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [status, setStatus] = useState<Status>("checking");
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState<string | null>(null);

  useEffect(() => {
    if (pathname === "/login") return;

    if (!getToken()) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    fetchMe()
      .then((me) => {
        if (cancelled) return;
        setEmail(me.email);
        setStatus("ok");
      })
      .catch((err) => {
        if (cancelled) return;
        // A 401 already triggers a hard redirect to /login inside
        // lib/api.ts's authedFetch — this branch mainly covers genuine
        // connectivity failures (backend unreachable, etc.).
        setError(err instanceof Error ? err.message : "Failed to verify session.");
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [pathname, router]);

  if (pathname === "/login") return <>{children}</>;

  if (status === "checking") {
    return (
      <div className="flex min-h-screen items-center justify-center gap-2 text-sm text-[var(--muted)]">
        <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[var(--border)] border-t-[var(--accent)]" />
        Checking session…
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-sm text-red-300">{error}</p>
        <button
          onClick={() => window.location.reload()}
          className="rounded-md border border-[var(--border)] px-4 py-1.5 text-sm hover:border-[var(--accent)]"
        >
          Retry
        </button>
      </div>
    );
  }

  function handleLogout() {
    clearSession();
    router.push("/login");
  }

  return (
    <>
      <div className="flex items-center justify-end gap-4 border-b border-[var(--border)] bg-[var(--bg-elevated)] px-6 py-2 text-xs">
        {email && <span className="text-[var(--muted)]">{email}</span>}
        <button onClick={handleLogout} className="font-medium text-[var(--accent)] hover:underline">
          Log out
        </button>
      </div>
      {children}
    </>
  );
}
