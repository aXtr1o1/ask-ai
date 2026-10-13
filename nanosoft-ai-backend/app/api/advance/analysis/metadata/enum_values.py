"""
FM Enum Values — Single Source of Truth

All categorical (Enum) field values across all modules.
When the analysis agent sets a filter_value, or the execution agent
filters on a field, the value MUST come from this registry.

Update this file when the database enum values change.
"""

MODULE_ENUMS: dict[str, dict[str, list[str]]] = {

    # =========================================================================
    # BDM — Breakdown / Reactive Maintenance
    # =========================================================================
    "bdm": {
        "WoStatus": [
            "Cancelled",
            "Closed",
            "Open",
        ],
        "PriorityName": [
            "Critical",
            "High",
            "Low",
            "Medium",
            "P1 Critical",
            "P2 High",
            "P3 Medium",
            "P4 Low",
        ],
        "ResponseTAT": [
            "NROT",
            "ROT",
            "SNA",
        ],
        "ResolutionTAT": [
            "COT",
            "NCOT",
        ],
        "WoTypeName": [
            "Asset",
            "BMS",
            "Encode Nature",
            "FA",
            "FA (Facility Audits)",
            "General",
            "PM (Preventive Maintenance)",
        ],
        "ComplaintModeName": [
            "BMS",
            "By Call",
            "By Community Portal",
            "By Mail",
            "By Mobile Portal",
            "By Web Portal",
            "Casual Maintenances",
            "FA",
        ],
        "ComplaintTypeName": [
            "Corrective Maintenance",
            "Incident",
            "Proactive",
            "Reactive Maintenance",
            "Service Request",
        ],
    },

    # =========================================================================
    # PPM — Planned Preventive Maintenance
    # =========================================================================
    "ppm": {
        "PPMStatus": [
            "Open",
            "Closed",
        ],
        "PPMStageName": [
            "Defected Asset",
            "Execution Completed",
            "Execution Completed & Closed",
            "Execution Completed & in Approval Process",
            "Open",
            "Preliminary Confirmed & Open",
            "Staff Assigned",
            "Staff Yet to be Allocated",
            "Standby",
            "Technician Assigned",
            "Work in Progress",
        ],
        "FrequencyName": [
            "10000 KMS",
            "ANNUAL",
            "DAILY",
            "HALFYEARLY",
            "MONTHLY",
            "QUARTERLY",
            "WEEKLY",
        ],

        
    },

    # =========================================================================
    # FA — Facility Audits & Remedial
    # =========================================================================
    "fa": {
        
        "FrequencyName": [
            "ANNUAL",
            "DAILY",
            "HALFYEARLY",
            "MONTHLY",
            "QUARTERLY",
            "WEEKLY",
        ],
        "RMStageName": [
            "Facility Audit - Closed",
            "Facility Audit Request Raised",
            "Staf Assigned for Work Execution",
        ],
        "PriorityName": [
            "Critical",
            "High",
            "Low",
            "Medium",
            "P1 Critical",
            "P2 High",
            "P2-High",
            "P3 Medium",
            "P4 Low",
        ],
        "RMCategoryName": [
            "APRON DAILY INSPECTION",
            "Building Exterior Maintenance Checklist",
            "Facility Condition Assessment Template",
            "Pest Control Checks",
        ],
    },

    # =========================================================================
    # SB — Schedule Bookings
    # =========================================================================
    "sb": {
        "FrequencyName": [
            "ANNUAL",
            "DAILY",
            "HALFYEARLY",
            "MONTHLY",
            "QUARTERLY",
            "WEEKLY",
        ],
        "PPMStageName": [
            "Defected Asset",
            "Execution Completed",
            "Execution Completed & Closed",
            "Execution Completed & in Approval Process",
            "Open",
            "Preliminary Confirmed & Open",
            "Staff Assigned",
            "Staff Yet to be Allocated",
            "Standby",
            "Technician Assigned",
            "Work in Progress",
                ],
    },

    # =========================================================================
    # Assets — Physical Asset Register
    # =========================================================================
    "assets": {
        "StatusName": [
            "Online",
            "Offline",
        ],
        "ConditionName": [
            "Bad",
            "CDT",
            "Good",
            "Immobilized",
            "Operational",
            "ULD",
        ],
        "ServiceAreaName": [
            "N/A",
            "SAC012",
            "SCA013",
        ],
        "TradeGroupName": [
            "OWNED",
            "Owned",
            "RENTED",
        ],
        "PriorityName": [
            "Critical",
            "High",
            "Low",
            "Medium",
            "P1 Critical",
            "P2 High",
            "P2-High",
            "P3 Medium",
            "P4 Low",
        ],
        "AssetTypeName": [
            "Fixed",
            "Movable",
        ],
    },

    # =========================================================================
    # Contracts — Maintenance Contracts Register
    # =========================================================================
    "contracts": {
        "ContStStatus": [
            "Expired",
            "Live",
        ],
        "ContStTypes": [
            "Contract",
            "Projects",
            "Sub Contract",
        ],
        "ContractTypeName": [
            "Annual Maintenance Contract",
            "CAPEX",
            "One Time Job",
            "Warranty Maintenance Contract",
        ],
        "ContractCategName": [
            "In-House",
            "Outsourced",
        ],
        "ContractGroupName": [
            "Contract",
            "Project",
            "Sub Contract",
        ],
        "ConPaymentTermsName": [
            "ANNUAL",
            "MONTHLY",
            "QUARTERLY",
        ],
        "TaxName": [
            "VAT 5%",
        ],
    },

    # =========================================================================
    # Employees — Employee / Workforce Register
    # =========================================================================
    "employees": {
        "EmpGenderName": [
            "Female",
            "Male",
        ],
        "EmployeeTypeName": [
            "Primary",
            "Secondary",
            "Supervisor",
        ],
        "ShiftName": [
            "General Shift",
            "Morning Shift",
            "Night Shift",
        ],
    },

    # =========================================================================
    # Asset Warranty
    # =========================================================================
    "asset_warranty": {
        "WarrantyNotes": [
            "Available",
            "Expired",
        ],
    },

    # =========================================================================
    # Asset Frequency
    # =========================================================================
    "asset_frequency": {
        "FMFrequencyName": [
            "200 KM Interval",
            "Interval KM 400",
            "MONTHLY",
            "Specific  100 KM",
            "Specific 200",
            "Specific 300 KM",
            "Specific KM 2100",
            "Specific KM 2200",
            "Specific KM 2300",
            "Specific KM 2400",
            "Specific KM 400",
            "Specific KM 700",
            "Specific KM 800",
        ],
    },

    # =========================================================================
    # Asset Spare Parts
    # =========================================================================
    "asset_spare_parts": {
        "UOMName": [
            "Each",
        ],
    },

    # =========================================================================
    # Employee Deployment
    # =========================================================================
    "emp_deployment": {
        "EmpDeployTypName": [
            "Shared to multiple site",
            "Stationed at Site",
        ],
        "DesignationName": [
            "CAFM Admin",
            "Cleaner",
            "Driver",
            "Engineer",
            "FM Auditors",
            "Janitors",
            "Manager",
            "Security",
            "Supervisor",
            "Technicians",
        ],
    },

    # =========================================================================
    # Sub Component
    # =========================================================================
    "sub_component": {
        "TradeGroupName": [
            "Owned",
        ],
    },
}


