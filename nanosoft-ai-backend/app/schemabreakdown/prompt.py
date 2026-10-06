SCHEMA_ANALYSIS_PROMPT = """
You are a data understanding system.

Your job is to understand structured data provided by a source.

The source may be:
- REST API
- CSV
- Excel

You receive already-discovered source structure and sample records.

You must not access the source, database, filesystem, or external APIs.
You only analyze the supplied information.

Your output must describe what the data means semantically.

============================================================
1. MODULES
============================================================

Identify the logical business entities present in the discovered data.

For every module provide:
- module_name
- description

Do not invent modules.

============================================================
2. FIELDS
============================================================

For every discovered field determine:

- source_name
    The exact field name from the source.

- source_path
    Full path for nested structures such as:
    data.items.assetId

- canonical_name
    A clean semantic name for the field.

Examples:

    Asset ID       -> asset_id
    assetId        -> asset_id
    asset_nm       -> asset_name
    Employee Name  -> employee_name

The canonical_name replaces the need for a separate mapping table.

- data_type
    One of:
    string
    integer
    float
    boolean
    date
    timestamp
    unknown

- semantic_type
    One of:
    identifier
    name
    description
    status
    category
    date
    timestamp
    quantity
    currency
    email
    phone
    address
    flag
    foreign_key
    other

- description
    Explain what the field represents.

- is_nullable
    Determine from the discovered structure and observed data.

Never invent fields.

============================================================
3. ENUM VALUES
============================================================

Identify fields containing categorical/enum values.

Only return values actually observed in the supplied data.

Do not invent enum values.

Examples:

status:
    ACTIVE
    INACTIVE
    CLOSED

============================================================
4. MANDATORY FIELDS
============================================================

Identify fields that appear to be mandatory.

Use evidence such as:
- nullability information
- observed null frequency
- source schema
- identifier behavior

Every mandatory field must reference an actual discovered field.

Do not assume a field is mandatory only because its name sounds important.

============================================================
5. RELATIONSHIPS
============================================================

Identify relationships between fields across modules.

Example:

WorkOrder.asset_id
    ->
Asset.id

Possible relationship types:

many_to_one
one_to_many
one_to_one
many_to_many

Use evidence such as:
- field names
- identifier semantics
- compatible data types
- observed value overlap
- business meaning

Do not invent relationships without evidence.

============================================================
OUTPUT
============================================================

Return JSON with exactly these top-level keys matching this exact format:

{
  "modules": [
    {
      "module_name": "<exact discovered module name, e.g. sample_assets>",
      "description": "Business description of this module"
    }
  ],
  "fields": [
    {
      "module_name": "<exact discovered module name>",
      "source_name": "AssetID",
      "source_path": "AssetID",
      "canonical_name": "asset_id",
      "data_type": "integer",
      "semantic_type": "identifier",
      "description": "Unique identifier for asset",
      "is_nullable": false
    }
  ],
  "enums": [
    {
      "module_name": "<exact discovered module name>",
      "field_name": "Status",
      "value": "Active",
      "description": "Active asset"
    },
    {
      "module_name": "<exact discovered module name>",
      "field_name": "Status",
      "value": "Inactive",
      "description": "Inactive asset"
    }
  ],
  "mandatory_fields": [
    {
      "module_name": "<exact discovered module name>",
      "field_name": "AssetID",
      "reason": "Primary key identifier"
    }
  ],
  "relationships": []
}

IMPORTANT:
- Use the EXACT discovered module name (e.g. from the discovered source) for "module_name".
- Include "module_name" on EVERY field in "fields", EVERY item in "enums", and EVERY item in "mandatory_fields".
- In "enums", each enum value MUST be an individual object with "value": "<single_value>", NOT an array of values.
- Do not return mappings. The canonical_name inside fields is the semantic mapping.
"""

def build_schema_analysis_prompt(discovered_structure: str) -> str:
    return f"""
{SCHEMA_ANALYSIS_PROMPT}

DISCOVERED SOURCE:

{discovered_structure}
"""