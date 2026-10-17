"use client";

import { useState } from "react";
import { DATA_TYPES } from "@/app/upload/lib/constants";
import { patchField, patchModule } from "@/app/upload/lib/sourceEdit";
import type { DataType, Source } from "@/app/upload/lib/types";
import { cx } from "@/app/upload/lib/utils";
import { ModuleList, SampleRows } from "../components/ModuleList";
import { Button, Card, Input, Label, Select, Toggle } from "../components/ui";

/** Step 3 — Human confirmation 1: correct the discovered structure before AI analysis. */
export function DiscoveryReviewScreen({
  source,
  onChange,
  onContinue,
  onBack,
}: {
  source: Source;
  onChange: (s: Source) => void;
  onContinue: () => void;
  onBack: () => void;
}) {
  const [activeId, setActiveId] = useState(source.modules[0]?.id ?? "");
  const active = source.modules.find((m) => m.id === activeId) ?? source.modules[0];
  const includedModules = source.modules.filter((m) => m.included);
  const includedFields = includedModules.reduce((n, m) => n + m.fields.filter((f) => f.included).length, 0);

  if (!active) return null;

  return (
    <div>
      <h2 className="text-xl font-extrabold">Review discovered structure</h2>
      <p className="mt-1 text-sm text-muted">
        Found {source.modules.length} module{source.modules.length === 1 ? "" : "s"}. Rename things, fix data types and untick anything that should not be analyzed.
      </p>

      <div className="mt-5 grid gap-4 md:grid-cols-[250px_1fr]">
        <div>
          <Label>Modules</Label>
          <ModuleList
            modules={source.modules}
            activeId={active.id}
            onSelect={setActiveId}
            onToggle={(id, included) => onChange(patchModule(source, id, { included }))}
          />
        </div>

        <div className="min-w-0 space-y-4">
          <Card className="p-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <Label>Module name</Label>
                <Input value={active.name} onChange={(e) => onChange(patchModule(source, active.id, { name: e.target.value }))} />
              </div>
              <div>
                <Label>Source reference</Label>
                <Input value={active.sourceRef} readOnly className="text-muted" />
              </div>
            </div>
          </Card>

          <Card className={cx(!active.included && "opacity-55")}>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="text-xs text-muted">
                  <tr>
                    <th className="w-14 px-4 py-2.5 font-semibold">Use</th>
                    <th className="px-2 py-2.5 font-semibold">Source column</th>
                    <th className="px-2 py-2.5 font-semibold">Field name</th>
                    <th className="w-36 px-2 py-2.5 font-semibold">Type</th>
                    <th className="px-2 py-2.5 font-semibold">Sample values</th>
                  </tr>
                </thead>
                <tbody>
                  {active.fields.map((f) => (
                    <tr key={f.id} className={cx("border-t", !f.included && "opacity-50")}>
                      <td className="px-4 py-2">
                        <Toggle checked={f.included} onChange={(v) => onChange(patchField(source, active.id, f.id, { included: v }))} label={`Include ${f.sourceName}`} />
                      </td>
                      <td className="px-2 py-2 font-mono text-xs text-muted">{f.sourceName}</td>
                      <td className="px-2 py-2">
                        <Input
                          value={f.canonicalName}
                          onChange={(e) => onChange(patchField(source, active.id, f.id, { canonicalName: e.target.value }))}
                          className="py-1.5"
                        />
                      </td>
                      <td className="px-2 py-2">
                        <Select
                          value={f.dataType}
                          options={DATA_TYPES}
                          onChange={(e) => onChange(patchField(source, active.id, f.id, { dataType: e.target.value as DataType }))}
                          className="py-1.5"
                        />
                      </td>
                      <td className="max-w-[220px] truncate px-2 py-2 font-mono text-xs text-muted">{f.samples.join(" · ") || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div>
            <Label>Sample rows</Label>
            <SampleRows module={active} />
          </div>
        </div>
      </div>

      <div className="mt-6 flex items-center justify-between gap-3">
        <Button variant="ghost" onClick={onBack}>
          Back
        </Button>
        <div className="flex items-center gap-3">
          <span className="hidden text-xs text-muted sm:inline">
            {includedModules.length} modules · {includedFields} fields selected
          </span>
          <Button variant="primary" onClick={onContinue} disabled={includedFields === 0}>
            Confirm and run AI analysis
          </Button>
        </div>
      </div>
    </div>
  );
}
