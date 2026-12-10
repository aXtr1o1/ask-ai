import io
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from starlette.datastructures import UploadFile as StarletteUploadFile

from .relation_Db_fetch import detect_candidate_relationships, fetch_existing_db_modules
from .schema_inference import infer_schema_from_records, to_title_case

logger = logging.getLogger("excel_source")
excel_source_router = APIRouter(prefix="/excel", tags=["SchemaBreakdown : excel"])

# Dynamically set size as 10MB only
DEFAULT_MAX_EXCEL_SIZE_MB = 10


def get_max_excel_size_bytes() -> int:
    """Dynamically resolves file size ceiling: env var > 10MB default."""
    env_val = os.getenv("MAX_EXCEL_FILE_SIZE_MB")
    if env_val and env_val.isdigit():
        return int(env_val) * 1024 * 1024
    return DEFAULT_MAX_EXCEL_SIZE_MB * 1024 * 1024


def _sanitize_filename(raw_name: Optional[str]) -> str:
    """Sanitizes filename and strips directory traversal paths."""
    if not raw_name:
        return "workbook.xlsx"
    clean = Path(raw_name).name.strip()
    return clean or "workbook.xlsx"


def _normalize_cell_value(val: Any) -> Any:
    """Ensures cell values are strictly JSON compliant (no NaN/Inf, ISO datetimes)."""
    if val is None:
        return ""
    if hasattr(val, "isoformat"):
        return val.isoformat()
    if isinstance(val, float):
        if val != val or val == float("inf") or val == float("-inf"):
            return None
        return val
    if isinstance(val, (int, bool)):
        return val
    return str(val).strip()


@excel_source_router.post("/upload")
async def upload_excel_file(
    file: Optional[UploadFile] = File(None),
    files: Optional[List[UploadFile]] = File(None),
    client_name: Optional[str] = None,
    user_id: Optional[int] = None,
):
    """
    Ingests and parses one or more Excel workbooks (.xlsx) into ModuleMeta per sheet.
    Reuses common schema inference, enum extraction, DB module fetching,
    and candidate relationship discovery. Dynamically set size as 10MB only.
    """
    incoming: List[UploadFile] = []
    if files and isinstance(files, list):
        incoming.extend([f for f in files if isinstance(f, StarletteUploadFile)])
    if isinstance(file, StarletteUploadFile):
        incoming.append(file)

    if not incoming:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No Excel file uploaded. Please provide at least one .xlsx file.",
        )

    max_bytes = get_max_excel_size_bytes()
    effective_mb = max_bytes // (1024 * 1024)

    modules: List[Dict[str, Any]] = []
    total_records = 0
    records_by_sheet: Dict[str, List[Dict[str, Any]]] = {}
    used_module_names = set()

    for item in incoming:
        safe_filename = _sanitize_filename(item.filename)
        lower_name = safe_filename.lower()

        if not lower_name.endswith(".xlsx"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file type for '{safe_filename}'. Only .xlsx files are supported.",
            )

        if item.size is not None and item.size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File '{safe_filename}' exceeds maximum allowed size of {effective_mb}MB ({item.size} bytes).",
            )
        contents = await item.read(max_bytes + 1)
        if len(contents) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File '{safe_filename}' exceeds maximum allowed size of {effective_mb}MB ({len(contents)} bytes).",
            )

        if not contents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded Excel file '{safe_filename}' is empty.",
            )

        stream = io.BytesIO(contents)
        try:
            wb = openpyxl.load_workbook(stream, read_only=True, data_only=True)
        except Exception as e:
            logger.error("❌ Failed to load Excel workbook '%s': %s", safe_filename, e)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Could not parse Excel workbook '{safe_filename}': {str(e)}",
            )

        try:
            for s_name in wb.sheetnames:
                sheet = wb[s_name]
                row_iter = sheet.iter_rows(values_only=True)
                try:
                    raw_headers = next(row_iter, None)
                except StopIteration:
                    continue

                if not raw_headers:
                    continue

                headers = [
                    (str(h).strip() if h is not None and str(h).strip() else f"col_{idx + 1}")
                    for idx, h in enumerate(raw_headers)
                ]

                sheet_records: List[Dict[str, Any]] = []
                for row in row_iter:
                    if not row or not any(c is not None for c in row):
                        continue
                    clean_row = {
                        headers[idx]: _normalize_cell_value(val)
                        for idx, val in enumerate(row)
                        if idx < len(headers)
                    }
                    if any(v is not None and v != "" for v in clean_row.values()):
                        sheet_records.append(clean_row)

                if not sheet_records:
                    continue

                total_records += len(sheet_records)
                base_name = to_title_case(s_name) or s_name
                unique_name = base_name
                counter = 1
                while unique_name.lower() in used_module_names:
                    counter += 1
                    unique_name = f"{base_name} ({counter})"
                used_module_names.add(unique_name.lower())

                source_ref = f"{safe_filename} › {s_name}"

                mod = infer_schema_from_records(
                    records=sheet_records,
                    source_ref=source_ref,
                    module_name=unique_name,
                )

                modules.append(mod)
                records_by_sheet[unique_name] = sheet_records

        finally:
            wb.close()

    if not modules:
        return {
            "ok": False,
            "message": "Uploaded Excel workbook(s) contain no sheets with data rows.",
            "recordCount": 0,
            "modules": [],
            "candidateRelationships": [],
            "dbModules": [],
        }

    target_client = client_name if isinstance(client_name, str) else None
    target_user_id = user_id if isinstance(user_id, int) else None
    db_modules = fetch_existing_db_modules(client_name=target_client, user_id=target_user_id)

    all_candidate_relationships = []
    for mod in modules:
        other_mods = [m for m in modules if m.get("name") != mod.get("name")] + db_modules
        candidate_rels = detect_candidate_relationships(mod, other_mods, client_name=target_client)
        all_candidate_relationships.extend(candidate_rels)

    seen_rel_keys = set()
    unique_relationships = []
    for r in all_candidate_relationships:
        key = (
            r.get("from_module") or r.get("sourceModule"),
            r.get("from_field") or r.get("sourceField"),
            r.get("to_module") or r.get("targetModule"),
            r.get("to_field") or r.get("targetField"),
        )
        if key not in seen_rel_keys:
            seen_rel_keys.add(key)
            unique_relationships.append(r)

    logger.info(
        "✅ Excel parsed successfully: '%s' -> %d records across %d sheets, %d relationships (dynamic %d MB limit)",
        safe_filename,
        total_records,
        len(modules),
        len(unique_relationships),
        effective_mb,
    )

    return {
        "ok": True,
        "message": f"Successfully parsed {total_records} records across {len(modules)} sheet(s) from {safe_filename}.",
        "recordCount": total_records,
        "modules": modules,
        "module": modules[0] if len(modules) == 1 else None,
        "recordsBySheet": records_by_sheet,
        "candidateRelationships": unique_relationships,
        "dbModules": db_modules,
    }