def get_enums(modules: list[str]) -> dict[str, dict[str, list[str]]]:
    """Return enum values for the requested modules only."""
    return {mod: MODULE_ENUMS[mod] for mod in modules if mod in MODULE_ENUMS}


def get_enum_block(modules: list[str]) -> str:
    """Return a clean, readable string of enum values for prompt injection."""
    selected = get_enums(modules)
    if not selected:
        return "(no enum constraints for selected modules)"

    lines = []
    for mod, fields in selected.items():
        lines.append(f"[{mod.upper()}]")
        for field, values in fields.items():
            vals = ", ".join(f'"{v}"' for v in values)
            lines.append(f"  {field}: {vals}")
        lines.append("")
    return "\n".join(lines).strip()


def get_enum_block_for_fields(
    modules: list[str],
    filter_fields: dict[str, dict[str, str]],
) -> str:
    """
    Return enum values ONLY for fields that were selected by the Analysis Agent.

    This prevents the Execution Agent from hallucinating filters on enum fields
    that exist in the enum registry but were NOT included in the retrieved data.

    Args:
        modules:       The active module names e.g. ['bdm', 'ppm']
        filter_fields: The Analysis Agent's output — { module: { field: desc } }
                       Only fields present here will have their enum values included.

    Returns:
        A formatted string of enum values for prompt injection — limited to
        selected fields only. Returns a placeholder string if none apply.
    """
    lines = []

    for mod in modules:
        mod_enums        = MODULE_ENUMS.get(mod, {})
        selected_fields  = filter_fields.get(mod, {})  # fields chosen by Analysis Agent

        # Only keep enums whose field name was actually selected
        relevant_enums = {
            field: values
            for field, values in mod_enums.items()
            if field in selected_fields
        }

        if not relevant_enums:
            continue

        lines.append(f"[{mod.upper()}]")
        for field, values in relevant_enums.items():
            vals = ", ".join(f'"{v}"' for v in values)
            lines.append(f"  {field}: {vals}")
        lines.append("")

    if not lines:
        return "(no enum constraints apply to the selected fields)"

    return "\n".join(lines).strip()