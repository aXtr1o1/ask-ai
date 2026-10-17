import type { FieldMeta, ModuleMeta, RelationshipMeta, Source } from "./types";

// Small immutable-update helpers shared by the review screens.

export function patchModule(source: Source, moduleId: string, patch: Partial<ModuleMeta>): Source {
  return { ...source, modules: source.modules.map((m) => (m.id === moduleId ? { ...m, ...patch } : m)) };
}

export function patchField(source: Source, moduleId: string, fieldId: string, patch: Partial<FieldMeta>): Source {
  return {
    ...source,
    modules: source.modules.map((m) =>
      m.id === moduleId ? { ...m, fields: m.fields.map((f) => (f.id === fieldId ? { ...f, ...patch } : f)) } : m,
    ),
  };
}

export function patchRelationship(source: Source, relId: string, patch: Partial<RelationshipMeta>): Source {
  return { ...source, relationships: source.relationships.map((r) => (r.id === relId ? { ...r, ...patch } : r)) };
}

export function findField(source: Source, moduleId: string, fieldId: string): FieldMeta | undefined {
  return source.modules.find((m) => m.id === moduleId)?.fields.find((f) => f.id === fieldId);
}

export function moduleName(source: Source, moduleId: string): string {
  return source.modules.find((m) => m.id === moduleId)?.name ?? "?";
}
