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
from .csv import csv_source_router
from .Excel import excel_source_router
logger = logging.getLogger("api_source")
api_source_router = APIRouter(prefix="/source")
rest_api_router = APIRouter(tags=["SchemaBreakdown : rest_api"])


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
    config: Optional[ApiConfigSchema] = None
    configs: Optional[List[ApiConfigSchema]] = None


def _validate_url(raw_url: str) -> Optional[str]:
    """Validates the URL. Returns an error message if missing protocol, or None if valid."""
    url = (raw_url or "").strip()
    if not url:
        return "URL is required. Please provide a valid endpoint URL."
    if not url.startswith("http://") and not url.startswith("https://"):
        return f"Missing protocol for '{url}'. Please add 'https://' or 'http://' before the endpoint URL (e.g. 'https://{url}')."
    return None


def _build_headers(cfg: ApiConfigSchema) -> Dict[str, str]:
    headers: Dict[str, str] = {
        "accept": "*/*",
        "User-Agent": "Nanosoft-Data-Ingestion/2.0",
    }
    method = (cfg.method or "GET").upper()
    if method in ("POST", "PUT", "PATCH") and cfg.body is not None:
        headers["Content-Type"] = "application/json"

    # User-defined headers directly as entered (100% like Postman Headers tab)
    for h in cfg.headers:
        k = h.key.strip()
        if k:
            headers[k] = h.value

    # Authentication ( Authorization tab)
    val = (cfg.authValue or "").strip()
    auth_type = (cfg.authType or "none").lower()

    if auth_type == "bearer" and val:
        headers["Authorization"] = val if val.lower().startswith("bearer ") else f"Bearer {val}"
    elif auth_type == "basic" and val:
        encoded = base64.b64encode(val.encode("utf-8")).decode("utf-8")
        headers["Authorization"] = f"Basic {encoded}"
    elif auth_type == "api_key" and val:
        headers.setdefault("X-API-Key", val)

    return headers


def _resolve_nested_path(data: Any, path: Optional[str] = None) -> Any:
    """Dynamically resolves records array or object from any arbitrary API payload."""
    # If path specified by user (e.g. "Output" or "data.items")
    if path and path.strip():
        parts = [p for p in path.strip().replace("[", ".").replace("]", "").split(".") if p]
        current = data
        for p in parts:
            if isinstance(current, dict):
                matched = None
                p_lower = p.lower()
                for k, v in current.items():
                    if k.lower() == p_lower:
                        matched = v
                        break
                current = matched
            elif isinstance(current, list) and p.isdigit():
                idx = int(p)
                current = current[idx] if idx < len(current) else None
            else:
                return []
        return current if current is not None else []

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        # 1. Standard REST API envelope candidate keys (case-insensitive)
        candidates = [
            "output", "data", "result", "results", "response", "res", "items", "records", "rows",
            "content", "values", "value", "entities", "payload", "elements",
            "table", "tables", "list", "datalist", "dataset", "docs", "documents",
            "entries", "objects", "array", "body", "d"
        ]
        for cand in candidates:
            for k, v in data.items():
                if k.lower() == cand:
                    if isinstance(v, list):
                        return v
                    if isinstance(v, dict):
                        nested = _resolve_nested_path(v)
                        if isinstance(nested, list) and nested:
                            return nested

        # 2. Any key holding a list of records 
        list_candidates = []
        for k, v in data.items():
            if isinstance(v, list) and len(v) > 0 and any(isinstance(x, dict) for x in v):
                list_candidates.append((len(v), v))
        if list_candidates:
            list_candidates.sort(key=lambda x: x[0], reverse=True)
            return list_candidates[0][1]

        # 3. Check if any nested sub-dictionary contains a candidate list
        for k, v in data.items():
            if isinstance(v, dict):
                nested = _resolve_nested_path(v)
                if isinstance(nested, list) and nested and nested != [v]:
                    return nested

        # 4. Single record dictionary
        return [data]

    return []


