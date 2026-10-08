"""
REST API routes for the Schema Breakdown system.

Endpoints:
  POST   /upload         — Upload Excel/CSV file
  POST   /connect-api    — Configure a REST API source
  GET    /sources        — List sources for a user
  GET    /sources/{id}   — Get a single source
  POST   /{id}/analyze   — Run semantic analysis
  POST   /{id}/confirm   — Confirm and persist metadata
  POST   /{id}/ingest    — Bulk ingest data records
  DELETE /{id}           — Delete a source
"""
from __future__ import annotations

import logging
import os
import uuid
import zipfile
from typing import Any

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.schemabreakdown.discovery import detect_file_type
from app.schemabreakdown.schemas.source import ConnectAPIRequest
from app.schemabreakdown.service import SchemaBreakdownService
from app.schemabreakdown import repository as repo
from app.schemabreakdown.security import sanitize_source

logger = logging.getLogger("schemabreakdown.routes")

router = APIRouter()
service = SchemaBreakdownService()

# Directory for uploaded files
UPLOAD_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "..",
    "uploads",
    "schemabreakdown",
)
os.makedirs(UPLOAD_DIR, exist_ok=True)
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED_WORKBOOK_BYTES = 150 * 1024 * 1024
MAX_WORKBOOK_MEMBERS = 10_000


# =============================================================================
# UPLOAD (Excel / CSV)
# =============================================================================

