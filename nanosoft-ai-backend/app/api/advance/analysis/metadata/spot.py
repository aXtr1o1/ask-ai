"""
Analysis Metadata — spot module

Spot Register.
Records represent specific spots, zones, or parking spaces within a floor.

Field names verified against the actual public.spot table DDL and a
real sample record (2026-09). Note: "IsOccupany" is the real column
spelling in the database (missing the 'c') — not a typo to correct here.
"""

SPOT_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "SpotIDPK": (
        "Internal primary key for the spot record. "
        "Example: '2767'"
    ),

    "SpotCode": (
        "Unique system code assigned to the spot. "
        "Example: 'SP-104','PK-05','GF-TOM'"
    ),

    "SpotName": (
        "Name or description of the specific spot. "
        "Example: 'Appartement-90','Parking Bay 5','Tomorrow','Server Room'"
    ),

    "SpotNo": (
        "Spot number as registered. Often blank."
    ),

    # --- Geography ---
    "SpotLatitude": (
        "GPS latitude coordinate of the spot. Often blank."
    ),

    "SpotLongitude": (
        "GPS longitude coordinate of the spot. Often blank."
    ),

    "SpotArea": (
        "Total area of the spot. "
        "Example: '0' (not recorded for this spot)"
    ),

    "SpotRadius": (
        "Geofence radius (in meters) used for field-location validation around this spot. Often blank."
    ),

    "SpotRefNo": (
        "Reference number for the spot. Often blank."
    ),

    # --- Classification ---
    "SpotTypeID": (
        "Internal reference ID to the spot's type. "
        "Example: '21'"
    ),

    "SpotTypeCode": (
        "Code for the spot's classification type. "
        "Example: 'MA'"
    ),

    "SpotTypeName": (
        "Classification or type of the spot. "
        "Example: 'Residential Unit','Commercial Shop','Parking Space','Medical Area'"
    ),

    # --- Wing ---
    "AssWingID": (
        "Internal reference ID to the wing this spot belongs to. Often blank."
    ),

    "AssWingCode": (
        "Code of the wing this spot belongs to. "
        "Example: 'NA' (not applicable/not assigned)"
    ),

    "AssWingName": (
        "Name of the wing this spot belongs to. "
        "Example: 'NA' (not applicable/not assigned)"
    ),

    "EmpGradeID": (
        "Internal reference ID to the employee grade this spot is restricted or allocated to. Often blank."
    ),

    # --- Parent Floor / Building / Locality ---
    "FloorID": (
        "Internal reference ID to the floor this spot belongs to. "
        "Example: '313'"
    ),

    "FloorCode": (
        "Code of the floor that contains this spot. "
        "Example: 'FL-09','GF'"
    ),

    "FloorName": (
        "Name of the floor that contains this spot. "
        "Example: 'Floor 9','Ground Floor'"
    ),

    "BuildingID": (
        "Internal reference ID to the building this spot belongs to. "
        "Example: '133'"
    ),

    "BuildingCode": (
        "Code of the building that contains this spot. "
        "Example: 'BLD-001','B1-SB'"
    ),

    "BuildingName": (
        "Name of the building that contains this spot. "
        "Example: 'Bhawan Tower','Building 1 SB'"
    ),

    "LocalityID": (
        "Internal reference ID to the locality this spot's building belongs to. "
        "Example: '13'"
    ),

    "LocalityCode": (
        "Code of the geographic locality where this spot resides. "
        "Example: 'LOC-01','DXB'"
    ),

    "LocalityName": (
        "Name of the geographic locality. "
        "Example: 'Ajman','Dubai'"
    ),

    "Remarks": (
        "Free-text remarks or observations about the spot. "
        "Example: 'Migrated','Reserved for VIP'"
    ),

    # --- Flags ---
    "IsActive": (
        "Boolean — true means the spot is active and operational. "
        "Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means the spot record is in a draft state. "
        "Example: 'true','false'"
    ),

    "IsOccupany": (
        "Boolean — true means the spot is currently occupied or leased. "
        "This is the real column spelling in the database (missing the 'c'). "
        "Example: 'true','false'"
    ),

    "IsParking": (
        "Boolean — true means this spot is specifically designated for parking. "
        "Example: 'true','false'"
    ),

    "IsAllocated": (
        "Boolean — true means the spot has been allocated to a specific user or asset. "
        "Example: 'true','false'"
    ),

    "IsNonContract": (
        "Boolean — true means the spot is excluded from standard service contracts. "
        "Example: 'true','false'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default spot for its floor. "
        "Example: 'true','false'"
    ),

    "DeleStat": (
        "Deletion status flag indicating whether the record has been marked as deleted. "
        "Example: 'true','false'"
    ),

    # --- Auditing ---
    "CreatedUserID": (
        "Identifier of the user who created the spot record. "
        "Example: '1'"
    ),

    "CreatedTtm": (
        "Timestamp indicating when the spot record was created in the system. "
        "Example: '2023-01-16 14:30:00','24-08-2026 13:53:33'"
    ),

    "UpdatedTtm": (
        "Timestamp indicating when the spot record was last updated. Null if never updated."
    ),
}
