import base64
import json
import logging
import time
from typing import Any, Dict, List, Optional
import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field

from .schema_inference import infer_schema_from_records, extract_entity_name_from_url
from .Analyze_ai import GenerateDescriptionsRequest, run_description_agent

logger = logging.getLogger("api_source")
api_source_router = APIRouter(prefix="/source", tags=["upload_source"])


class HeaderItem(BaseModel):
    key: str = ""
    value: str = ""


class ApiConfigSchema(BaseModel):
    url: str
    method: str = "POST"
    authType: str = "none"  # "none" | "bearer" | "api_key" | "basic"
    authValue: Optional[str] = ""
    headers: List[HeaderItem] = Field(default_factory=list)
    recordsPath: Optional[str] = ""
    body: Optional[Any] = None


class TestConnectionRequest(BaseModel):
    config: ApiConfigSchema


def _normalize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        return f"https://{url}"
    return url


def _build_headers(cfg: ApiConfigSchema) -> Dict[str, str]:
    headers: Dict[str, str] = {
        "accept": "*/*",
        "Content-Type": "application/json",
        "User-Agent": "Nanosoft-Data-Ingestion/2.0",
    }
    for h in cfg.headers:
        k = h.key.strip()
        if k:
            headers[k] = h.value

    # Auto-normalize Bearer prefix if user enters raw JWT token in header
    for auth_k in list(headers.keys()):
        if auth_k.lower() in ("x-auth", "authorization"):
            token_val = headers[auth_k].strip()
            if token_val.startswith("eyJ") and not token_val.lower().startswith("bearer "):
                headers[auth_k] = f"Bearer {token_val}"

    # Sync Authorization and x-auth for full endpoint compatibility
    if "x-auth" in headers and "Authorization" not in headers:
        headers["Authorization"] = headers["x-auth"]
    elif "Authorization" in headers and "x-auth" not in headers:
        headers["x-auth"] = headers["Authorization"]

    # For SmartFM endpoints, default userid to 1 if not explicitly provided
    if "smartfm.cloud" in cfg.url.lower() and "userid" not in headers:
        headers["userid"] = "1"

    val = (cfg.authValue or "").strip()
    if val:
        bearer_val = val if val.startswith("Bearer ") else f"Bearer {val}"
        headers["x-auth"] = bearer_val
        headers["Authorization"] = bearer_val
    elif cfg.authType == "bearer" and val:
        bearer_val = val if val.startswith("Bearer ") else f"Bearer {val}"
        headers["x-auth"] = bearer_val
        headers["Authorization"] = bearer_val
    elif cfg.authType == "basic" and val:
        encoded = base64.b64encode(val.encode("utf-8")).decode("utf-8")
        headers["Authorization"] = f"Basic {encoded}"
    elif cfg.authType == "api_key" and val:
        if "X-API-Key" not in headers and "x-api-key" not in headers:
            headers["X-API-Key"] = val

    return headers


def _resolve_nested_path(data: Any, path: Optional[str]) -> Any:
    # If path specified by user (e.g. "Output.data" or "data")
    if path and path.strip():
        parts = [p for p in path.strip().replace("[", ".").replace("]", "").split(".") if p]
        current = data
        for p in parts:
            if isinstance(current, dict):
                current = current.get(p)
            elif isinstance(current, list) and p.isdigit():
                idx = int(p)
                current = current[idx] if idx < len(current) else None
            else:
                return None
        return current

    # Auto-detection for SmartFM and standard envelopes
    if isinstance(data, dict):
        if "Output" in data and isinstance(data["Output"], dict):
            output = data["Output"]
            if "data" in output and isinstance(output["data"], (list, dict)):
                return output["data"]
            return output

        for candidate in ["data", "result", "items", "records"]:
            if candidate in data and isinstance(data[candidate], (list, dict)):
                return data[candidate]

    return data


