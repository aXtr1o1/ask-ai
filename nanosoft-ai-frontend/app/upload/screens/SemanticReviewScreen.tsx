"use client";

import { IconArrowRight, IconCheck, IconChevronDown, IconPlus, IconTrash } from "@tabler/icons-react";
import { useState } from "react";
import { RELATIONSHIP_TYPES, SEMANTIC_TYPES } from "@/app/upload/lib/constants";
import { findField, moduleName, patchField, patchModule, patchRelationship } from "@/app/upload/lib/sourceEdit";
import type { EnumValue, FieldMeta, RelationshipMeta, RelationshipType, SemanticType, Source } from "@/app/upload/lib/types";
import { cx, uid } from "@/app/upload/lib/utils";
import { ModuleList } from "../components/ModuleList";
import { AiTag, Badge, Button, Card, EmptyState, Input, Label, Select, Tabs, Textarea, Toggle } from "../components/ui";

type Tab = "fields" | "relationships";

/** Step 5 — Human confirmation 2: review and edit the AI-generated semantic metadata. */
export function SemanticReviewScreen({
  source,
  onChange,
  onConfirm,
  onBack,
}: {
  source: Source;
  onChange: (s: Source) => void;
  onConfirm: () => void;
  onBack: () => void;
}) {
  const [tab, setTab] = useState<Tab>("fields");
  const [activeId, setActiveId] = useState(source.modules[0]?.id ?? "");
  const active = source.modules.find((m) => m.id === activeId) ?? source.modules[0];
  if (!active) return null;

  const pending = source.modules.reduce((n, m) => n + m.fields.filter((f) => f.included && f.aiSuggested).length, 0)
    + source.relationships.filter((r) => r.aiSuggested).length;

  const acceptAll = () => {
    onChange({
      ...source,
      modules: source.modules.map((m) => ({ ...m, fields: m.fields.map((f) => ({ ...f, aiSuggested: false })) })),
      relationships: source.relationships.map((r) => ({ ...r, aiSuggested: false })),
    });
  };

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-extrabold">Review semantic metadata</h2>
          <p className="mt-1 text-sm text-muted">AI proposed names, descriptions, enums, mandatory fields and relationships. Edit anything that is wrong.</p>
        </div>
        <Button size="sm" onClick={acceptAll} disabled={pending === 0}>
          <IconCheck size={14} /> Accept all ({pending})
        </Button>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-[250px_1fr]">
        <div>
          <Label>Modules</Label>
          <ModuleList modules={source.modules} activeId={active.id} onSelect={(id) => { setActiveId(id); setTab("fields"); }} />
        </div>

        <div className="min-w-0">
          <Tabs
            tabs={[
              { key: "fields", label: "Fields", count: active.fields.filter((f) => f.included).length },
              { key: "relationships", label: "Relationships", count: source.relationships.length },
            ]}
            value={tab}
            onChange={setTab}
          />

          {tab === "fields" ? (
            <div className="mt-4 space-y-4">
              <Card className="p-4">
                <Label>Module description</Label>
                <Textarea rows={2} value={active.description} onChange={(e) => onChange(patchModule(source, active.id, { description: e.target.value }))} />
              </Card>
              <div className="space-y-2">
                {active.fields
                  .filter((f) => f.included)
                  .map((f) => (
                    <FieldCard
                      key={f.id}
                      field={f}
                      onPatch={(patch) => onChange(patchField(source, active.id, f.id, { aiSuggested: false, ...patch }))}
                      onAccept={() => onChange(patchField(source, active.id, f.id, { aiSuggested: false }))}
                    />
                  ))}
              </div>
            </div>
          ) : (
            <RelationshipsPanel source={source} onChange={onChange} />
          )}
        </div>
      </div>

      <div className="mt-6 flex items-center justify-between gap-3">
        <Button variant="ghost" onClick={onBack}>
          Back to structure
        </Button>
        <Button variant="primary" onClick={onConfirm}>
          Confirm metadata
        </Button>
      </div>
    </div>
  );
}

// ── Field editor ─────────────────────────────────────────────────────────────

