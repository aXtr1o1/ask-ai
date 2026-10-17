// Placeholder lifecycle statuses — replace once the team confirms the real values.
export const SOURCE_STATUS = {
  UPLOADED: "uploaded",
  DISCOVERED: "discovered",
  REVIEWED: "reviewed",
  ANALYZED: "analyzed",
  CONFIRMED: "confirmed",
  SAVED: "saved",
} as const;

export type SourceStatus = (typeof SOURCE_STATUS)[keyof typeof SOURCE_STATUS];

export const STATUS_LABEL: Record<SourceStatus, string> = {
  uploaded: "Uploaded",
  discovered: "Discovered",
  reviewed: "Reviewed",
  analyzed: "Analyzed",
  confirmed: "Confirmed",
  saved: "Saved",
};

export const STATUS_TONE: Record<SourceStatus, "neutral" | "info" | "primary" | "success"> = {
  uploaded: "neutral",
  discovered: "info",
  reviewed: "info",
  analyzed: "primary",
  confirmed: "primary",
  saved: "success",
};

export const WIZARD_STEPS = [
  { key: "ingest", title: "Ingest", hint: "CSV, Excel or REST API" },
  { key: "discover", title: "Discover", hint: "Detect modules and fields" },
  { key: "review1", title: "Review structure", hint: "Correct what was found" },
  { key: "analyze", title: "Analyze", hint: "AI semantic metadata" },
  { key: "review2", title: "Review semantics", hint: "Edit AI suggestions" },
  { key: "save", title: "Save", hint: "Persist to PostgreSQL" },
] as const;

export type WizardStepKey = (typeof WIZARD_STEPS)[number]["key"];

export const DATA_TYPES = ["string", "integer", "float", "boolean", "date", "timestamp"] as const;

export const SEMANTIC_TYPES = [
  "identifier",
  "name",
  "status",
  "category",
  "currency",
  "date",
  "description",
  "quantity",
  "foreign_key",
  "text",
] as const;

export const RELATIONSHIP_TYPES = ["one-to-one", "one-to-many", "many-to-one"] as const;
