"""
Analysis Metadata — floor module

Floor Register.
Records represent floors or levels within a specific building.

Field names verified against the actual public.floor table DDL and a
real sample record (2026-09).
"""

FLOOR_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "FloorIDPK": (
        "Internal primary key for the floor record. "
        "Example: '314'"
    ),

    "FloorCode": (
        "Unique system code assigned to the floor. "
        "Example: 'FL-001','B1','RF'"
    ),

    "FloorName": (
        "Name or description of the floor level. "
        "Example: 'Ground Floor','Basement 1','Rooftop','Level 4'"
    ),

    # --- Geography ---
    "FloorArea": (
        "Total area of the floor. "
        "Example: '0' (not recorded for this floor)"
    ),

    "FloorLatitude": (
        "GPS latitude coordinate of the floor. Often blank."
    ),

    "FloorLongitude": (
        "GPS longitude coordinate of the floor. Often blank."
    ),

    # --- Parent Building / Locality ---
    "BuildingID": (
        "Internal reference ID to the building this floor belongs to. "
        "Example: '133'"
    ),

    "BuildingCode": (
        "Code of the building that contains this floor. "
        "Example: 'BLD-001','B1-SB'"
    ),

    "BuildingName": (
        "Name of the building that contains this floor. "
        "Example: 'Bhawan Tower','Building 1 SB'"
    ),

    "LocalityID": (
        "Internal reference ID to the locality this floor's building belongs to. "
        "Example: '13'"
    ),

    "LocalityCode": (
        "Code of the geographic locality where this floor's building resides. "
        "Example: 'LOC-01','DXB'"
    ),

    "LocalityName": (
        "Name of the geographic locality. "
        "Example: 'Ajman','Dubai'"
    ),

    "Remarks": (
        "Free-text remarks or observations about the floor. "
        "Example: 'Migrated','Restricted access'"
    ),

    # --- Flags ---
    "IsActive": (
        "Boolean — true means the floor is active and operational. "
        "Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means the floor record is currently in a draft state. "
        "Example: 'true','false'"
    ),

    "IsNonContract": (
        "Boolean — true means the floor is excluded from standard service contracts. "
        "Example: 'true','false'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default floor for its building. "
        "Example: 'true','false'"
    ),

    "DeleStat": (
        "Deletion status flag indicating whether the record has been marked as deleted. "
        "Example: 'true','false'"
    ),

    # --- Auditing ---
    "CreatedUserID": (
        "Identifier of the user who created the floor record. "
        "Example: '1'"
    ),

    "CreatedTtm": (
        "Timestamp indicating when the floor record was created in the system. "
        "Example: '2023-01-16 09:20:00','24-08-2026'"
    ),

    "UpdatedTtm": (
        "Timestamp indicating when the floor record was last updated. Null if never updated."
    ),
}
