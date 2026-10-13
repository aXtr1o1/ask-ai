"""
Analysis Metadata — asset_spare_parts module

asset_spare_parts ->  spare parts/materials associated with an asset, with quantities and grouping
"""

ASSET_SPARE_PARTS_SCHEMA: dict[str, str] = {

    "AssSparePartsIDPK": (
        "Internal numeric ID for this spare-part assignment record."
    ),

    "AssSparePartsCode": (
        "Unique code for this spare-part assignment record. Primary reference ID."
    ),

    "AssMaterialCode": (
        "Code of the material/spare part assigned to the asset."
    ),

    "AssMaterialName": (
        "Name of the material/spare part assigned to the asset."
    ),

    "AssQty": (
        "Quantity of this spare part assigned to the asset. Example: '1','5','10.5'"
    ),

    "AssSplitQty": (
        "Split quantity of this spare part, when the assigned quantity is divided across multiple records. Example: '0.5','2'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default spare-part record for the item. Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means this record is still a draft, not finalized. Example: 'true','false'"
    ),

    "Remarks": (
        "Free-text remarks about this spare-part assignment record."
    ),

    "AssetID": (
        "Internal numeric ID of the asset this spare part is assigned to. AssetTagNo/AssetBarcode are the user-facing identifiers for the same asset."
    ),

    "AssSparePartsGroupID": (
        "Internal numeric ID of the spare-parts group this material belongs to."
    ),

    "MaterialID": (
        "Internal numeric ID of the material/spare part itself."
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
        "Name of the asset/equipment this spare part is assigned to."
    ),

    "EquipmentRefNo": (
        "Reference number of the equipment this spare part is assigned to."
    ),

    "AssetBarcode": (
        "Barcode of the asset this spare part is assigned to."
    ),

    "AssetTagNo": (
        "Tag number of the asset this spare part is assigned to."
    ),

    "AssSparePartsGroupCode": (
        "Code of the spare-parts group this material belongs to."
    ),

    "SparePartGroupName": (
        "Name of the spare-parts group this material belongs to."
    ),

    "UOMName": (
        "Unit of measure for the spare-part quantity. Example: 'PCS','KG','LTR'"
    ),
}
