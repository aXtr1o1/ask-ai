import type { DATA_TYPES, RELATIONSHIP_TYPES, SEMANTIC_TYPES, SourceStatus } from "./constants";

export type SourceType = "csv" | "excel" | "api";
export type DataType = (typeof DATA_TYPES)[number];
export type SemanticType = (typeof SEMANTIC_TYPES)[number];
export type RelationshipType = (typeof RELATIONSHIP_TYPES)[number];

export interface EnumValue {
  id: string;
  value: string;
  description: string;
}

export interface FieldMeta {
  id: string;
  sourceName: string; // original column / key
  sourcePath: string | null; // location in nested sources
  canonicalName: string; // normalized, snake_case
  semanticName: string; // human-friendly meaning, e.g. "Contract Start Date"
  dataType: DataType;
  semanticType: SemanticType | null;
  description: string;
  isNullable: boolean;
  mandatory: boolean;
  mandatoryReason: string;
  enums: EnumValue[];
  samples: string[];
  included: boolean; // Review 1 can drop fields
  aiSuggested: boolean; // set by semantic analysis, cleared once the user edits it
}

export interface ModuleMeta {
  id: string;
  name: string;
  description: string;
  sourceRef: string; // sheet name, endpoint, file name
  included: boolean;
  fields: FieldMeta[];
  records: Record<string, unknown>[]; // actual source rows (data_records.data JSONB)
  recordCount: number;
}

export interface RelationshipMeta {
  id: string;
  fromModuleId: string;
  fromFieldId: string;
  toModuleId: string;
  toFieldId: string;
  type: RelationshipType;
  description: string;
  aiSuggested: boolean;
}

export interface ApiConfig {
  url: string;
  method: "GET" | "POST";
  authType: "none" | "bearer" | "api_key" | "basic";
  authValue: string;
  headers: { key: string; value: string }[];
  recordsPath: string;
  body?: string;
}

export interface Source {
  id: string;
  name: string;
  type: SourceType;
  status: SourceStatus;
  connectionConfig: ApiConfig | { fileName: string; sizeBytes: number } | null;
  modules: ModuleMeta[];
  relationships: RelationshipMeta[];
  createdAt: string;
  updatedAt: string;
}
