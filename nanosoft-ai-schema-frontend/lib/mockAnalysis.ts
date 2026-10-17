import type { EnumValue, FieldMeta, ModuleMeta, RelationshipMeta, SemanticType } from "./types";
import { toTitle, uid } from "./utils";

/**
 * REPLACEABLE: stands in for the AI semantic-analysis agent. Pure heuristics
 * over names and sample values — no network, no model.
 */

function guessSemanticType(f: FieldMeta, distinct: number, total: number): SemanticType {
  const n = f.canonicalName;
  if (f.dataType === "date" || f.dataType === "timestamp") return "date";
  if (/(^|_)(id|idpk|code|no|number)$/.test(n)) return "identifier";
  if (/status|state|stage/.test(n)) return "status";
  if (/(value|amount|cost|price|total|salary)/.test(n)) return "currency";
  if (/(remark|desc|comment|note)/.test(n)) return "description";
  if (/(type|category|priority|mode|class|kind)/.test(n)) return "category";
  if (/name|title/.test(n)) return "name";
  if (/(qty|quantity|count)/.test(n)) return "quantity";
  if (f.dataType === "string" && distinct <= 8 && total >= 10) return "category";
  return "text";
}

function describeField(moduleName: string, f: FieldMeta, st: SemanticType): string {
  const label = f.semanticName.toLowerCase();
  const m = moduleName.toLowerCase();
  switch (st) {
    case "identifier": return `Unique identifier of the ${m} record (${label}).`;
    case "name": return `Human-readable name of the ${m}.`;
    case "status": return `Current lifecycle status of the ${m}.`;
    case "category": return `Classification of the ${m} — ${label}.`;
    case "currency": return `Monetary value for the ${m} (${label}).`;
    case "date": return `Date associated with the ${m} — ${label}.`;
    case "description": return `Free-text notes about the ${m}.`;
    case "quantity": return `Numeric quantity — ${label}.`;
    default: return `${toTitle(f.canonicalName)} for the ${m}.`;
  }
}

function buildEnums(values: string[]): EnumValue[] {
  return values.map((value) => ({
    id: uid("enm"),
    value,
    description: `Records where the value is "${value}".`,
  }));
}

export function analyzeModules(modules: ModuleMeta[]): { modules: ModuleMeta[]; relationships: RelationshipMeta[] } {
  const analyzed = modules.map((mod) => {
    const rows = mod.records;
    const fields = mod.fields.map((f) => {
      if (!f.included) return f;
      const values = rows.map((r) => r[f.sourceName]).filter((v) => v !== "" && v !== null && v !== undefined).map(String);
      const distinctVals = Array.from(new Set(values));
      const st = guessSemanticType(f, distinctVals.length, rows.length);
      const isEnum = (st === "status" || st === "category") && distinctVals.length > 0 && distinctVals.length <= 8;
      const mandatory = !f.isNullable && (st === "identifier" || st === "name" || st === "status");
      return {
        ...f,
        semanticType: st,
        semanticName: f.semanticName || toTitle(f.canonicalName),
        description: f.description || describeField(mod.name, f, st),
        enums: isEnum ? buildEnums(distinctVals.sort()) : f.enums,
        mandatory,
        mandatoryReason: mandatory ? `Always present in the sampled records and ${st === "identifier" ? "identifies the record" : "needed to describe it"}.` : "",
        aiSuggested: true,
      };
    });
    return {
      ...mod,
      description: mod.description || `${mod.name} records imported from ${mod.sourceRef}.`,
      fields,
    };
  });

  // Relationships: same canonical name in two modules, identifier in one of them.
  const relationships: RelationshipMeta[] = [];
  const seen = new Set<string>();
  for (const a of analyzed) {
    for (const fa of a.fields) {
      if (!fa.included || fa.semanticType !== "identifier") continue;
      for (const b of analyzed) {
        if (b.id === a.id) continue;
        const fb = b.fields.find((x) => x.included && x.canonicalName === fa.canonicalName);
        if (!fb) continue;
        const aUnique = new Set(a.records.map((r) => r[fa.sourceName])).size === a.records.length;
        const bUnique = new Set(b.records.map((r) => r[fb.sourceName])).size === b.records.length;
        if (!aUnique || bUnique) continue; // `a` must be the "one" side
        const key = `${b.id}:${fb.id}>${a.id}:${fa.id}`;
        if (seen.has(key)) continue;
        seen.add(key);
        fb.semanticType = "foreign_key";
        relationships.push({
          id: uid("rel"),
          fromModuleId: b.id,
          fromFieldId: fb.id,
          toModuleId: a.id,
          toFieldId: fa.id,
          type: "many-to-one",
          description: `Each ${b.name.toLowerCase()} record belongs to one ${a.name.toLowerCase()} record via ${fa.semanticName.toLowerCase()}.`,
          aiSuggested: true,
        });
      }
    }
  }

  return { modules: analyzed, relationships };
}
