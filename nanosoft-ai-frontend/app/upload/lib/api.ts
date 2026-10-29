/**
 * Mock API layer. Every screen talks to the "backend" only through these
 * functions, so REST or GraphQL can replace this file without touching the UI.
 * State lives in memory and is mirrored to localStorage for the demo.
 */
import { SOURCE_STATUS } from "./constants";
import { analyzeModules } from "./mockAnalysis";
import { buildModule, discoverFromFile } from "./parser";
import { buildSampleModules } from "./sampleData";
import type { ApiConfig, ModuleMeta, RelationshipMeta, Source } from "./types";
import { sleep, uid } from "./utils";

const STORAGE_KEY = "nanosoft-schema-sources-v1";
const STORED_ROWS_PER_MODULE = 100; // keep localStorage small; real backend stores everything

let store: Source[] | null = null;

function seedSource(): Source {
  const { modules, relationships } = analyzeModules(buildSampleModules());
  const now = new Date().toISOString();
  return {
    id: uid("src"),
    name: "Facility Management (Demo)",
    type: "api",
    status: SOURCE_STATUS.SAVED,
    connectionConfig: {
      url: "https://demo.nanosoft.example/api",
      method: "POST",
      authType: "bearer",
      authValue: "",
      headers: [],
      recordsPath: "data",
    },
    modules,
    relationships,
    createdAt: now,
    updatedAt: now,
  };
}

function load(): Source[] {
  if (store) return store;
  try {
    const raw = typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
    if (raw) {
      store = JSON.parse(raw) as Source[];
      return store;
    }
  } catch {
    /* fall through to seed */
  }
  store = [seedSource()];
  persist();
  return store;
}

function persist() {
  if (!store || typeof window === "undefined") return;
  try {
    const slim = store.map((s) => ({
      ...s,
      modules: s.modules.map((m) => ({ ...m, records: m.records.slice(0, STORED_ROWS_PER_MODULE) })),
    }));
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(slim));
  } catch {
    /* storage full or blocked — in-memory copy still works */
  }
}

const clone = <T,>(v: T): T => structuredClone(v);

// ── Sources ────────────────────────────────────────────────────────────────

export async function listSources(): Promise<Source[]> {
  await sleep(250);
  return clone(load()).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}

export async function getSource(id: string): Promise<Source | null> {
  await sleep(200);
  const found = load().find((s) => s.id === id);
  return found ? clone(found) : null;
}

export async function deleteSource(id: string): Promise<void> {
  await sleep(150);
  store = load().filter((s) => s.id !== id);
  persist();
}

// ── Ingest + discovery (steps 1–2) ─────────────────────────────────────────

export async function uploadFileSource(file: File, type: "csv" | "excel", name: string): Promise<Source> {
  await sleep(500); // pretend upload
  const now = new Date().toISOString();
  return {
    id: uid("src"),
    name: name || file.name,
    type,
    status: SOURCE_STATUS.UPLOADED,
    connectionConfig: { fileName: file.name, sizeBytes: file.size },
    modules: [],
    relationships: [],
    createdAt: now,
    updatedAt: now,
    // File kept only for the discovery call below; never serialized.
    ...({ __file: file } as object),
  } as Source;
}

export async function connectApiSource(config: ApiConfig, name: string): Promise<Source> {
  await sleep(500);
  const now = new Date().toISOString();
  return {
    id: uid("src"),
    name: name || new URL(config.url).hostname,
    type: "api",
    status: SOURCE_STATUS.UPLOADED,
    connectionConfig: config,
    modules: [],
    relationships: [],
    createdAt: now,
    updatedAt: now,
  };
}

export async function testApiConnection(config: ApiConfig): Promise<{ ok: boolean; message: string; latencyMs: number }> {
  if (!config.url?.trim()) {
    return { ok: false, message: "Enter a valid URL to test.", latencyMs: 0 };
  }
  const backendBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
  try {
    const res = await fetch(`${backendBaseUrl}/api/source/test-connection`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ config }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { ok: false, message: data.message || `HTTP ${res.status}`, latencyMs: 0 };
    }
    return data;
  } catch (err: any) {
    return { ok: false, message: err?.message || "Failed to reach backend connection tester.", latencyMs: 0 };
  }
}

