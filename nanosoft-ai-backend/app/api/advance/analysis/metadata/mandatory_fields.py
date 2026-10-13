"""
Analysis Agent — Mandatory Fields Registry

Purpose:
    Defines the cross-module relationship fields that MUST always be present
    in filter_fields for each module, regardless of what the LLM selects.

Why:
    The Execution Agent needs these fields to:
      - Relate records across modules (e.g. BDM → Asset, BDM → Contract)
      - Provide location context (Locality → Building → Floor → Spot)
      - Identify who did the work (technician names)
      - Identify what was worked on (asset identifiers)

    Without these fields, the retrieval layer trims them out and the
    Execution Agent receives disconnected, context-free data.

Injection Logic (in agent.py):
    After the LLM builds filter_fields:
    - If a mandatory field is ALREADY selected by the LLM  → skip (don't duplicate)
    - If a mandatory field is MISSING from LLM's selection → inject it
      with its description taken from the module's metadata schema (MODULE_SCHEMAS)

Field selection rationale per module:
    assets    → AssetTagNo (PK), location spine, division/discipline (classification)
    bdm       → ComplaintNo (PK), AssetTagNo (→ assets), ContractName (→ contracts),
                location spine, division/discipline, tech names (→ employees)
    ppm       → WorkOrder (PK), AssetTagNo (→ assets), EquipmentRefNo (→ assets),
                ContractName (→ contracts), location spine, division/discipline
    fa        → RMComplaintNo (PK), ContractName (→ contracts),
                location spine, division
    sb        → SBCreWorkOrder (PK), ContractName (→ contracts),
                location spine, division/discipline
    contracts → ContractCode (PK), ContractName (used as FK in all work modules)
    employees → EmployeeCode (PK), EmployeeFullName, DesignationName
    location  → LocalityIDPK (PK), LocalityCode, LocalityName,
                plus CityName and LocalityGroupName (regional context)
    building  → BuildingIDPK (PK), BuildingCode, BuildingName,
                LocalityID (FK → location.LocalityIDPK) plus parent Locality
                code/name, plus AssBuildingTypeName, NoOfFloors, NoOfSpots
                (attributes exclusive to this module)
    floor     → FloorIDPK (PK), FloorCode, FloorName,
                BuildingID (FK → building.BuildingIDPK), LocalityID
                (FK → location.LocalityIDPK), plus parent Building/Locality
                codes/names
    spot      → SpotIDPK (PK), SpotCode, SpotName,
                FloorID (FK → floor.FloorIDPK), BuildingID
                (FK → building.BuildingIDPK), LocalityID
                (FK → location.LocalityIDPK), plus parent Floor/Building/
                Locality codes/names, plus SpotTypeName (exclusive to this module)
"""