@api_source_router.post("/test-connection")
async def test_rest_api_connection(req: TestConnectionRequest):
    cfg = req.config
    if not cfg.url or not cfg.url.strip():
        return {"ok": False, "message": "URL is required.", "latencyMs": 0}

    target_url = _normalize_url(cfg.url)
    req_headers = _build_headers(cfg)
    method = cfg.method.upper() if cfg.method else "POST"

    # Prepare JSON request body directly from user input
    json_body = None
    if method == "POST":
        if cfg.body is not None and str(cfg.body).strip():
            if isinstance(cfg.body, str):
                try:
                    json_body = json.loads(cfg.body)
                except Exception as e:
                    logger.warning("User body is not valid JSON string: %s", e)
                    json_body = cfg.body
            else:
                json_body = cfg.body

    logger.info("📡 Outgoing API Request: %s %s", method, target_url)
    logger.info("🔑 Headers: %s", {k: v if k not in ["x-auth", "Authorization"] else (v[:18] + "...") for k, v in req_headers.items()})
    logger.info("📦 Body: %s", json.dumps(json_body, default=str))

    start_time = time.time()
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, verify=False) as client:
            res = await client.request(method, target_url, headers=req_headers, json=json_body)
            latency_ms = int((time.time() - start_time) * 1000)

            host = httpx.URL(target_url).host
            logger.info("📥 Response Status: %s %s (in %sms)", res.status_code, res.reason_phrase, latency_ms)

            if res.status_code >= 400:
                hint = ""
                if res.status_code == 403:
                    hint = " (403 Forbidden: Request unauthorized or insufficient privileges)"
                logger.warning("❌ Failed response: %s", res.text[:200])
                return {
                    "ok": False,
                    "message": f"HTTP {res.status_code} ({res.reason_phrase}){hint}",
                    "latencyMs": latency_ms,
                }

            try:
                payload = res.json()
            except Exception:
                logger.error("❌ Non-JSON payload: %s", res.text[:200])
                return {
                    "ok": False,
                    "message": f"Endpoint returned non-JSON format ({res.headers.get('content-type', 'unknown')}).",
                    "latencyMs": latency_ms,
                }

            resolved = _resolve_nested_path(payload, cfg.recordsPath)

            # Extract top 5 records for logging and return
            top_5_data: List[Any] = []
            count = 0
            if isinstance(resolved, list):
                count = len(resolved)
                top_5_data = resolved[:5]
            elif isinstance(resolved, dict):
                count = len(resolved.keys())
                top_5_data = [resolved]
            else:
                count = 1
                top_5_data = [resolved]

            # Check if SmartFM returned an internal message
            msg_note = ""
            if isinstance(payload, dict) and "Output" in payload:
                st = payload["Output"].get("status", {})
                if isinstance(st, dict) and st.get("message"):
                    msg_note = f" — {st['message']}"

            # ── PRINT TOP 5 RECORDS IN BACKEND LOGS ──
            logger.info("=================================================================")
            logger.info("📋 TOP 5 DATA RECORDS FROM %s:", target_url)
            logger.info(json.dumps(top_5_data, indent=2, default=str))
            logger.info("=================================================================")
            print("\n=================================================================")
            print(f"📋 TOP 5 DATA RECORDS FROM {target_url}:")
            print(json.dumps(top_5_data, indent=2, default=str))
            print("=================================================================\n", flush=True)

            return {
                "ok": True,
                "message": f"Connected to {host} (HTTP {res.status_code}){msg_note} — {count} records found.",
                "latencyMs": latency_ms,
                "top5": top_5_data,
            }

    except httpx.TimeoutException:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Connection timed out to %s", target_url)
        return {"ok": False, "message": "Connection timed out after 15 seconds.", "latencyMs": latency_ms}
    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Network error: %s", str(e))
        return {"ok": False, "message": f"Network error: {str(e)}", "latencyMs": latency_ms}

