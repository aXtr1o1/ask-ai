import json
import logging
import re
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from graphql import build_schema, graphql_sync
from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("graphql_route")
graphql_router = APIRouter(tags=["graphql"])

# Standard GraphQL Schema Definition (Pure SDL)
SCHEMA_SDL = """
scalar JSON

type FieldMetadata {
  id: Int!
  sourceName: String
  canonicalName: String
  dataType: String
  semanticType: String
  description: String
}

type ModuleInfo {
  id: Int!
  sourceId: Int!
  name: String!
  description: String
  fields: [FieldMetadata!]!
}

type RecordResult {
  total: Int!
  count: Int!
  records: [JSON!]!
}

type SourceSummary {
  id: Int!
  name: String!
  sourceType: String!
  status: String!
}

type Query {
  records(
    moduleId: Int
    moduleName: String
    filter: JSON
    search: String
    limit: Int
    offset: Int = 0
  ): RecordResult
  module(id: Int, name: String): ModuleInfo
  sources: [SourceSummary!]!
}
"""

schema = build_schema(SCHEMA_SDL)
class QueryResolver:
    def sources(self, info):
        with get_db_cursor() as cur:
            cur.execute(
                """
                SELECT id, name, source_type, status
                FROM schemabreakdown.source
                ORDER BY id DESC;
                """
            )
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "sourceType": r[2],
                    "status": r[3],
                }
                for r in cur.fetchall()
            ]

    def module(self, info, id: Optional[int] = None, name: Optional[str] = None):
        with get_db_cursor() as cur:
            if id is not None:
                cur.execute(
                    "SELECT id, source_id, name, description FROM schemabreakdown.module_metadata WHERE id = %s;",
                    (id,),
                )
            elif name:
                cur.execute(
                    "SELECT id, source_id, name, description FROM schemabreakdown.module_metadata WHERE LOWER(name) = LOWER(%s) LIMIT 1;",
                    (name,),
                )
            else:
                return None

            mod_row = cur.fetchone()
            if not mod_row:
                return None

            cur.execute(
                """
                SELECT id, source_name, canonical_name, data_type, semantic_type, description
                FROM schemabreakdown.field_metadata
                WHERE module_id = %s
                ORDER BY id ASC;
                """,
                (mod_row[0],),
            )
            field_rows = cur.fetchall()

            return {
                "id": mod_row[0],
                "sourceId": mod_row[1],
                "name": mod_row[2],
                "description": mod_row[3],
                "fields": [
                    {
                        "id": f[0],
                        "sourceName": f[1],
                        "canonicalName": f[2],
                        "dataType": f[3],
                        "semanticType": f[4],
                        "description": f[5],
                    }
                    for f in field_rows
                ],
            }

    def records(
        self,
        info,
        moduleId: Optional[int] = None,
        moduleName: Optional[str] = None,
        filter: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ):
        with get_db_cursor() as cur:
            # 1. Dynamically resolve moduleId from moduleName or description keywords (zero hardcoding)
            if moduleId is None and moduleName:
                cur.execute(
                    """
                    SELECT id FROM schemabreakdown.module_metadata 
                    WHERE LOWER(name) = LOWER(%s) 
                       OR LOWER(description) ILIKE %s
                    ORDER BY (LOWER(name) = LOWER(%s)) DESC
                    LIMIT 1;
                    """,
                    (moduleName.strip(), f"%{moduleName.strip()}%", moduleName.strip()),
                )
                m_row = cur.fetchone()
                if not m_row:
                    logger.warning("Module '%s' not found in metadata", moduleName)
                    return {"total": 0, "count": 0, "records": []}
                moduleId = m_row[0]
            elif moduleId is None:
                cur.execute("SELECT id FROM schemabreakdown.module_metadata ORDER BY id ASC LIMIT 1;")
                m_row = cur.fetchone()
                if not m_row:
                    return {"total": 0, "count": 0, "records": []}
                moduleId = m_row[0]

            # 2. Total record count inside the single row
            cur.execute(
                "SELECT jsonb_array_length(data) FROM schemabreakdown.data_records WHERE module_id = %s;",
                (moduleId,),
            )
            cnt = cur.fetchone()
            total = cnt[0] if cnt else 0

            # 3. Dynamic JSONB filtering against array elements
            conditions = ["module_id = %s"]
            params = [moduleId]

            if filter and isinstance(filter, dict):
                op_map = {"gte": ">=", "lte": "<=", "gt": ">", "lt": "<", "eq": "="}
                for k, v in filter.items():
                    if v is None:
                        continue
                    if isinstance(v, dict):
                        for op, val in v.items():
                            clean_op = op.lstrip("_").lower()
                            sql_op = op_map.get(clean_op)
                            if sql_op and val is not None:
                                conditions.append(f"(elem.value->>%s)::text {sql_op} %s")
                                params.extend([str(k), str(val)])
                    elif str(v).strip():
                        conditions.append("elem.value->>%s ILIKE %s")
                        params.append(str(k))
                        params.append(f"%{v}%")

            # 4. Multi-token sanitized keyword search across JSON elements
            if search and str(search).strip():
                raw_words = str(search).strip().split()
                tokens = [re.sub(r'[^a-zA-Z0-9_\-]', '', w).strip() for w in raw_words]
                clean_tokens = [t for t in tokens if len(t) > 1] or [str(search).strip()]
                for token in clean_tokens:
                    conditions.append("elem.value::text ILIKE %s")
                    params.append(f"%{token}%")

            where_clause = " AND ".join(conditions)

            sql_limit = " LIMIT %s" if limit is not None else ""
            query_params = list(params) + ([limit] if limit is not None else [])
            sql_offset = " OFFSET %s" if offset else ""
            if offset:
                query_params.append(offset)

            cur.execute(
                f"""
                SELECT elem.value
                FROM schemabreakdown.data_records,
                     jsonb_array_elements(COALESCE(data, '[]'::jsonb)) AS elem
                WHERE {where_clause}
                {sql_limit}{sql_offset};
                """,
                query_params,
            )
            rows = [r[0] for r in cur.fetchall()]

            return {
                "total": total,
                "count": len(rows),
                "records": rows,
            }


class GraphQLRequest(BaseModel):
    query: str
    variables: Optional[Dict[str, Any]] = None
    operationName: Optional[str] = None


@graphql_router.get("/graphql", response_class=HTMLResponse, summary="Interactive GraphQL Playground")
def graphql_playground_endpoint():
    """Serves the interactive GraphiQL IDE for testing queries in the browser."""
    return HTMLResponse(content=GRAPHIQL_HTML)


@graphql_router.post("/graphql", summary="Execute Pure GraphQL queries")
def graphql_post_endpoint(req: GraphQLRequest):
    try:
        execution_result = graphql_sync(
            schema=schema,
            source=req.query,
            root_value=QueryResolver(),
            variable_values=req.variables,
            operation_name=req.operationName,
        )

        response: Dict[str, Any] = {}
        if execution_result.errors:
            response["errors"] = [
                {"message": str(err.message)} for err in execution_result.errors
            ]
        if execution_result.data:
            response["data"] = execution_result.data

        return response
    except Exception as e:
        logger.error("GraphQL execution failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