/** Step 2: discover modules, fields, types and sample rows. */
export async function discoverSource(source: Source): Promise<Source> {
  let modules: ModuleMeta[];
  const file = (source as unknown as { __file?: File }).__file;
  if (source.type === "api") {
    const apiConfig = source.connectionConfig as ApiConfig;
    if (apiConfig?.url && process.env.NEXT_PUBLIC_USE_MOCKS !== "true") {
      const backendBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
      const res = await fetch(`${backendBaseUrl}/api/source/fetch-data`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: apiConfig }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) {
        throw new Error(data.message || `HTTP ${res.status}: Failed to fetch realtime API records.`);
      }
      const records: Record<string, unknown>[] = data.records || [];
      if (records.length === 0) {
        throw new Error("Connected to REST API but 0 records were found at the specified endpoint/path.");
      }
      const moduleName = source.name || apiConfig.url.split("/").filter(Boolean).pop() || "REST API";
      modules = data.module && Array.isArray(data.module.fields) ? [data.module] : [buildModule(moduleName, apiConfig.url, records)];
    } else {
      await sleep(1000);
      modules = buildSampleModules();
    }
  } else if (file) {
    modules = await discoverFromFile(file, source.type);
  } else {
    throw new Error("The uploaded file is no longer available. Please upload it again.");
  }
  return { ...source, modules, status: SOURCE_STATUS.DISCOVERED, updatedAt: new Date().toISOString() };
}

// ── Review 1 → Analyze (steps 3–4) ─────────────────────────────────────────

export async function markReviewed(source: Source): Promise<Source> {
  await sleep(250);
  return { ...source, status: SOURCE_STATUS.REVIEWED, updatedAt: new Date().toISOString() };
}

export type AnalysisProgress = (stage: string, pct: number) => void;

export async function runSemanticAnalysis(source: Source, onProgress: AnalysisProgress): Promise<Source> {
  const stages = [
    "Reading module structure",
    "Generating canonical and semantic types",
    "Detecting enum values",
    "Identifying mandatory fields",
    "Inferring relationships",
  ];
  for (let i = 0; i < stages.length; i += 1) {
    onProgress(stages[i], Math.round((i / (stages.length + 1)) * 100));
    await sleep(400);
  }

  const active = source.modules
    .filter((m) => m.included)
    .map((m) => ({ ...m, fields: m.fields.map((f) => ({ ...f })) }));
  let { modules, relationships } = analyzeModules(active);

  // Invoke backend AI agent to generate dynamic module & field descriptions
  onProgress("AI Agent: Generating module & field descriptions...", 85);
  try {
    const backendBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
    const res = await fetch(`${backendBaseUrl}/api/source/generate-descriptions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ modules }),
    });
    if (res.ok) {
      const data = await res.json().catch(() => null);
      if (data && Array.isArray(data.modules) && data.modules.length > 0) {
        modules = data.modules;
      }
    }
  } catch (err) {
    console.warn("AI description agent not reached, using structural descriptions:", err);
  }

  onProgress("Finalizing semantic review", 100);
  await sleep(300);

  return { ...source, modules, relationships, status: SOURCE_STATUS.ANALYZED, updatedAt: new Date().toISOString() };
}

// ── Review 2 → Save (steps 5–6) ────────────────────────────────────────────

export async function confirmSemantics(source: Source): Promise<Source> {
  await sleep(250);
  return { ...source, status: SOURCE_STATUS.CONFIRMED, updatedAt: new Date().toISOString() };
}

export async function saveSource(source: Source, onProgress: (label: string, pct: number) => void): Promise<Source> {
  const steps = ["Saving source", "Saving module and field metadata", "Saving enums and relationships", "Writing data records"];
  for (let i = 0; i < steps.length; i += 1) {
    onProgress(steps[i], Math.round((i / steps.length) * 100));
    await sleep(650);
  }
  onProgress("Done", 100);
  const { __file: _drop, ...rest } = source as Source & { __file?: File };
  void _drop;
  const saved: Source = { ...rest, status: SOURCE_STATUS.SAVED, updatedAt: new Date().toISOString() };
  const list = load().filter((s) => s.id !== saved.id);
  store = [saved, ...list];
  persist();
  return clone(saved);
}

export type { RelationshipMeta };
