"""
Analysis Metadata — sub_component module

Sub-components/parts attached to a parent asset, with their own lifecycle
(install/purchase/scrap dates, life-in-years), location breakdown
(locality/discipline/division/building/spot/floor/service area), and
classification (make/model/trade group).
"""

SUB_COMPONENT_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "SubComponentIDPK": (
        "Internal numeric ID for this sub-component record. This is the "
        "table's own business-facing numeric ID, not the generic sync PK."
    ),

    "SubComponentCode": (
        "Unique code for this sub-component record. Primary reference ID."
    ),

    "SubTagNo": (
        "Tag number of this sub-component."
    ),

    "SubComponentName": (
        "Name of this sub-component/part."
    ),

    "SubAssetBarCode": (
        "Barcode assigned to this sub-component."
    ),

    "SerialNo": (
        "Serial number of this sub-component."
    ),

    "TechSpechName": (
        "Technical specification name/description of this sub-component."
    ),

    # --- Enablement flags ---
    "IsEnablePPM": (
        "Boolean — true means this sub-component is enabled for planned "
        "preventive maintenance work. Example: 'true','false'"
    ),

    "IsEnableBDM": (
        "Boolean — true means this sub-component is enabled for breakdown "
        "maintenance work. Example: 'true','false'"
    ),

    "IsEnableBMS": (
        "Boolean — true means this sub-component is enabled for building "
        "management system integration. Example: 'true','false'"
    ),

    "IsEnableDSM": (
        "Boolean — true means this sub-component is enabled for DSM work. "
        "Example: 'true','false'"
    ),

    "IsHouseKeeping": (
        "Boolean — true means this sub-component is tagged for housekeeping. "
        "Example: 'true','false'"
    ),

    "BarcodeStat": (
        "Boolean — status of the sub-component's barcode. "
        "Example: 'true','false'"
    ),

    # --- Lifecycle ---
    "AssetSubSerialNo": (
        "Numeric serial sequence of this sub-component under its parent asset."
    ),

    "InstalledDate": (
        "Date the sub-component was installed. Format: 'YYYY-MM-DD'. "
        "Example: '2023-01-15'"
    ),

    "SubComponentPurchaseDate": (
        "Date the sub-component was purchased. Format: 'YYYY-MM-DD'. "
        "Example: '2022-11-01'"
    ),

    "LifeInYear": (
        "Expected service life of the sub-component, in years. "
        "Example: '1','5','10'"
    ),

    "IsScraped": (
        "Boolean — true means this sub-component has been scrapped/decommissioned. "
        "Example: 'true','false'"
    ),

    "ScrapDate": (
        "Date the sub-component was scrapped. Format: 'YYYY-MM-DD'. "
        "Example: '2025-03-10'"
    ),

    "ScrapValue": (
        "Residual/scrap value recorded for this sub-component. "
        "Example: '500','0'"
    ),

    # --- Position ---
    "Longitude": (
        "Longitude coordinate of this sub-component's physical location."
    ),

    "Latitude": (
        "Latitude coordinate of this sub-component's physical location."
    ),

    # --- Snag / remarks ---
    "IsSnagged": (
        "Boolean — true means this sub-component currently has an open snag. "
        "Example: 'true','false'"
    ),

    "SnaggedRemarks": (
        "Free-text remarks about the snag raised against this sub-component."
    ),

    "GRNNo": (
        "Goods Receipt Note number associated with this sub-component."
    ),

    "OrderKey": (
        "Internal numeric key of the order this sub-component was procured under."
    ),

    "IsDraft": (
        "Boolean — true means this sub-component record is still a draft, "
        "not finalized. Example: 'true','false'"
    ),

    "BMSKey": (
        "Internal numeric key linking this sub-component to its BMS point/tag."
    ),

    "Remarks": (
        "Free-text remarks about this sub-component record."
    ),

    # --- Parent / classification foreign keys ---
    "AssetID": (
        "Internal numeric ID of the parent asset this sub-component belongs to. "
        "AssetTagNo/AssetBarcode are the user-facing identifiers for the same asset."
    ),

    "LocalityID": (
        "Internal numeric ID of the locality this sub-component is in. "
        "LocalityCode/LocalityName are the user-facing identifiers for the same locality."
    ),

    "DisciplineID": (
        "Internal numeric ID of the discipline this sub-component belongs to. "
        "DisciplineCode/DisciplineName are the user-facing identifiers for the same discipline."
    ),

    "DivisionID": (
        "Internal numeric ID of the division this sub-component belongs to. "
        "DivisionCode/DivisionName are the user-facing identifiers for the same division."
    ),

    "BuildingID": (
        "Internal numeric ID of the building this sub-component is in. "
        "BuildingCode/BuildingName are the user-facing identifiers for the same building."
    ),

    "SpotID": (
        "Internal numeric ID of the spot this sub-component is located at. "
        "SpotCode/SpotName are the user-facing identifiers for the same spot."
    ),

    "FloorID": (
        "Internal numeric ID of the floor this sub-component is on. "
        "FloorCode/FloorName are the user-facing identifiers for the same floor."
    ),

    "ServiceAreaID": (
        "Internal numeric ID of the service area this sub-component belongs to. "
        "ServiceAreaCode/ServiceAreaName are the user-facing identifiers for the same service area."
    ),

    "MakeID": (
        "Internal numeric ID of the make/manufacturer of this sub-component. "
        "MakeCode/MakeName are the user-facing identifiers for the same make."
    ),

    "ModelID": (
        "Internal numeric ID of the model of this sub-component. "
        "ModelCode/ModelName are the user-facing identifiers for the same model."
    ),

    "TradeGroupID": (
        "Internal numeric ID of the trade group this sub-component belongs to. "
        "TradeGroupCode/TradeGroupName are the user-facing identifiers for the same trade group."
    ),

    # --- Status flags ---
    "IsActive": (
        "Boolean — true means this sub-component record is active in the system. "
        "Example: 'true','false'"
    ),

    "DeleStat": (
        "Boolean — true means this sub-component record has been soft-deleted. "
        "Example: 'true','false'"
    ),

    "CreatedUserID": (
        "Internal numeric ID of the user who created this sub-component record."
    ),

    # --- Parent asset identifiers (denormalized) ---
    "EquipmentName": (
        "Name of the parent asset/equipment this sub-component belongs to."
    ),

    "EquipmentRefNo": (
        "Reference number of the parent asset/equipment this sub-component belongs to."
    ),

    "AssetBarcode": (
        "Barcode of the parent asset this sub-component belongs to."
    ),

    "AssetTagNo": (
        "Tag number of the parent asset this sub-component belongs to."
    ),

    # --- Location breakdown (denormalized Code + Name pairs) ---
    "LocalityCode": (
        "Code of the locality this sub-component is in."
    ),

    "LocalityName": (
        "Name of the locality this sub-component is in."
    ),

    "DisciplineCode": (
        "Code of the discipline this sub-component belongs to."
    ),

    "DisciplineName": (
        "Name of the discipline this sub-component belongs to."
    ),

    "DivisionCode": (
        "Code of the division this sub-component belongs to."
    ),

    "DivisionName": (
        "Name of the division this sub-component belongs to."
    ),

    "BuildingCode": (
        "Code of the building this sub-component is in."
    ),

    "BuildingName": (
        "Name of the building this sub-component is in."
    ),

    "SpotCode": (
        "Code of the spot this sub-component is located at."
    ),

    "SpotName": (
        "Name of the spot this sub-component is located at."
    ),

    "FloorCode": (
        "Code of the floor this sub-component is on."
    ),

    "FloorName": (
        "Name of the floor this sub-component is on."
    ),

    "ServiceAreaCode": (
        "Code of the service area this sub-component belongs to."
    ),

    "ServiceAreaName": (
        "Name of the service area this sub-component belongs to."
    ),

    # --- Classification (denormalized Code + Name pairs) ---
    "MakeCode": (
        "Code of the make/manufacturer of this sub-component."
    ),

    "MakeName": (
        "Name of the make/manufacturer of this sub-component."
    ),

    "ModelCode": (
        "Code of the model of this sub-component."
    ),

    "ModelName": (
        "Name of the model of this sub-component."
    ),

    "TradeGroupCode": (
        "Code of the trade group this sub-component belongs to."
    ),

    "TradeGroupName": (
        "Name of the trade group this sub-component belongs to."
    ),
}
