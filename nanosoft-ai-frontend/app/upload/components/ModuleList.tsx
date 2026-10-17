"use client";

import { IconTable } from "@tabler/icons-react";
import type { ModuleMeta } from "@/app/upload/lib/types";
import { cx } from "@/app/upload/lib/utils";
import { Toggle } from "./ui";

/** Left-hand list of modules (sheets / endpoints). Optional include toggle for Review 1. */
export function ModuleList({
  modules,
  activeId,
  onSelect,
  onToggle,
}: {
  modules: ModuleMeta[];
  activeId: string;
  onSelect: (id: string) => void;
  onToggle?: (id: string, included: boolean) => void;
}) {
  return (
    <ul className="space-y-1.5">
      {modules.map((m) => (
        <li key={m.id}>
          <div
            className={cx(
              "flex items-center gap-2 rounded-lg border px-3 py-2.5 transition-colors",
              m.id === activeId ? "border-primary-border bg-primary-soft" : "bg-surface hover:bg-raised",
              !m.included && "opacity-55",
            )}
          >
            <button onClick={() => onSelect(m.id)} className="flex min-w-0 flex-1 items-center gap-2.5 text-left">
              <IconTable size={17} className="shrink-0 text-primary" />
              <span className="min-w-0">
                <span className="block truncate text-sm font-bold">{m.name}</span>
                <span className="block text-xs text-muted">
                  {m.fields.filter((f) => f.included).length} fields · {m.recordCount.toLocaleString()} rows
                </span>
              </span>
            </button>
            {onToggle && <Toggle checked={m.included} onChange={(v) => onToggle(m.id, v)} label={`Include ${m.name}`} />}
          </div>
        </li>
      ))}
    </ul>
  );
}

/** First few raw rows of a module, so reviewers can sanity-check types. */
export function SampleRows({ module, limit = 5 }: { module: ModuleMeta; limit?: number }) {
  const cols = module.fields.filter((f) => f.included).map((f) => f.sourceName);
  const rows = module.records.slice(0, limit);
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-left text-xs">
        <thead className="bg-raised text-muted">
          <tr>
            {cols.map((c) => (
              <th key={c} className="whitespace-nowrap px-3 py-2 font-semibold">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t">
              {cols.map((c) => (
                <td key={c} className="max-w-[200px] truncate whitespace-nowrap px-3 py-1.5 font-mono">
                  {String(r[c] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
