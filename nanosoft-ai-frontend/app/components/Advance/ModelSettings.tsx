"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";

export interface ModelChoice {
  model: string;
  reasoning_budget?: number;
  reasoning_level?: string;
}

interface ThinkingSpec {
  type: "budget" | "level";
  allowed: (number | string)[];
  default: number | string;
}

interface CatalogModel {
  id: string;
  label: string;
  thinking: ThinkingSpec;
}

interface Saved {
  model?: string | null;
  reasoning_budget?: number | null;
  reasoning_level?: string | null;
}

interface Props {
  baseUrl: string;
  userId?: string | number | null;
  disabled?: boolean;
  onChange: (choice: ModelChoice | null) => void;
}

/**
 * Model and thinking picker for Advance AI. A Gemini 2.5 model shows a reasoning budget, a
 * Gemini 3 model shows a thinking level, as the gateway's catalog says. The choice applies to the
 * next requests only; "Save as my default" is the one action that stores it.
 */
const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

export default function ModelSettings({ baseUrl, userId, disabled, onChange }: Props) {
  const [catalog, setCatalog] = useState<CatalogModel[]>([]);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [modelId, setModelId] = useState("");
  const [value, setValue] = useState<number | string | null>(null);
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState("");
  const [saving, setSaving] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const current = useMemo(() => catalog.find((m) => m.id === modelId), [catalog, modelId]);

  // Load the catalog and this user's saved default.
  useEffect(() => {
    if (!userId) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`${baseUrl}/api/advance/settings?user_id=${encodeURIComponent(String(userId))}`);
        if (!res.ok) return;
        const data = await res.json();
        if (cancelled) return;
        const models: CatalogModel[] = data.catalog?.models ?? [];
        const sv: Saved | null = data.saved ?? null;
        setCatalog(models);
        setSaved(sv);
        const start = models.find((m) => m.id === sv?.model) ?? models.find((m) => m.id === data.catalog?.default_model) ?? models[0];
        if (!start) return;
        setModelId(start.id);
        const savedValue = start.thinking.type === "budget" ? sv?.reasoning_budget : sv?.reasoning_level;
        setValue(sv?.model === start.id && savedValue != null ? savedValue : start.thinking.default);
      } catch {
        /* the picker is optional: without it requests use the default model */
      }
    })();
    return () => { cancelled = true; };
  }, [baseUrl, userId]);

  // Close the menu on an outside click or Escape.
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!boxRef.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  // Tell the page what the next request should use.
  useEffect(() => {
    if (!current || value == null) { onChangeRef.current(null); return; }
    onChangeRef.current(
      current.thinking.type === "budget"
        ? { model: current.id, reasoning_budget: Number(value) }
        : { model: current.id, reasoning_level: String(value) }
    );
  }, [current, value]);

  if (!userId || catalog.length === 0 || !current) return null;

  const pickModel = (id: string) => {
    const next = catalog.find((m) => m.id === id);
    if (!next) return;
    setModelId(id);
    const sv = saved?.model === id ? (next.thinking.type === "budget" ? saved?.reasoning_budget : saved?.reasoning_level) : null;
    setValue(sv ?? next.thinking.default);
    setStatus("");
  };

  const isDefault =
    saved?.model === current.id &&
    (current.thinking.type === "budget" ? saved?.reasoning_budget === value : saved?.reasoning_level === value);

  const save = async () => {
    setSaving(true);
    setStatus("");
    try {
      const body: Record<string, any> = { user_id: String(userId), model: current.id };
      if (current.thinking.type === "budget") body.reasoning_budget = Number(value);
      else body.reasoning_level = String(value);
      const res = await fetch(`${baseUrl}/api/advance/settings`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Could not save (${res.status})`);
      setSaved(data.saved);
      setStatus("Saved as your default");
    } catch (e: any) {
      setStatus(e?.message || "Could not save");
    } finally {
      setSaving(false);
    }
  };

  const shortLabel = current.label.replace(/ \(preview\)/i, "");
  const valueLabel = current.thinking.type === "budget" ? String(value) : cap(String(value));
  const thinkingTitle = current.thinking.type === "budget" ? "Reasoning budget" : "Thinking level";

  const row = (active: boolean): React.CSSProperties => ({
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12,
    width: "100%", padding: "7px 10px", borderRadius: 8, border: "none", textAlign: "left",
    background: active ? "rgba(255,255,255,0.08)" : "transparent", color: "inherit",
    cursor: disabled ? "default" : "pointer", fontSize: 13,
  });
  const heading: React.CSSProperties = { padding: "6px 10px 2px", fontSize: 11, opacity: 0.55, letterSpacing: 0.3 };

  return (
    <div ref={boxRef} style={{ position: "relative", flexShrink: 0 }}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        title="Model and thinking"
        style={{ background: "transparent", border: "none", cursor: "pointer", color: "#9CA3AF", fontSize: 13, padding: "4px 6px", whiteSpace: "nowrap" }}
      >
        <span style={{ color: "inherit" }}>{shortLabel}</span>{" "}
        <span style={{ opacity: 0.65 }}>{valueLabel}</span> <span style={{ opacity: 0.6 }}>⌄</span>
      </button>
      {open && (
        <div
          style={{
            position: "absolute", right: 0, bottom: "calc(100% + 10px)", width: 270, zIndex: 200,
            background: "var(--color-bg-alt)", border: "1px solid var(--color-border)", borderRadius: 12,
            boxShadow: "0 8px 30px rgba(0,0,0,0.35)", padding: 6, color: "var(--color-text, inherit)",
          }}
        >
          <div style={heading}>MODEL</div>
          {catalog.map((m) => (
            <button key={m.id} type="button" disabled={disabled} style={row(m.id === current.id)} onClick={() => pickModel(m.id)}>
              <span>{m.label}</span>
              {m.id === current.id && <span style={{ color: "var(--color-primary)" }}>✓</span>}
            </button>
          ))}
          <div style={{ height: 1, background: "var(--color-border)", margin: "6px 4px" }} />
          <div style={heading}>{thinkingTitle.toUpperCase()}</div>
          {current.thinking.allowed.map((v) => (
            <button key={String(v)} type="button" disabled={disabled} style={row(v === value)} onClick={() => { setValue(v); setStatus(""); }}>
              <span>{current.thinking.type === "budget" ? String(v) : cap(String(v))}</span>
              {v === value && <span style={{ color: "var(--color-primary)" }}>✓</span>}
            </button>
          ))}
          <div style={{ height: 1, background: "var(--color-border)", margin: "6px 4px" }} />
          <button type="button" disabled={disabled || saving || isDefault} style={{ ...row(false), opacity: isDefault ? 0.55 : 1 }} onClick={save}>
            <span>{isDefault ? "Saved as your default" : saving ? "Saving…" : "Save as my default"}</span>
          </button>
          {status && !isDefault && <div style={{ padding: "2px 10px 6px", fontSize: 12, opacity: 0.7 }}>{status}</div>}
        </div>
      )}
    </div>
  );
}