@api_source_router.post("/fetch-data")
async def fetch_rest_api_data(req: TestConnectionRequest):
    cfg = req.config
    if not cfg.url or not cfg.url.strip():
        return {"ok": False, "message": "URL is required.", "records": []}

    target_url = _normalize_url(cfg.url)
    req_headers = _build_headers(cfg)
    method = cfg.method.upper() if cfg.method else "POST"

    # Prepare JSON request body directly from user input
    json_body = None
    if method == "POST":
        if cfg.body is not None and str(cfg.body).strip():
            if isinstance(cfg.body, str):
                try:
                    json_body = json.loads(cfg.body)
                except Exception as e:
                    logger.warning("User body is not valid JSON string: %s", e)
                    json_body = cfg.body
            else:
                json_body = cfg.body

    start_time = time.time()
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True, verify=False) as client:
            res = await client.request(method, target_url, headers=req_headers, json=json_body)
            latency_ms = int((time.time() - start_time) * 1000)

            if res.status_code >= 400:
                hint = ""
                if res.status_code == 403:
                    hint = " (403 Forbidden: Request unauthorized or expired x-auth token)"
                logger.warning("❌ Failed fetch response: %s", res.text[:200])
                return {
                    "ok": False,
                    "message": f"HTTP {res.status_code} ({res.reason_phrase}){hint}",
                    "records": [],
                    "latencyMs": latency_ms,
                }

            try:
                payload = res.json()
            except Exception:
                logger.error("❌ Non-JSON payload: %s", res.text[:200])
                return {
                    "ok": False,
                    "message": f"Endpoint returned non-JSON format ({res.headers.get('content-type', 'unknown')}).",
                    "records": [],
                    "latencyMs": latency_ms,
                }

            resolved = _resolve_nested_path(payload, cfg.recordsPath)

            records: List[Dict[str, Any]] = []
            if isinstance(resolved, list):
                for item in resolved:
                    if isinstance(item, dict):
                        records.append(item)
                    else:
                        records.append({"value": item})
            elif isinstance(resolved, dict):
                records = [resolved]
            else:
                records = [{"value": resolved}]

            # Dynamically infer schema (fields, data types, nullability, samples) in backend
            module_name = extract_entity_name_from_url(target_url)
            discovered_module = infer_schema_from_records(
                records=records,
                source_ref=target_url,
                module_name=module_name,
            )

            logger.info("✅ Realtime fetch success: %d records, %d fields discovered from %s", len(records), len(discovered_module.get("fields", [])), target_url)
            return {
                "ok": True,
                "message": f"Successfully retrieved {len(records)} records.",
                "recordCount": len(records),
                "records": records,
                "module": discovered_module,
                "latencyMs": latency_ms,
            }

    except httpx.TimeoutException:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Connection timed out to %s", target_url)
        return {"ok": False, "message": "Connection timed out after 30 seconds.", "records": [], "latencyMs": latency_ms}
    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Network error: %s", str(e))
        return {"ok": False, "message": f"Network error: {str(e)}", "records": [], "latencyMs": latency_ms}


@api_source_router.post("/discover")
async def discover_rest_api_schema(req: TestConnectionRequest):
    """Directly fetch records and dynamically discover schema in Python backend."""
    return await fetch_rest_api_data(req)

@api_source_router.post("/generate-descriptions")
async def generate_descriptions_endpoint(
    req: GenerateDescriptionsRequest,
    client_name: Optional[str] = None,
    user_id: Optional[int] = None,
):
    """Invokes the backend AI agent to generate module and field descriptions scoped to client and user."""
    target_client = req.client_name or client_name
    target_user_id = req.user_id or user_id
    return await run_description_agent(req.modules, client_name=target_client, user_id=target_user_id)


@api_source_router.get("/db-modules")
async def get_db_modules_endpoint(client_name: Optional[str] = None, user_id: Optional[int] = None):
    """Returns active database modules and their schemas for relationship mapping."""
    from .relation_Db_fetch import fetch_existing_db_modules
    return {"ok": True, "modules": fetch_existing_db_modules(client_name=client_name, user_id=user_id)}