function FieldCard({ field: f, onPatch, onAccept }: { field: FieldMeta; onPatch: (p: Partial<FieldMeta>) => void; onAccept: () => void }) {
  const [open, setOpen] = useState(false);

  const setEnum = (id: string, patch: Partial<EnumValue>) => onPatch({ enums: f.enums.map((e) => (e.id === id ? { ...e, ...patch } : e)) });

  return (
    <Card className={cx(open && "border-primary-border")}>
      <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 px-4 py-3 text-left" aria-expanded={open}>
        <IconChevronDown size={16} className={cx("shrink-0 text-muted transition-transform", open && "rotate-180")} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-bold">{f.semanticName || f.canonicalName}</span>
            <span className="font-mono text-xs text-muted">{f.canonicalName}</span>
          </div>
          <p className="mt-0.5 truncate text-xs text-muted">{f.description || "No description"}</p>
        </div>
        <div className="hidden shrink-0 items-center gap-1.5 sm:flex">
          {f.aiSuggested && <AiTag />}
          {f.mandatory && <Badge tone="danger">Required</Badge>}
          {f.enums.length > 0 && <Badge tone="info">{f.enums.length} enums</Badge>}
          <Badge>{f.semanticType ?? "—"}</Badge>
          <Badge>{f.dataType}</Badge>
        </div>
      </button>

      {open && (
        <div className="space-y-4 border-t px-4 py-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <Label>Canonical name</Label>
              <Input value={f.canonicalName} onChange={(e) => onPatch({ canonicalName: e.target.value })} className="font-mono" />
            </div>
            <div>
              <Label>Semantic name</Label>
              <Input value={f.semanticName} onChange={(e) => onPatch({ semanticName: e.target.value })} />
            </div>
            <div>
              <Label>Semantic type</Label>
              <Select value={f.semanticType ?? ""} options={["", ...SEMANTIC_TYPES]} onChange={(e) => onPatch({ semanticType: (e.target.value || null) as SemanticType | null })} />
            </div>
            <div>
              <Label>Source column</Label>
              <Input value={f.sourceName} readOnly className="font-mono text-muted" />
            </div>
          </div>

          <div>
            <Label>Description</Label>
            <Textarea rows={2} value={f.description} onChange={(e) => onPatch({ description: e.target.value })} />
          </div>

          <div className="rounded-lg border bg-raised p-3">
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-bold">Mandatory field</div>
                <div className="text-xs text-muted">Records are expected to always have a value here.</div>
              </div>
              <Toggle checked={f.mandatory} onChange={(v) => onPatch({ mandatory: v, mandatoryReason: v ? f.mandatoryReason : "" })} label="Mandatory" />
            </div>
            {f.mandatory && (
              <div className="mt-3">
                <Label>Reason</Label>
                <Input value={f.mandatoryReason} onChange={(e) => onPatch({ mandatoryReason: e.target.value })} placeholder="Why is this field required?" />
              </div>
            )}
          </div>

          <div>
            <Label
              hint={
                <button onClick={() => onPatch({ enums: [...f.enums, { id: uid("enm"), value: "", description: "" }] })} className="flex items-center gap-1 text-xs font-semibold text-primary">
                  <IconPlus size={13} /> Add value
                </button>
              }
            >
              Enum values
            </Label>
            {f.enums.length === 0 ? (
              <p className="text-xs text-muted">Not an enum field.</p>
            ) : (
              <div className="space-y-2">
                {f.enums.map((e) => (
                  <div key={e.id} className="grid grid-cols-[1fr_2fr_auto] gap-2">
                    <Input value={e.value} placeholder="Value" onChange={(ev) => setEnum(e.id, { value: ev.target.value })} className="py-1.5" />
                    <Input value={e.description} placeholder="What this value means" onChange={(ev) => setEnum(e.id, { description: ev.target.value })} className="py-1.5" />
                    <button aria-label="Remove enum value" onClick={() => onPatch({ enums: f.enums.filter((x) => x.id !== e.id) })} className="px-1 text-muted hover:text-danger">
                      <IconTrash size={16} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {f.aiSuggested && (
            <div className="flex justify-end">
              <Button size="sm" onClick={onAccept}>
                <IconCheck size={14} /> Accept suggestion
              </Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

// ── Relationships ────────────────────────────────────────────────────────────

function RelationshipsPanel({ source, onChange }: { source: Source; onChange: (s: Source) => void }) {
  const modules = source.modules.filter((m) => m.included);

  const add = () => {
    const [a, b] = [modules[0], modules[1] ?? modules[0]];
    if (!a) return;
    const rel: RelationshipMeta = {
      id: uid("rel"),
      fromModuleId: a.id,
      fromFieldId: a.fields.find((f) => f.included)?.id ?? "",
      toModuleId: b.id,
      toFieldId: b.fields.find((f) => f.included)?.id ?? "",
      type: "many-to-one",
      description: "",
      aiSuggested: false,
    };
    onChange({ ...source, relationships: [...source.relationships, rel] });
  };

  const fieldOptions = (moduleId: string) => {
    const m = source.modules.find((x) => x.id === moduleId);
    return (m?.fields.filter((f) => f.included) ?? []).map((f) => ({ value: f.id, label: f.canonicalName }));
  };
  const moduleOptions = modules.map((m) => ({ value: m.id, label: m.name }));

  return (
    <div className="mt-4 space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted">Links between fields across modules, used to join data when answering a question.</p>
        <Button size="sm" onClick={add}>
          <IconPlus size={14} /> Add relationship
        </Button>
      </div>

      {source.relationships.length === 0 && (
        <EmptyState icon={<IconArrowRight size={22} />} title="No relationships" body="No links between modules were detected. You can add one manually." />
      )}

      {source.relationships.map((r) => (
        <Card key={r.id} className="p-4">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
            <span className="font-bold">
              {moduleName(source, r.fromModuleId)}.<span className="font-mono">{findField(source, r.fromModuleId, r.fromFieldId)?.canonicalName ?? "?"}</span>
            </span>
            <IconArrowRight size={15} className="text-primary" />
            <span className="font-bold">
              {moduleName(source, r.toModuleId)}.<span className="font-mono">{findField(source, r.toModuleId, r.toFieldId)?.canonicalName ?? "?"}</span>
            </span>
            <Badge tone="info">{r.type}</Badge>
            {r.aiSuggested && <AiTag />}
            <button aria-label="Remove relationship" onClick={() => onChange({ ...source, relationships: source.relationships.filter((x) => x.id !== r.id) })} className="ml-auto text-muted hover:text-danger">
              <IconTrash size={16} />
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <Label>From module</Label>
              <Select value={r.fromModuleId} options={moduleOptions} onChange={(e) => onChange(patchRelationship(source, r.id, { fromModuleId: e.target.value, fromFieldId: fieldOptions(e.target.value)[0]?.value ?? "", aiSuggested: false }))} />
            </div>
            <div>
              <Label>From field</Label>
              <Select value={r.fromFieldId} options={fieldOptions(r.fromModuleId)} onChange={(e) => onChange(patchRelationship(source, r.id, { fromFieldId: e.target.value, aiSuggested: false }))} />
            </div>
            <div>
              <Label>To module</Label>
              <Select value={r.toModuleId} options={moduleOptions} onChange={(e) => onChange(patchRelationship(source, r.id, { toModuleId: e.target.value, toFieldId: fieldOptions(e.target.value)[0]?.value ?? "", aiSuggested: false }))} />
            </div>
            <div>
              <Label>To field</Label>
              <Select value={r.toFieldId} options={fieldOptions(r.toModuleId)} onChange={(e) => onChange(patchRelationship(source, r.id, { toFieldId: e.target.value, aiSuggested: false }))} />
            </div>
            <div>
              <Label>Type</Label>
              <Select value={r.type} options={RELATIONSHIP_TYPES} onChange={(e) => onChange(patchRelationship(source, r.id, { type: e.target.value as RelationshipType, aiSuggested: false }))} />
            </div>
          </div>
          <div className="mt-3">
            <Label>Description</Label>
            <Textarea rows={2} value={r.description} onChange={(e) => onChange(patchRelationship(source, r.id, { description: e.target.value, aiSuggested: false }))} />
          </div>
        </Card>
      ))}
    </div>
  );
}