# =============================================================================
# MANDATORY_FIELDS
# Key   : module name (must match keys in MODULE_SCHEMAS)
# Value : list of field names that MUST always appear in filter_fields
#         All field names here MUST exist in the corresponding module's schema.
# =============================================================================
MANDATORY_FIELDS: dict[str, list[str]] = {

    # Physical Asset Register
    # PK + location spine + classification (used as FK target by bdm/ppm)
    "assets": [
        "AssetTagNo",           # PK — referenced by bdm.AssetTagNo, ppm.AssetTagNo
        "EquipmentName",        # human-readable asset name
        "DivisionName",         # classification — shared across all work modules
        "DisciplineName",       # sub-classification — shared across work modules
        "LocalityName",         # location spine level 1
        "BuildingName",         # location spine level 2
        "FloorName",            # location spine level 3
        "SpotName",             # location spine level 4
    ],

    # Breakdown / Reactive Maintenance
    # PK + FK to assets + FK to contracts + location + personnel
    "bdm": [
        "ComplaintNo",          # PK — unique work order identifier
        "AssetTagNo",           # FK → assets.AssetTagNo
        "ContractName",         # FK → contracts.ContractName
        "DivisionName",         # classification
        "DisciplineName",       # sub-classification
        "LocalityName",         # location spine level 1
        "BuildingName",         # location spine level 2
        "FloorName",            # location spine level 3
        "SpotName",             # location spine level 4
        "AnalysisTechName",     # FK → employees (who analysed)
        "ExecutionTechName",    # FK → employees (who executed)
    ],

    # Planned Preventive Maintenance
    # PK + FK to assets + FK to contracts + location + personnel
    "ppm": [
        "WorkOrder",            # PK — unique PPM work order identifier
        "AssetTagNo",           # FK → assets.AssetTagNo
        "EquipmentRefNo",       # FK → assets.EquipmentRefNo (alternate asset link)
        "ContractName",         # FK → contracts.ContractName
        "EquipmentName",        # human-readable asset name
        "DivisionName",         # classification
        "DisciplineName",       # sub-classification
        "LocalityName",         # location spine level 1
        "BuildingName",         # location spine level 2
        "FloorName",            # location spine level 3
        "SpotName",             # location spine level 4
        "PMTechName",           # FK → employees (who did the PPM)
    ],

    # Facility Audits & Remedial
    # PK + FK to contracts + location + personnel
    "fa": [
        "RMComplaintNo",        # PK — unique audit/remedial identifier
        "ContractName",         # FK → contracts.ContractName
        "DivisionName",         # classification
        "LocalityName",         # location spine level 1
        "BuildingName",         # location spine level 2
        "FloorName",            # location spine level 3
        "SpotName",             # location spine level 4
        "RMTechName",           # FK → employees (who executed the audit)
    ],

    # Schedule Bookings (Housekeeping)
    # PK + FK to contracts + location + personnel
    "sb": [
        "SBCreWorkOrder",       # PK — unique schedule booking identifier
        "ContractName",         # FK → contracts.ContractName
        "DivisionName",         # classification
        "DisciplineName",       # sub-classification
        "LocalityName",         # location spine level 1
        "BuildingName",         # location spine level 2
        "FloorName",            # location spine level 3
        "SpotName",             # location spine level 4
        "SBTechName",           # FK → employees (who performed the booking)
    ],

    # Maintenance Contracts Register
    # PK + ContractName (used as FK in all work modules)
    "contracts": [
        "ContractCode",         # PK — unique contract identifier
        "ContractName",         # FK target — referenced by bdm/ppm/fa/sb
        "CustomerName",         # who the contract is with
        "ContStStatus",         # current contract status
    ],

    # Employee / Workforce Register
    # PK + name + role (referenced by bdm/ppm/fa/sb tech name fields)
    "employees": [
        "EmployeeCode",         # PK — unique employee identifier
        "EmployeeFullName",     # FK target — matched against TechName fields
        "DesignationName",      # role (Technician, Supervisor, Engineer, etc.)
        "DepartmentName",       # which department this employee belongs to
    ],

    # Asset Warranty — PK + asset it belongs to (FK → assets)
    "asset_warranty": [
        "AssetWarrantyIDPK",    # PK
        "AssetTagNo",           # FK → assets.AssetTagNo
        "EquipmentName",        # human-readable asset name
    ],

    # Asset Frequency — PK + asset (FK → assets) + the frequency applied
    "asset_frequency": [
        "AssetFreqIDPK",        # PK
        "AssetTagNo",           # FK → assets.AssetTagNo
        "EquipmentName",        # human-readable asset name
        "FMFrequencyName",      # which maintenance frequency applies
    ],

    # Asset Spare Parts — PK + asset (FK → assets) + the part
    "asset_spare_parts": [
        "AssSparePartsIDPK",    # PK
        "AssetTagNo",           # FK → assets.AssetTagNo
        "EquipmentName",        # human-readable asset name
        "AssMaterialName",      # the spare part / material
    ],

    # Contract Hierarchy — PK + contract (FK → contracts) + locality
    "contract_hierarchy": [
        "HierarchyIDPK",        # PK
        "ContractCode",         # FK → contracts.ContractCode
        "ContractName",         # FK → contracts.ContractName
        "LocalityName",         # FK → location.LocalityName
    ],

    # Employee Deployment — PK + employee (FK → employees) + contract + site
    "emp_deployment": [
        "EmpDeploymentDetailsIDPK",  # PK
        "EmployeeCode",         # FK → employees.EmployeeCode
        "FirstName",            # employee name
        "DesignationName",      # role
        "ContractName",         # FK → contracts.ContractName
        "LocalityName",         # FK → location.LocalityName
        "BuildingName",         # FK → building.BuildingName
    ],

    # Sub Component — PK + parent asset (FK → assets) + location spine + classification
    "sub_component": [
        "SubComponentIDPK",     # PK
        "SubComponentName",     # human-readable sub-component name
        "AssetTagNo",           # FK → assets.AssetTagNo (parent asset)
        "EquipmentName",        # parent asset name
        "DivisionName",         # classification
        "DisciplineName",       # sub-classification
        "LocalityName",         # location spine level 1
        "BuildingName",         # location spine level 2
        "FloorName",            # location spine level 3
        "SpotName",             # location spine level 4
    ],

    # Locality Register (Parent Node)
    "location": [
        "LocalityIDPK",       # PK — unique locality identifier
        "LocalityCode",       # short code (e.g. DXB, DM, RUW)
        "LocalityName",       # human-readable name (e.g. Dubai, Doha, Ruwi)
        "CityName",           # city this locality belongs to
        "LocalityGroupName",  # group/region context
    ],

    # Building Register (Parent Node)
    "building": [
        "BuildingIDPK",        # PK — unique building identifier
        "BuildingCode",        # short code (e.g. B1-SB)
        "BuildingName",        # human-readable name (e.g. Building 1 SB)
        "LocalityID",          # FK → location.LocalityIDPK (actual join key)
        "LocalityCode",        # parent locality code (for context)
        "LocalityName",        # parent locality name (for context)
        "AssBuildingTypeName", # classification/type — exclusive to this module
        "NoOfFloors",          # key metric — how many floors this building has
        "NoOfSpots",           # key metric — how many spots this building has
    ],

    # Floor Register (Parent Node)
    "floor": [
        "FloorIDPK",          # PK — unique floor identifier
        "FloorCode",          # short code (e.g. GF, RF)
        "FloorName",          # human-readable name (e.g. Ground Floor, Rooftop)
        "BuildingID",         # FK → building.BuildingIDPK (actual join key)
        "BuildingCode",       # parent building code (for context)
        "BuildingName",       # parent building name (for context)
        "LocalityID",         # FK → location.LocalityIDPK (actual join key)
        "LocalityCode",       # parent locality code (for context)
        "LocalityName",       # parent locality name (for context)
    ],

    # Spot Register (Parent Node)
    "spot": [
        "SpotIDPK",           # PK — unique spot identifier
        "SpotCode",           # short code (e.g. GF-TOM)
        "SpotName",           # human-readable name (e.g. Tomorrow, Office)
        "FloorID",            # FK → floor.FloorIDPK (actual join key)
        "FloorCode",          # parent floor code (for context)
        "FloorName",          # parent floor name (for context)
        "BuildingID",         # FK → building.BuildingIDPK (actual join key)
        "BuildingCode",       # parent building code (for context)
        "BuildingName",       # parent building name (for context)
        "LocalityID",         # FK → location.LocalityIDPK (actual join key)
        "LocalityCode",       # parent locality code (for context)
        "LocalityName",       # parent locality name (for context)
        "SpotTypeName",       # type of spot (e.g. Medical Area, Office, Parking)
    ],
}
