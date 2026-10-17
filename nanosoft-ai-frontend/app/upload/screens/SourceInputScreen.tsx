"use client";

import { IconApi, IconCloudUpload, IconFileSpreadsheet, IconFileTypeCsv, IconPlugConnected, IconPlus, IconX } from "@tabler/icons-react";
import { useRef, useState } from "react";
import { connectApiSource, testApiConnection, uploadFileSource } from "@/app/upload/lib/api";
import type { ApiConfig, Source, SourceType } from "@/app/upload/lib/types";
import { cx, formatBytes } from "@/app/upload/lib/utils";
import { Button, Card, ErrorNote, Input, Label, Select } from "../components/ui";

const TABS: { key: SourceType; label: string; icon: typeof IconApi }[] = [
  { key: "csv", label: "CSV file", icon: IconFileTypeCsv },
  { key: "excel", label: "Excel workbook", icon: IconFileSpreadsheet },
  { key: "api", label: "REST API", icon: IconApi },
];

const ACCEPT: Record<"csv" | "excel", string> = { csv: ".csv,text/csv", excel: ".xlsx,.xls" };

const EMPTY_API: ApiConfig = { url: "", method: "GET", authType: "none", authValue: "", headers: [], recordsPath: "" };

/** Step 1 — Ingest. Emits an `uploaded` Source; discovery happens in the next step. */
export function SourceInputScreen({ onSubmit }: { onSubmit: (source: Source) => void }) {
  const [type, setType] = useState<SourceType>("csv");
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [api, setApi] = useState<ApiConfig>(EMPTY_API);
  const [test, setTest] = useState<{ ok: boolean; message: string; latencyMs: number } | null>(null);
  const [testing, setTesting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const switchType = (t: SourceType) => {
    setType(t);
    setFile(null);
    setError("");
  };

  const pickFile = (f: File | undefined) => {
    if (!f) return;
    const ok = type === "csv" ? /\.csv$/i.test(f.name) : /\.(xlsx|xls)$/i.test(f.name);
    if (!ok) {
      setError(type === "csv" ? "Please choose a .csv file." : "Please choose an .xlsx or .xls file.");
      return;
    }
    setError("");
    setFile(f);
    if (!name) setName(f.name.replace(/\.[^.]+$/, ""));
  };

  const canSubmit = type === "api" ? api.url.trim().length > 0 : !!file;

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const source =
        type === "api" ? await connectApiSource(api, name.trim()) : await uploadFileSource(file!, type, name.trim());
      onSubmit(source);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the source.");
      setBusy(false);
    }
  };

  const runTest = async () => {
    setTesting(true);
    setTest(await testApiConnection(api));
    setTesting(false);
  };

  return (
    <div>
      <h2 className="text-xl font-extrabold">Add a data source</h2>
      <p className="mt-1 text-sm text-muted">Choose how your data arrives. The structure is discovered in the next step.</p>

      <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-3">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => switchType(key)}
            className={cx(
              "flex items-center gap-3 rounded-xl border p-3.5 text-left transition-colors",
              type === key ? "border-primary-border bg-primary-soft" : "bg-surface hover:bg-raised",
            )}
          >
            <Icon size={22} className={type === key ? "text-primary" : "text-muted"} />
            <span className="text-sm font-bold">{label}</span>
          </button>
        ))}
      </div>

      <Card className="mt-4 p-5">
        <div className="mb-5">
          <Label>Source name</Label>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Facility Management" />
        </div>

        {type !== "api" ? (
          <>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                pickFile(e.dataTransfer.files?.[0]);
              }}
              onClick={() => inputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
              className={cx(
                "flex cursor-pointer flex-col items-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors",
                dragging ? "drop-active" : "hover:bg-raised",
              )}
            >
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-lg bg-primary-soft text-primary">
                <IconCloudUpload size={24} />
              </div>
              <p className="text-sm font-bold">Drag and drop your {type === "csv" ? "CSV" : "Excel"} file here</p>
              <p className="mt-1 text-xs text-muted">or click to browse — {type === "csv" ? ".csv" : ".xlsx, .xls"}</p>
              <input ref={inputRef} type="file" accept={ACCEPT[type]} className="hidden" onChange={(e) => pickFile(e.target.files?.[0])} />
            </div>

            {file && (
              <div className="mt-3 flex items-center justify-between rounded-lg border bg-raised px-3 py-2.5">
                <div className="flex items-center gap-2.5 text-sm">
                  {type === "csv" ? <IconFileTypeCsv size={18} className="text-primary" /> : <IconFileSpreadsheet size={18} className="text-primary" />}
                  <span className="font-semibold">{file.name}</span>
                  <span className="text-xs text-muted">{formatBytes(file.size)}</span>
                </div>
                <button onClick={() => setFile(null)} aria-label="Remove file" className="text-muted hover:text-text">
                  <IconX size={16} />
                </button>
              </div>
            )}
          </>
        ) : (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-[110px_1fr]">
              <div>
                <Label>Method</Label>
                <Select value={api.method} onChange={(e) => setApi({ ...api, method: e.target.value as "GET" | "POST" })} options={["GET", "POST"]} />
              </div>
              <div>
                <Label>Endpoint URL</Label>
                <Input value={api.url} onChange={(e) => setApi({ ...api, url: e.target.value })} placeholder="https://api.example.com/v1/records" />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Label>Authentication</Label>
                <Select
                  value={api.authType}
                  onChange={(e) => setApi({ ...api, authType: e.target.value as ApiConfig["authType"] })}
                  options={[
                    { value: "none", label: "None" },
                    { value: "bearer", label: "Bearer token" },
                    { value: "api_key", label: "API key" },
                    { value: "basic", label: "Basic (user:password)" },
                  ]}
                />
              </div>
              <div>
                <Label>Credential</Label>
                <Input
                  type="password"
                  disabled={api.authType === "none"}
                  value={api.authValue}
                  onChange={(e) => setApi({ ...api, authValue: e.target.value })}
                  placeholder={api.authType === "none" ? "Not required" : "Paste credential"}
                />
              </div>
            </div>
            <div>
              <Label>Records path (optional)</Label>
              <Input value={api.recordsPath} onChange={(e) => setApi({ ...api, recordsPath: e.target.value })} placeholder="e.g. data.items" />
            </div>
            <div>
              <Label
                hint={
                  <button onClick={() => setApi({ ...api, headers: [...api.headers, { key: "", value: "" }] })} className="flex items-center gap-1 text-xs font-semibold text-primary">
                    <IconPlus size={13} /> Add header
                  </button>
                }
              >
                Headers
              </Label>
              {api.headers.length === 0 && <p className="text-xs text-muted">No custom headers.</p>}
              <div className="space-y-2">
                {api.headers.map((h, i) => (
                  <div key={i} className="flex gap-2">
                    <Input value={h.key} placeholder="Header" onChange={(e) => setApi({ ...api, headers: api.headers.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)) })} />
                    <Input value={h.value} placeholder="Value" onChange={(e) => setApi({ ...api, headers: api.headers.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)) })} />
                    <button aria-label="Remove header" onClick={() => setApi({ ...api, headers: api.headers.filter((_, j) => j !== i) })} className="px-1 text-muted hover:text-danger">
                      <IconX size={16} />
                    </button>
                  </div>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={runTest} loading={testing} disabled={!api.url.trim()}>
                <IconPlugConnected size={16} /> Test connection
              </Button>
              {test && (
                <span className={cx("text-sm font-semibold", test.ok ? "text-success" : "text-danger")}>
                  {test.message}
                  {test.ok && <span className="ml-1 font-normal text-muted">({test.latencyMs} ms)</span>}
                </span>
              )}
            </div>
          </div>
        )}

        {error && (
          <div className="mt-4">
            <ErrorNote>{error}</ErrorNote>
          </div>
        )}
      </Card>

      <div className="mt-5 flex justify-end">
        <Button variant="primary" onClick={submit} disabled={!canSubmit} loading={busy}>
          Continue to discovery
        </Button>
      </div>
    </div>
  );
}
