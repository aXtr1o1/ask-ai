"""
Analysis Metadata — asset_frequency module

asset_frequency ->  which maintenance frequency schedule (e.g. monthly, quarterly) applies to which asset
"""

ASSET_FREQUENCY_SCHEMA: dict[str, str] = {

    "AssetFreqIDPK": (
        "Internal numeric ID for this asset-frequency assignment record."
    ),

    "AssetFreqCode": (
        "Unique code for this asset-frequency assignment record. Primary reference ID."
    ),

    "AssetFreqNarration": (
        "Free-text narration/description of this frequency assignment."
    ),

    "IsDraft": (
        "Boolean — true means this record is still a draft, not finalized. Example: 'true','false'"
    ),

    "Remarks": (
        "Free-text remarks about this frequency assignment record."
    ),

    "AssetID": (
        "Internal numeric ID of the asset this frequency schedule applies to. AssetTagNo/AssetBarcode are the user-facing identifiers for the same asset."
    ),

    "FMFrequencyID": (
        "Internal numeric ID of the maintenance frequency (e.g. monthly, quarterly) assigned to the asset."
    ),

    "IsActive": (
        "Boolean — true means this assignment record is active in the system. Example: 'true','false'"
    ),

    "DeleStat": (
        "Boolean — true means this record has been soft-deleted. Example: 'true','false'"
    ),

    "CreatedUserID": (
        "Internal numeric ID of the user who created this record."
    ),

    "EquipmentName": (
        "Name of the asset/equipment this frequency schedule applies to."
    ),

    "EquipmentRefNo": (
        "Reference number of the equipment this frequency schedule applies to."
    ),

    "AssetBarcode": (
        "Barcode of the asset this frequency schedule applies to."
    ),

    "AssetTagNo": (
        "Tag number of the asset this frequency schedule applies to."
    ),

    "FMFrequencyCode": (
        "Code of the maintenance frequency assigned to the asset. Example: 'MON','QTR'"
    ),

    "FMFrequencyName": (
        "Name of the maintenance frequency assigned to the asset. Example: 'Monthly','Quarterly'"
    ),
}
