"""
Analysis Metadata — asset_warranty module

Warranty coverage records for assets and sub-components: purchase/expiry
dates, warranty duration, remaining period, and warranty status.
"""

ASSET_WARRANTY_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "AssetWarrantyIDPK": (
        "Internal numeric ID for this warranty record."
    ),

    "AssetWarrantyCode": (
        "Unique code for this warranty record. Primary reference ID."
    ),

    "AssetID": (
        "Internal numeric ID of the asset this warranty belongs to. "
        "AssetTagNo/AssetBarcode are the user-facing identifiers for the same asset."
    ),

    "SubComponentID": (
        "Internal numeric ID of the sub-component this warranty belongs to, "
        "when it applies to a sub-component rather than the whole asset."
    ),

    "CreatedUserID": (
        "Internal numeric ID of the user who created this warranty record."
    ),

    "AssetTagNo": (
        "Tag number of the asset this warranty belongs to."
    ),

    "AssetBarcode": (
        "Barcode of the asset this warranty belongs to."
    ),

    "EquipmentName": (
        "Name of the asset/equipment covered by this warranty."
    ),

    "EquipmentRefNo": (
        "Reference number of the equipment covered by this warranty."
    ),

    "SubComponentName": (
        "Name of the sub-component covered, when the warranty applies to a "
        "sub-component rather than the whole asset. Null for asset-level warranties."
    ),

    # --- Warranty period ---
    "PurchaseDate": (
        "Date the warranted item was purchased. Format: 'YYYY-MM-DD'. "
        "Example: '2023-01-15'"
    ),

    "ExpiryDate": (
        "Date the warranty expires. Format: 'YYYY-MM-DD'. "
        "Example: '2026-01-15'"
    ),

    "NoOfYrsWarr": (
        "Warranty duration in years. "
        "Example: '1','2','5'"
    ),

    "RemainingPeriod": (
        "Remaining warranty period. "
        "Example: '6','12'"
    ),

    "WarrantyNotes": (
        "Free-text notes about this warranty's terms or coverage."
    ),

    "Remarks": (
        "Free-text remarks about this warranty record."
    ),

    # --- Flags ---
    "IsWarrantyStatus": (
        "Boolean — true means the warranty is currently active/valid. "
        "Example: 'true','false'"
    ),

    "IsWarrantyP1": (
        "Boolean — true means this is marked as the primary (P1) warranty "
        "for the item, when more than one warranty record exists for it. "
        "Example: 'true','false'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default warranty record for the item. "
        "Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means this warranty record is still a draft, not finalized. "
        "Example: 'true','false'"
    ),

    "IsActive": (
        "Boolean — true means this warranty record is active in the system. "
        "Example: 'true','false'"
    ),

    "DeleStat": (
        "Boolean — true means this warranty record has been soft-deleted. "
        "Example: 'true','false'"
    ),
}