@rest_api_router.post("/test-connection")
async def test_rest_api_connection(req: TestConnectionRequest):
    # If multiple endpoints provided, test each one by one using existing logic
    if req.configs and len(req.configs) > 1:
        results = []
        all_ok = True
        for c in req.configs:
            sub_res = await test_rest_api_connection(TestConnectionRequest(config=c))
            results.append({"url": c.url, **sub_res})
            if not sub_res.get("ok"):
                all_ok = False
        return {
            "ok": all_ok,
            "message": "All endpoints connected successfully." if all_ok else "One or more endpoints failed to connect.",
            "results": results,
        }

    cfg = req.config or (req.configs[0] if req.configs else None)
    if not cfg:
        return {"ok": False, "message": "Endpoint configuration is required.", "latencyMs": 0}

    err = _validate_url(cfg.url)
    if err:
        return {"ok": False, "message": err, "latencyMs": 0}

    target_url = cfg.url.strip()
    req_headers = _build_headers(cfg)
    method = cfg.method.upper() if cfg.method else "POST"

    # Prepare JSON request body directly from user input
    json_body = None
    if method in ("POST", "PUT", "PATCH"):
        if cfg.body is not None and str(cfg.body).strip():
            if isinstance(cfg.body, (dict, list)):
                json_body = cfg.body
            elif isinstance(cfg.body, str):
                try:
                    json_body = json.loads(cfg.body)
                except Exception as e:
                    logger.warning("User body is not valid JSON string: %s", e)
                    json_body = cfg.body

    logger.info("📡 Outgoing API Request: %s %s", method, target_url)
    logger.info("🔑 Headers: %s", {k: v if k.lower() != "authorization" else (v[:18] + "...") for k, v in req_headers.items()})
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
                if res.status_code == 401:
                    hint = " (401 Unauthorized: Authentication is missing or invalid. Please check your Authorization header or token)"
                elif res.status_code == 403:
                    hint = " (403 Forbidden: Request unauthorized or insufficient privileges)"
                elif res.status_code == 404:
                    hint = " (404 Not Found: Endpoint does not exist. Please check the URL path)"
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

            records_list: List[Dict[str, Any]] = []
            if isinstance(resolved, list):
                for item in resolved:
                    if isinstance(item, dict):
                        records_list.append(item)
                    else:
                        records_list.append({"value": item})
            elif isinstance(resolved, dict):
                records_list = [resolved]
            elif resolved is not None:
                records_list = [{"value": resolved}]

            count = len(records_list)
            top_5_data = records_list[:5]
            suggested_name = extract_entity_name_from_url(target_url)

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
                "message": f"Connected to {host} (HTTP {res.status_code}) — {count} records found.",
                "latencyMs": latency_ms,
                "top5": top_5_data,
                "suggestedName": suggested_name,
                "recordCount": count,
            }

    except httpx.InvalidURL as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Invalid URL format '%s': %s", target_url, e)
        return {
            "ok": False,
            "message": f"Invalid URL format '{target_url}'. Please check the URL syntax and protocol.",
            "latencyMs": latency_ms,
        }
    except httpx.ConnectError as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Connection failed to '%s': %s", target_url, e)
        return {
            "ok": False,
            "message": f"Could not connect to '{target_url}'. Please verify the host domain, port, or server status.",
            "latencyMs": latency_ms,
        }
    except httpx.TimeoutException:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Connection timed out to %s", target_url)
        return {"ok": False, "message": f"Connection timed out after 15 seconds for '{target_url}'.", "latencyMs": latency_ms}
    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Unexpected error: %s", str(e))
        return {"ok": False, "message": f"Request failed: {str(e)}", "latencyMs": latency_ms}

@rest_api_router.post("/fetch-data")
async def fetch_rest_api_data(req: TestConnectionRequest):
    if not req.config:
        return {"ok": False, "message": "Endpoint configuration is required.", "records": [], "latencyMs": 0}
    cfg = req.config
    err = _validate_url(cfg.url)
    if err:
        return {"ok": False, "message": err, "records": [], "latencyMs": 0}

    target_url = cfg.url.strip()
    req_headers = _build_headers(cfg)
    method = cfg.method.upper() if cfg.method else "POST"

    # Prepare JSON request body directly from user input
    json_body = None
    if method in ("POST", "PUT", "PATCH"):
        if cfg.body is not None and str(cfg.body).strip():
            if isinstance(cfg.body, (dict, list)):
                json_body = cfg.body
            elif isinstance(cfg.body, str):
                try:
                    json_body = json.loads(cfg.body)
                except Exception as e:
                    logger.warning("User body is not valid JSON string: %s", e)
                    json_body = cfg.body

    start_time = time.time()
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True, verify=False) as client:
            res = await client.request(method, target_url, headers=req_headers, json=json_body)
            latency_ms = int((time.time() - start_time) * 1000)

            if res.status_code >= 400:
                hint = ""
                if res.status_code == 401:
                    hint = " (401 Unauthorized: Authentication is missing or invalid. Please check your Authorization header or token)"
                elif res.status_code == 403:
                    hint = " (403 Forbidden: Request unauthorized or insufficient privileges)"
                elif res.status_code == 404:
                    hint = " (404 Not Found: Endpoint does not exist. Please check the URL path)"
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

    except httpx.InvalidURL as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Invalid URL format '%s': %s", target_url, e)
        return {
            "ok": False,
            "message": f"Invalid URL format '{target_url}'. Please check the URL syntax and protocol.",
            "records": [],
            "latencyMs": latency_ms,
        }
    except httpx.ConnectError as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Connection failed to '%s': %s", target_url, e)
        return {
            "ok": False,
            "message": f"Could not connect to '{target_url}'. Please verify the host domain, port, or server status.",
            "records": [],
            "latencyMs": latency_ms,
        }
    except httpx.TimeoutException:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Connection timed out to %s", target_url)
        return {
            "ok": False,
            "message": f"Connection timed out after 30 seconds for '{target_url}'.",
            "records": [],
            "latencyMs": latency_ms,
        }
    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.error("❌ Unexpected error fetching '%s': %s", target_url, str(e))
        return {
            "ok": False,
            "message": f"Request failed: {str(e)}",
            "records": [],
            "latencyMs": latency_ms,
        }


@rest_api_router.post("/discover")
async def discover_rest_api_schema(req: TestConnectionRequest):
    """Directly fetch records and dynamically discover schema in Python backend."""
    return await fetch_rest_api_data(req)

@rest_api_router.post("/generate-descriptions")
async def generate_descriptions_endpoint(
    req: GenerateDescriptionsRequest,
    client_name: Optional[str] = None,
    user_id: Optional[int] = None,
):
    """Invokes the backend AI agent to generate module and field descriptions scoped to client and user."""
    target_client = req.client_name or client_name
    target_user_id = req.user_id or user_id
    return await run_description_agent(req.modules, client_name=target_client, user_id=target_user_id)


@rest_api_router.get("/db-modules")
async def get_db_modules_endpoint(client_name: Optional[str] = None, user_id: Optional[int] = None):
    """Returns active database modules and their schemas for relationship mapping."""
    from .relation_Db_fetch import fetch_existing_db_modules
    return {"ok": True, "modules": fetch_existing_db_modules(client_name=client_name, user_id=user_id)}

api_source_router.include_router(rest_api_router)
api_source_router.include_router(csv_source_router)
api_source_router.include_router(excel_source_router)

