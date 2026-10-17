"use client";

import { IconLoader2 } from "@tabler/icons-react";
import { Card, ProgressBar } from "../components/ui";

/** Shared "working…" screen for Discover, Analyze and Save. Purely presentational. */
export function ProgressScreen({
  title,
  subtitle,
  label,
  pct,
}: {
  title: string;
  subtitle: string;
  label: string;
  pct?: number; // omit for an indeterminate state
}) {
  return (
    <Card className="mx-auto mt-10 max-w-lg p-8 text-center">
      <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-lg bg-primary-soft text-primary">
        <IconLoader2 size={24} className="animate-spin" />
      </div>
      <h2 className="text-lg font-extrabold">{title}</h2>
      <p className="mt-1 text-sm text-muted">{subtitle}</p>
      <div className="mt-6">
        {pct !== undefined ? <ProgressBar pct={pct} /> : <div className="h-1.5 w-full animate-pulse rounded-full bg-raised" />}
        <p className="mt-2 text-xs font-semibold text-muted" aria-live="polite">
          {label}
          {pct !== undefined && ` — ${pct}%`}
        </p>
      </div>
    </Card>
  );
}
