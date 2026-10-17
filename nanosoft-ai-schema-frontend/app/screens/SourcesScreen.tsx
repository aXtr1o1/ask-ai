"use client";

import { IconApi, IconDatabaseOff, IconFileSpreadsheet, IconFileTypeCsv, IconPlus, IconTrash } from "@tabler/icons-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { deleteSource, listSources } from "@/lib/api";
import { STATUS_LABEL, STATUS_TONE } from "@/lib/constants";
import type { Source, SourceType } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { Badge, Button, Card, EmptyState, PageHeader } from "../components/ui";

const TYPE_ICON: Record<SourceType, typeof IconApi> = { csv: IconFileTypeCsv, excel: IconFileSpreadsheet, api: IconApi };
const TYPE_LABEL: Record<SourceType, string> = { csv: "CSV", excel: "Excel", api: "REST API" };

export function SourcesScreen() {
  const [sources, setSources] = useState<Source[] | null>(null);

  useEffect(() => {
    listSources().then(setSources);
  }, []);

  const remove = async (id: string) => {
    if (!window.confirm("Delete this source and all its metadata and records?")) return;
    await deleteSource(id);
    setSources((prev) => prev?.filter((s) => s.id !== id) ?? null);
  };

  const totals = sources
    ? {
        sources: sources.length,
        modules: sources.reduce((n, s) => n + s.modules.length, 0),
        fields: sources.reduce((n, s) => n + s.modules.reduce((m, mod) => m + mod.fields.length, 0), 0),
        records: sources.reduce((n, s) => n + s.modules.reduce((m, mod) => m + mod.recordCount, 0), 0),
      }
    : null;

  return (
    <>
      <PageHeader
        title="Sources"
        subtitle="Data sources that Ask AI can understand. Each one is described by modules, fields, enums and relationships."
        actions={
          <Link href="/sources/new">
            <Button variant="primary">
              <IconPlus size={16} /> New source
            </Button>
          </Link>
        }
      />

      {/* Bento summary */}
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        {(["sources", "modules", "fields", "records"] as const).map((k) => (
          <Card key={k} className="p-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-muted">{k}</div>
            <div className="mt-1 text-2xl font-extrabold">{totals ? totals[k].toLocaleString() : "—"}</div>
          </Card>
        ))}
      </div>

      {sources === null && (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-40 animate-pulse rounded-xl bg-raised" />
          ))}
        </div>
      )}

      {sources?.length === 0 && (
        <EmptyState
          icon={<IconDatabaseOff size={22} />}
          title="No sources yet"
          body="Upload a CSV, an Excel workbook or connect a REST API to create your first source."
          action={
            <Link href="/sources/new">
              <Button variant="primary">
                <IconPlus size={16} /> New source
              </Button>
            </Link>
          }
        />
      )}

      {sources && sources.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {sources.map((s, i) => {
            const Icon = TYPE_ICON[s.type];
            const records = s.modules.reduce((n, m) => n + m.recordCount, 0);
            return (
              <motion.div key={s.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04, duration: 0.25 }}>
                <Card className="group relative flex h-full flex-col p-5 transition-colors hover:border-primary-border">
                  <div className="mb-4 flex items-start justify-between gap-2">
                    <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary-soft text-primary">
                      <Icon size={20} />
                    </div>
                    <Badge tone={STATUS_TONE[s.status]}>{STATUS_LABEL[s.status]}</Badge>
                  </div>
                  <Link href={`/sources/${s.id}`} className="after:absolute after:inset-0">
                    <h3 className="text-base font-bold leading-snug">{s.name}</h3>
                  </Link>
                  <p className="mt-0.5 text-xs text-muted">
                    {TYPE_LABEL[s.type]} · updated {formatDate(s.updatedAt)}
                  </p>
                  <div className="mt-4 grid grid-cols-3 gap-2 border-t pt-3 text-center">
                    <Stat label="Modules" value={s.modules.length} />
                    <Stat label="Fields" value={s.modules.reduce((n, m) => n + m.fields.length, 0)} />
                    <Stat label="Records" value={records} />
                  </div>
                  <button
                    onClick={() => remove(s.id)}
                    aria-label={`Delete ${s.name}`}
                    className="relative z-10 mt-3 flex items-center gap-1 self-end text-xs font-semibold text-muted opacity-0 transition-opacity hover:text-danger focus-visible:opacity-100 group-hover:opacity-100"
                  >
                    <IconTrash size={14} /> Delete
                  </button>
                </Card>
              </motion.div>
            );
          })}
        </div>
      )}
    </>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="text-lg font-extrabold">{value.toLocaleString()}</div>
      <div className="text-xs text-muted">{label}</div>
    </div>
  );
}
