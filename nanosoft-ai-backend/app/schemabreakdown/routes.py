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
import shutil
import tempfile
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.schemabreakdown.discovery import detect_file_type
from app.schemabreakdown.service import SchemaBreakdownService
from app.schemabreakdown import repository as repo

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

    try:
        source_type = detect_file_type(file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Save file
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    source_name = name or file.filename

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
            "source": repo.get_source(source["id"]),
            "discovery": discovered,
        }

    except Exception as exc:
        logger.error("[Routes] Upload failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


# =============================================================================
# CONNECT API
# =============================================================================

@router.post("/connect-api")
async def connect_api_source(
    user_id: int,
    name: str,
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    data_path: str | None = None,
):
    """
    Register a REST API as a new source and run discovery.
    """
    connection_config = {
        "url": url,
        "method": method,
        "headers": headers or {},
        "data_path": data_path,
    }
    if body:
        connection_config["body"] = body

    try:
        source = service.create_source(
            user_id=user_id,
            name=name,
            source_type="api",
            connection_config=connection_config,
        )

        discovered = await service.discover_source(source["id"])

        return {
            "source": repo.get_source(source["id"]),
            "discovery": discovered,
        }

    except Exception as exc:
        logger.error("[Routes] API connect failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


# =============================================================================
# LIST & GET SOURCES
# =============================================================================

@router.get("/sources")
def list_sources(user_id: int):
    """List all sources for a user."""
    return repo.get_sources_by_user(user_id)


@router.get("/sources/{source_id}")
def get_source(source_id: int):
    """Get a single source with its full details."""
    source = repo.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


# =============================================================================
# ANALYZE
# =============================================================================

@router.post("/{source_id}/analyze")
def analyze_source(source_id: int):
    """
    Run semantic analysis on a discovered source.

    The source must be in 'structure_confirmed' status.
    """
    try:
        result = service.analyze_source(source_id)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[Routes] Analyze failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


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
        return {
            "source": repo.get_source(source_id),
            "metadata_counts": counts,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[Routes] Confirm failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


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
        raise HTTPException(status_code=500, detail=str(exc))


# =============================================================================
# DELETE
# =============================================================================

@router.delete("/{source_id}")
def delete_source(source_id: int):
    """Delete a source and all related data."""
    source = repo.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    repo.delete_source(source_id)
    return {"deleted": True, "source_id": source_id}