@router.post("/upload")
async def upload_source(
    file: UploadFile = File(...),
    user_id: int = Form(...),
    name: str = Form(None),
):
    """
    Upload an Excel or CSV file as a new source.

    Steps:
      1. Save the file to disk.
      2. Detect file type (csv/excel).
      3. Create source row.
      4. Run discovery.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    original_name = file.filename.replace("\\", "/").rsplit("/", 1)[-1]
    if not original_name or original_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename")

    try:
        source_type = detect_file_type(original_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Never use a client-supplied filename as a filesystem path.
    extension = os.path.splitext(original_name)[1].lower()
    file_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}{extension}")
    uploaded_bytes = 0
    try:
        with open(file_path, "xb") as f:
            while chunk := await file.read(1024 * 1024):
                uploaded_bytes += len(chunk)
                if uploaded_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Upload exceeds the 25 MB limit")
                f.write(chunk)

        if source_type == "excel":
            if not zipfile.is_zipfile(file_path):
                raise HTTPException(status_code=400, detail="Invalid Excel workbook")
            with zipfile.ZipFile(file_path) as workbook_zip:
                members = workbook_zip.infolist()
                uncompressed_size = sum(member.file_size for member in members)
                if len(members) > MAX_WORKBOOK_MEMBERS or uncompressed_size > MAX_UNCOMPRESSED_WORKBOOK_BYTES:
                    raise HTTPException(status_code=413, detail="Workbook expands beyond the allowed size")
    except Exception:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise

    source_name = name or original_name
    source = None

    try:
        # Create source
        source = service.create_source(
            user_id=user_id,
            name=source_name,
            source_type=source_type,
            connection_config={"path": file_path},
        )

        # Run discovery
        discovered = await service.discover_source(source["id"])

        return {
            "source": sanitize_source(repo.get_source(source["id"])),
            "discovery": discovered,
        }

    except Exception as exc:
        if source is not None:
            try:
                repo.delete_source(source["id"])
            except Exception:
                logger.exception("[Routes] Failed to remove source after upload discovery failure")
        if os.path.exists(file_path):
            os.remove(file_path)
        logger.error("[Routes] Upload failed: %s", exc, exc_info=True)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Failed to process uploaded file") from exc


# =============================================================================
# CONNECT API
# =============================================================================

@router.post("/connect-api")
async def connect_api_source(payload: ConnectAPIRequest):
    """
    Register a REST API as a new source and run discovery.
    Accepts JSON body: user_id, name, url, method, headers, body, data_path.
    """
    connection_config = {
        "url": payload.url,
        "method": payload.method,
        "headers": payload.headers or {},
        "data_path": payload.data_path,
    }
    if payload.body:
        connection_config["body"] = payload.body

    source = None
    try:
        source = service.create_source(
            user_id=payload.user_id,
            name=payload.name,
            source_type="api",
            connection_config=connection_config,
        )

        discovered = await service.discover_source(source["id"])

        return {
            "source": sanitize_source(repo.get_source(source["id"])),
            "discovery": discovered,
        }

    except httpx.HTTPStatusError as exc:
        # A failed discovery must not leave an unusable source in the user's
        # list. Preserve upstream client errors (especially 401/403) so the UI
        # can distinguish credential/permission problems from backend faults.
        if source is not None:
            try:
                repo.delete_source(source["id"])
            except Exception:
                logger.exception("[Routes] Failed to remove source after API discovery failure")

        upstream_status = exc.response.status_code
        status_code = upstream_status if 400 <= upstream_status < 500 else 502
        detail = f"Upstream API returned HTTP {upstream_status}"
        try:
            error_body = exc.response.json()
            status = error_body.get("Output", {}).get("status", {})
            message = status.get("message")
            if message:
                detail = f"{detail}: {message}"
        except (ValueError, AttributeError):
            pass
        logger.warning("[Routes] API discovery rejected by upstream: %s", detail)
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except Exception as exc:
        if source is not None:
            try:
                repo.delete_source(source["id"])
            except Exception:
                logger.exception("[Routes] Failed to remove source after API discovery error")
        # Request exceptions can include the configured URL, including query
        # credentials, so log only the exception class here.
        logger.error("[Routes] API connect failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="API source discovery failed") from exc


# =============================================================================
# LIST & GET SOURCES
# =============================================================================

@router.get("/sources")
def list_sources(user_id: int | None = None):
    """List all sources with aggregated module and record counts (optional user_id filter)."""
    return [sanitize_source(source) for source in repo.get_sources_summary_by_user(user_id)]


@router.get("/sources/{source_id}")
def get_source(source_id: int):
    """Get a single source with its full metadata and relationship details."""
    detailed = repo.get_source_detailed(source_id)
    if detailed is not None:
        return sanitize_source(detailed)
    source = repo.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return sanitize_source(source)


# =============================================================================
# ANALYZE
# =============================================================================

@router.post("/{source_id}/analyze")
def analyze_source(
    source_id: int,
    payload: dict[str, Any] | None = None,
):
    """
    Run semantic analysis on a discovered source.

    The source must be in 'structure_confirmed' status.
    Accepts optional discovery_overrides to apply human corrections from
    Human Confirmation 1 before AI semantic analysis runs.
    """
    try:
        discovery_overrides = payload.get("discovery_overrides") if payload else None
        result = service.analyze_source(source_id, discovery_overrides=discovery_overrides)
        if result.get("source"):
            result["source"] = sanitize_source(result["source"])
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[Routes] Analyze failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Schema analysis failed") from exc


# =============================================================================
# CONFIRM & PERSIST
# =============================================================================

@router.post("/{source_id}/confirm")
def confirm_source(
    source_id: int,
    overrides: dict[str, Any] | None = None,
):
    """
    Confirm semantic analysis and persist all metadata tables.

    Optionally pass overrides to correct the AI's analysis before persisting.
    """
    try:
        counts = service.confirm_and_persist(source_id, overrides)
        detailed = repo.get_source_detailed(source_id)
        return {
            "source": sanitize_source(detailed or repo.get_source(source_id)),
            "metadata_counts": counts,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[Routes] Confirm failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Could not confirm source metadata") from exc


# =============================================================================
# UPDATE METADATA ANYTIME
# =============================================================================

@router.post("/{source_id}/update-metadata")
def update_metadata(
    source_id: int,
    payload: dict[str, Any],
):
    """
    Update metadata (modules, fields, enums, mandatory, relationships) at any time.
    Reconciles with existing tables and fields without wiping out data records.
    """
    try:
        counts = service.confirm_and_persist(source_id, user_overrides=payload)
        detailed = repo.get_source_detailed(source_id)
        return {
            "source": sanitize_source(detailed or repo.get_source(source_id)),
            "metadata_counts": counts,
            "success": True,
        }
    except Exception as exc:
        logger.error("[Routes] Update metadata failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Could not update source metadata") from exc


# =============================================================================
# DYNAMIC TABLE INSERTION
# =============================================================================

@router.post("/{source_id}/add-table")
def add_table(
    source_id: int,
    payload: dict[str, Any],
):
    """
    Add a new table/module to an existing source.
    Accepts:
      - name: str (table name)
      - description: str (optional)
      - fields: list of field definitions
      - relationships: list of relationships involving this new table (optional)
      - records: list of row dicts to ingest into data_records (optional)
    """
    try:
        table_name = payload.get("name") or payload.get("module_name")
        if not table_name:
            raise HTTPException(status_code=400, detail="Table name is required")

        description = payload.get("description", f"Table: {table_name}")
        fields = payload.get("fields", [])
        relationships = payload.get("relationships", [])
        records = payload.get("records", [])

        result = repo.add_table_to_source(
            source_id=source_id,
            module_name=table_name,
            description=description,
            fields=fields,
            relationships=relationships,
            records=records,
        )
        detailed = repo.get_source_detailed(source_id)
        return {
            "result": result,
            "source": sanitize_source(detailed or repo.get_source(source_id)),
            "success": True,
        }
    except Exception as exc:
        logger.error("[Routes] Add table failed: %s", exc, exc_info=True)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=500, detail="Could not add table") from exc


# =============================================================================
# INGEST DATA RECORDS
# =============================================================================

@router.post("/{source_id}/ingest")
def ingest_data(source_id: int):
    """
    Bulk ingest all source records into data_records table.

    Each actual source record is one data_records row.
    Source must be in 'semantic_confirmed' status.
    """
    try:
        result = service.ingest_data_records(source_id)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[Routes] Ingest failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Data ingestion failed") from exc


# =============================================================================
# DELETE
# =============================================================================

@router.delete("/{source_id}")
def delete_source(source_id: int):
    """Delete a source and all related data."""
    source = repo.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    file_path = (source.get("connection_config") or {}).get("path")
    repo.delete_source(source_id)
    if file_path:
        upload_root = os.path.realpath(UPLOAD_DIR)
        resolved_path = os.path.realpath(file_path)
        if os.path.commonpath((upload_root, resolved_path)) == upload_root:
            try:
                os.remove(resolved_path)
            except FileNotFoundError:
                pass
    return {"deleted": True, "source_id": source_id}
