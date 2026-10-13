"""
Analysis Metadata — contract_hierarchy module

contract_hierarchy ->  menu/hierarchy structure linking a contract to localities, divisions, and buildings for navigation/grouping
"""

CONTRACT_HIERARCHY_SCHEMA: dict[str, str] = {

    "HierarchyIDPK": (
        "Internal numeric ID for this hierarchy menu record."
    ),

    "HierCode": (
        "Unique code for this hierarchy menu record. Primary reference ID."
    ),

    "HierName": (
        "Name of this hierarchy menu node."
    ),

    "IsEnableValue": (
        "Boolean — true means this hierarchy node is enabled. Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means this record is still a draft, not finalized. Example: 'true','false'"
    ),

    "Remarks": (
        "Free-text remarks about this hierarchy record."
    ),

    "ContractID": (
        "Internal numeric ID of the contract this hierarchy node belongs to. ContractCode/ContractName are the user-facing identifiers for the same contract."
    ),

    "LocalityID": (
        "Internal numeric ID of the locality this hierarchy node belongs to. LocalityCode/LocalityName are the user-facing identifiers for the same locality."
    ),

    "MenuID": (
        "Internal numeric ID of the menu this hierarchy node belongs to."
    ),

    "DivisionID": (
        "Internal numeric ID of the division this hierarchy node belongs to."
    ),

    "BuildingID": (
        "Internal numeric ID of the building this hierarchy node belongs to."
    ),

    "IsActive": (
        "Boolean — true means this hierarchy record is active in the system. Example: 'true','false'"
    ),

    "DeleStat": (
        "Boolean — true means this record has been soft-deleted. Example: 'true','false'"
    ),

    "CreatedUserID": (
        "Internal numeric ID of the user who created this record."
    ),

    "ContractCode": (
        "Code of the contract this hierarchy node belongs to."
    ),

    "ContractName": (
        "Name of the contract this hierarchy node belongs to."
    ),

    "LocalityCode": (
        "Code of the locality this hierarchy node belongs to."
    ),

    "LocalityName": (
        "Name of the locality this hierarchy node belongs to."
    ),

    "ImportIcoRef": (
        "Import/icon reference string used for this hierarchy node's display."
    ),

    "MenuCode": (
        "Code of the menu this hierarchy node belongs to."
    ),

    "MenuDisplayName": (
        "Display name of the menu shown to users for this hierarchy node."
    ),

    "MenuIconFont": (
        "Icon font class/reference used to render this menu's icon."
    ),

    "MenuOrder": (
        "Numeric sort order of this menu node within its hierarchy level. Example: '1','2','3'"
    ),

    "MenuRef": (
        "Internal numeric reference ID used to link this menu node to its definition."
    ),
}
