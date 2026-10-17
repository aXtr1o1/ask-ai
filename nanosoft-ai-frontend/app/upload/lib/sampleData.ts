import type { ModuleMeta } from "./types";
import { buildModule } from "./parser";

// Deterministic pseudo-random so the demo looks the same on every load.
function rng(seed: number) {
  let s = seed;
  return () => {
    s = (s * 1664525 + 1013904223) % 4294967296;
    return s / 4294967296;
  };
}

const pick = <T,>(r: () => number, arr: T[]): T => arr[Math.floor(r() * arr.length)];

function isoDate(daysAgo: number): string {
  const d = new Date(Date.UTC(2026, 9, 16));
  d.setUTCDate(d.getUTCDate() - daysAgo);
  return d.toISOString().slice(0, 10);
}

/** Facility-management sample used for the REST API mock and the seeded demo source. */
export function buildSampleModules(): ModuleMeta[] {
  const r = rng(42);

  const contracts = Array.from({ length: 24 }, (_, i) => ({
    ContractIDPK: i + 1,
    ContractCode: `CNT-${String(1000 + i)}`,
    ContractName: pick(r, ["Riyadh Tower Maintenance", "Dubai Mall FM", "Airport Terminal Services", "Hospital Annex HVAC", "Campus Operations"]) + ` ${i + 1}`,
    ContractDate: isoDate(Math.floor(r() * 700)),
    ContractStatus: pick(r, ["Active", "Active", "Expired", "On Hold"]),
    ContractValue: Math.round(50000 + r() * 950000),
  }));

  const assets = Array.from({ length: 60 }, (_, i) => ({
    AssetIDPK: i + 1,
    AssetCode: `AST-${String(5000 + i)}`,
    AssetName: pick(r, ["Chiller", "AHU", "Fire Pump", "Elevator", "Generator", "Water Heater"]) + ` ${i + 1}`,
    AssetStatus: pick(r, ["Working", "Working", "Under Maintenance", "Decommissioned"]),
    AssetCategory: pick(r, ["HVAC", "Electrical", "Plumbing", "Fire Safety", "Lifts"]),
    ContractCode: contracts[Math.floor(r() * contracts.length)].ContractCode,
    PurchaseCost: Math.round(2000 + r() * 90000),
    InstalledOn: isoDate(Math.floor(r() * 1800)),
  }));

  const complaints = Array.from({ length: 90 }, (_, i) => ({
    ComplaintNo: `BDM-${String(20000 + i)}`,
    WoTypeName: pick(r, ["Asset", "General", "BMS", "FA", "PM (Preventive Maintenance)"]),
    WoStatus: pick(r, ["Open", "In Progress", "Closed", "Closed"]),
    PriorityName: pick(r, ["P1 Critical", "P2 High", "P3 Medium", "P4 Low"]),
    ComplaintModeName: pick(r, ["By Call", "By Web Portal", "By Mobile Portal", "By Mail"]),
    AssetCode: assets[Math.floor(r() * assets.length)].AssetCode,
    ComplaintDate: isoDate(Math.floor(r() * 120)),
    Remarks: r() > 0.3 ? pick(r, ["Noise from unit", "Not cooling", "Leak detected", "Power trip", "Inspection requested"]) : "",
  }));

  return [
    buildModule("Contracts", "GET /api/contracts", contracts),
    buildModule("Assets", "GET /api/assets", assets),
    buildModule("BDM Complaints", "GET /api/bdm-complaints", complaints),
  ];
}
