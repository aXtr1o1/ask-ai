import type { EnumValue, FieldMeta, ModuleMeta, RelationshipMeta, SemanticType } from "./types";
import { toTitle, uid } from "./utils";

/**
 * REPLACEABLE: stands in for the AI semantic-analysis agent. Pure heuristics
 * over names and sample values — no network, no model.
 */

function guessSemanticType(f: FieldMeta, distinct: number, total: number): SemanticType {
  const n = f.canonicalName.toLowerCase().trim();
  if (f.dataType === "date" || f.dataType === "timestamp" || /(date|time|timestamp|datetime|year|month|day)/.test(n)) return "date";
  if (/(^|_)(id|idpk|code|no|barcode|number|uuid|guid)$/.test(n)) return "identifier";
  if (/(status|state|stage|phase|lifecycle|condition)/.test(n)) return "status";
  if (/(priority|severity|urgency|tier|level|grade|rank|type|category|classification|kind|mode|class|gender|frequency|role)/.test(n)) return "category";
  if (/^(building|user|customer|vendor|client|facility|asset|person|employee|site|location)_?(name|title)?$/.test(n) || /(^|_)(name|title|label)$/.test(n)) return "name";
  if (/(qty|quantity|count|score|weight|height|length|width|size|hour|minute|second|percent|ratio|rating)/.test(n)) return "quantity";
  if (/(value|amount|cost|price|total|salary|budget|fee|balance)/.test(n)) return "currency";
  if (/(remark|desc|comment|note|detail|summary|address|message)/.test(n)) return "description";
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
      const hasBackendEnums = Array.isArray(f.enums) && f.enums.length > 0;
      const isEnum = hasBackendEnums || ((st === "status" || st === "category") && !/^(building|user|customer|vendor|client|facility|asset|person|employee|site|location|contact|patient|city|company)_?(name|title)?$/i.test(f.canonicalName) && !/(qty|quantity|count|amount|cost|price|total|date|time|timestamp|id|pk|fk|uuid)$/i.test(f.canonicalName) && distinctVals.length > 0 && distinctVals.length <= 10);
      return {
        ...f,
        semanticType: hasBackendEnums && f.semanticType ? f.semanticType : st,
        semanticName: f.semanticName || toTitle(f.canonicalName),
        description: f.description || describeField(mod.name, f, st),
        enums: hasBackendEnums ? f.enums : (isEnum ? buildEnums(distinctVals.sort()) : []),
        mandatory: false,
        mandatoryReason: "",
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
