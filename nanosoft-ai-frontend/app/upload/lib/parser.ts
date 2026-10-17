import Papa from "papaparse";
import * as XLSX from "xlsx";
import type { DataType, FieldMeta, ModuleMeta } from "./types";
import { toSnake, toTitle, uid } from "./utils";

/**
 * REPLACEABLE: in the real flow the backend performs schema discovery.
 * Everything that turns a raw file into modules/fields lives in this file, so
 * swapping it for an API call only means re-implementing `discoverFromFile`.
 */

const MAX_RECORDS_PER_MODULE = 2000;

type Row = Record<string, unknown>;

function isEmpty(v: unknown): boolean {
  return v === null || v === undefined || String(v).trim() === "";
}

export function inferDataType(values: unknown[]): DataType {
  const filled = values.filter((v) => !isEmpty(v)).slice(0, 200);
  if (filled.length === 0) return "string";
  const strs = filled.map((v) => (v instanceof Date ? v.toISOString() : String(v).trim()));

  if (strs.every((s) => /^(true|false|yes|no)$/i.test(s))) return "boolean";
  if (strs.every((s) => /^-?\d+$/.test(s))) return "integer";
  if (strs.every((s) => /^-?\d+(\.\d+)?$/.test(s))) return "float";
  if (strs.every((s) => /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(s))) return "timestamp";
  if (strs.every((s) => /^(\d{4}-\d{2}-\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})$/.test(s))) return "date";
  return "string";
}

function stringify(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (v instanceof Date) return v.toISOString().slice(0, 10);
  return String(v);
}

export function buildModule(name: string, sourceRef: string, rows: Row[]): ModuleMeta {
  const columns = Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  const kept = rows.slice(0, MAX_RECORDS_PER_MODULE);

  const fields: FieldMeta[] = columns.map((col) => {
    const values = rows.map((r) => r[col]);
    const samples = Array.from(new Set(values.filter((v) => !isEmpty(v)).map(stringify))).slice(0, 4);
    return {
      id: uid("fld"),
      sourceName: col,
      sourcePath: null,
      canonicalName: toSnake(col) || "field",
      semanticName: toTitle(col),
      dataType: inferDataType(values),
      semanticType: null,
      description: "",
      isNullable: values.some(isEmpty),
      mandatory: false,
      mandatoryReason: "",
      enums: [],
      samples,
      included: true,
      aiSuggested: false,
    };
  });

  return {
    id: uid("mod"),
    name,
    description: "",
    sourceRef,
    included: true,
    fields,
    records: kept,
    recordCount: rows.length,
  };
}

function parseCsv(file: File): Promise<Row[]> {
  return new Promise((resolve, reject) => {
    Papa.parse<Row>(file, {
      header: true,
      skipEmptyLines: true,
      dynamicTyping: false,
      complete: (res) => resolve(res.data),
      error: (err: Error) => reject(err),
    });
  });
}

async function parseExcel(file: File): Promise<{ sheet: string; rows: Row[] }[]> {
  const buffer = await file.arrayBuffer();
  const wb = XLSX.read(buffer, { type: "array", cellDates: true });
  return wb.SheetNames.map((sheet) => ({
    sheet,
    rows: XLSX.utils.sheet_to_json<Row>(wb.Sheets[sheet], { defval: "", raw: true }),
  })).filter((s) => s.rows.length > 0);
}

export async function discoverFromFile(file: File, type: "csv" | "excel"): Promise<ModuleMeta[]> {
  const baseName = file.name.replace(/\.[^.]+$/, "");
  if (type === "csv") {
    const rows = await parseCsv(file);
    if (rows.length === 0) throw new Error("The CSV file has no data rows.");
    return [buildModule(toTitle(baseName), file.name, rows)];
  }
  const sheets = await parseExcel(file);
  if (sheets.length === 0) throw new Error("The workbook has no sheets with data.");
  return sheets.map((s) => buildModule(s.sheet, `${file.name} › ${s.sheet}`, s.rows));
}
