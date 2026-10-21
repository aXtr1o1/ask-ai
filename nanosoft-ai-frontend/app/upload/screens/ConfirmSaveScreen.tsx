"use client";

import { IconCircleCheck } from "@tabler/icons-react";
import Link from "next/link";
import { STATUS_LABEL } from "@/app/upload/lib/constants";
import type { Source } from "@/app/upload/lib/types";
import { Badge, Button, Card } from "../components/ui";

/** Step 6 — summary before persisting, then the success state once saved. */
export function ConfirmSaveScreen({
  source,
  saved,
  onSave,
  onBack,
}: {
  source: Source;
  saved: boolean;
  onSave: () => void;
  onBack: () => void;
}) {
  const modules = source.modules.filter((m) => m.included);
  const fields = modules.flatMap((m) => m.fields.filter((f) => f.included));
  const stats = [
    { label: "Modules", value: modules.length },
    { label: "Fields", value: fields.length },
    { label: "Enum values", value: fields.reduce((n, f) => n + f.enums.length, 0) },
    { label: "Mandatory fields", value: fields.filter((f) => f.mandatory).length },
    { label: "Relationships", value: source.relationships.length },
    { label: "Records", value: modules.reduce((n, m) => n + m.recordCount, 0) },
  ];

  if (saved) {
    return (
      <Card className="mx-auto mt-6 max-w-xl p-8 text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-success-soft text-success">
          <IconCircleCheck size={30} />
        </div>
        <h2 className="text-xl font-extrabold">Source saved</h2>
        <p className="mt-1 text-sm text-muted">
          <b>{source.name}</b> is stored with its metadata and records. It is ready for Ask AI once the integration layer is connected.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <Link href="/">
            <Button variant="primary">Back to chat</Button>
          </Link>
          <Link href={`/upload/${source.id}`}>
            <Button>View source</Button>
          </Link>
          <Link href="/upload/new">
            <Button>Add another</Button>
          </Link>
        </div>
      </Card>
    );
  }

  return (
    <div>
      <h2 className="text-xl font-extrabold">Confirm and save</h2>
      <p className="mt-1 text-sm text-muted">Everything below is written to PostgreSQL: metadata into the schema tables, source rows into data_records as JSONB.</p>

      <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-3">
        {stats.map((s) => (
          <Card key={s.label} className="p-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-muted">{s.label}</div>
            <div className="mt-1 text-2xl font-extrabold">{s.value.toLocaleString()}</div>
          </Card>
        ))}
      </div>

      <Card className="mt-4">
        <div className="flex items-center justify-between border-b px-4 py-3">
          <div className="text-sm font-bold">{source.name}</div>
          <Badge tone="primary">{STATUS_LABEL[source.status]}</Badge>
        </div>
        <ul className="divide-y">
          {modules.map((m) => (
            <li key={m.id} className="flex items-start justify-between gap-4 px-4 py-3">
              <div className="min-w-0">
                <div className="text-sm font-bold">{m.name}</div>
                <div className="truncate text-xs text-muted">{m.description || "No description"}</div>
              </div>
              <div className="shrink-0 text-right text-xs text-muted">
                {m.fields.filter((f) => f.included).length} fields
                <br />
                {m.recordCount.toLocaleString()} rows
              </div>
            </li>
          ))}
        </ul>
      </Card>

      <div className="mt-6 flex items-center justify-between">
        <Button variant="ghost" onClick={onBack}>
          Back to semantics
        </Button>
        <Button variant="primary" onClick={onSave}>
          Save source
        </Button>
      </div>
    </div>
  );
}
