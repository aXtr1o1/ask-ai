import csv
import io
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from .relation_Db_fetch import detect_candidate_relationships, fetch_existing_db_modules
from .schema_inference import infer_schema_from_records, to_title_case

logger = logging.getLogger("csv_source")
csv_source_router = APIRouter(prefix="/csv", tags=["SchemaBreakdown : csv"])

# Enforce a 25MB ceiling to prevent memory exhaustion (DOS guard)
MAX_CSV_FILE_SIZE_BYTES = 25 * 1024 * 1024
SNIFFER_SAMPLE_BYTES = 4096


def _sniff_delimiter(sample_text: str) -> str:
    """Detects delimiter from a bounded sample, defaulting to standard comma."""
    try:
        dialect = csv.Sniffer().sniff(sample_text)
        return dialect.delimiter
    except csv.Error:
        return ","


def _sanitize_filename(raw_name: Optional[str]) -> str:
    """Sanitizes filename and strips path traversal characters."""
    if not raw_name:
        return "data.csv"
    clean = Path(raw_name).name.strip()
    return clean or "data.csv"


@csv_source_router.post("/upload")
async def upload_csv_file(
    file: UploadFile = File(...),
    client_name: Optional[str] = None,
    user_id: Optional[int] = None,
):
    """
    Ingests and parses a CSV file into normalized records and ModuleMeta.
    Reuses common schema inference, enum extraction, DB module fetching,
    and candidate relationship discovery.
    """
    safe_filename = _sanitize_filename(file.filename)
    if not safe_filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type for '{safe_filename}'. Only .csv files are supported.",
        )

    # Read file content with bounded size check
    if file.size is not None and file.size > MAX_CSV_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of 25MB ({file.size} bytes).",
        )
    contents = await file.read(MAX_CSV_FILE_SIZE_BYTES + 1)
    if len(contents) > MAX_CSV_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of 25MB ({len(contents)} bytes).",
        )

    if not contents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty.",
        )

    # Decode using utf-8-sig to automatically strip Excel BOM
    try:
        decoded_text = contents.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        logger.error("❌ UTF-8 decode error in CSV '%s': %s", safe_filename, e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File must be valid UTF-8. Decoding failed at byte offset {e.start}.",
        )

    # Detect delimiter safely using bounded sample
    sample = decoded_text[:SNIFFER_SAMPLE_BYTES]
    delimiter = _sniff_delimiter(sample)

    # Parse rows using standard library csv.DictReader
    stream = io.StringIO(decoded_text)
    try:
        reader = csv.DictReader(stream, delimiter=delimiter)
        records: List[Dict[str, Any]] = []
        for row in reader:
            # Clean empty keys and strip column names
            clean_row = {
                (k.strip() if k else f"col_{idx}"): (v.strip() if isinstance(v, str) else v)
                for idx, (k, v) in enumerate(row.items())
                if k is not None
            }
            if any(clean_row.values()):
                records.append(clean_row)
    except csv.Error as e:
        logger.error("❌ CSV parse error in '%s': %s", safe_filename, e)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"CSV format error: {str(e)}",
        )

    if not records:
        return {
            "ok": False,
            "message": f"CSV file '{safe_filename}' contains headers but 0 data rows.",
            "records": [],
            "recordCount": 0,
        }

    # Derive entity/module name from sanitized filename
    base_stem = Path(safe_filename).stem
    module_name = to_title_case(base_stem) or "CSV Source"

    # Reuse common schema inference
    discovered_module = infer_schema_from_records(
        records=records,
        source_ref=safe_filename,
        module_name=module_name,
    )

    # Reuse common DB modules fetch and candidate relationship detection
    target_client = client_name if isinstance(client_name, str) else None
    target_user_id = user_id if isinstance(user_id, int) else None
    db_modules = fetch_existing_db_modules(client_name=target_client, user_id=target_user_id)
    candidate_relationships = detect_candidate_relationships(
        discovered_module, db_modules, client_name=target_client
    )

    logger.info(
        "✅ CSV parsed successfully: '%s' -> %d records, %d fields, %d candidate relationships",
        safe_filename,
        len(records),
        len(discovered_module.get("fields", [])),
        len(candidate_relationships),
    )

    return {
        "ok": True,
        "message": f"Successfully parsed {len(records)} records from {safe_filename}.",
        "recordCount": len(records),
        "records": records,
        "module": discovered_module,
        "candidateRelationships": candidate_relationships,
        "dbModules": db_modules,
    }
