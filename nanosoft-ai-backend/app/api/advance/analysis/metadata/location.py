"""
Analysis Metadata — location module

Locality Register.
Records represent geographic localities and regional configurations
registered in the facility management system.

Field names verified against the actual public.location table DDL and a
real sample record (2026-09).
"""

LOCATION_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "LocalityIDPK": (
        "Internal primary key for the locality record. "
        "Example: '50'"
    ),

    "LocalityCode": (
        "Unique code assigned to the locality for system reference. "
        "Example: 'LOC-01','DXB-02','SEC20'"
    ),

    "LocalityName": (
        "Full geographic name of the locality. "
        "Example: 'Ajman','Bur Dubai','Sector 20'"
    ),

    "LocAddress1": (
        "Primary address or street details of the locality. "
        "Example: 'Sheikh Zayed Road'"
    ),

    "LocAddress2": (
        "Secondary address or landmark details of the locality. "
        "Example: 'Near Metro Station'"
    ),

    "LocAddress3": (
        "Additional address line for the locality."
    ),

    # --- Geography ---
    "LocalityLatitude": (
        "GPS latitude coordinate of the locality."
    ),

    "LocalityLongitude": (
        "GPS longitude coordinate of the locality."
    ),

    "FieldRadius": (
        "Geofence radius (in meters) used for field-location validation around this locality. "
    ),

    # --- Grouping / Classification ---
    "LocalityGroupID": (
        "Internal reference ID to the locality group this locality belongs to. "
        "Example: '7'"
    ),

    "LocalityGroupCode": (
        "Code representing the broader group or region this locality belongs to. "
        "Example: 'GRP-NORTH','GRM'"
    ),

    "LocalityGroupName": (
        "Name of the geographic group or region. "
        "Example: 'Northern Emirates','Gurugram'"
    ),

    "CityID": (
        "Internal reference ID to the city this locality belongs to. "
        "Example: '9'"
    ),

    "CityCode": (
        "System code representing the city. "
        "Example: 'CTY-01','GRM'"
    ),

    "CityName": (
        "Name of the city where the locality resides. "
        "Example: 'Dubai','Abu Dhabi','Gurugram'"
    ),

    "AdminLocalityTypeID": (
        "Internal reference ID to the administrative classification of the locality."
    ),

    "AdminLocalityTypeCode": (
        "Code for the administrative classification of the locality."
    ),

    "AdminLocalityTypeName": (
        "Administrative classification or type of the locality. "
        "Example: 'Commercial Zone','Residential Area'"
    ),

    "Remarks": (
        "Free-text remarks or observations about the locality. "
        "Example: 'Newly added region','Requires survey'"
    ),

    # --- Flags ---
    "IsActive": (
        "Boolean — true means this locality is active and available for assignments. "
        "Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means the locality configuration is in draft state and pending approval. "
        "Example: 'true','false'"
    ),

    "IsPortalDisplay": (
        "Boolean — true means this locality is visible on the customer portal. "
        "Example: 'true','false'"
    ),

    "IsNonContract": (
        "Boolean — true means this locality is not bound by a standard service contract. "
        "Example: 'true','false'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default locality for the system. "
        "Example: 'true','false'"
    ),

    "DeleStat": (
        "Deletion status flag indicating whether the record has been marked as deleted. "
        "Example: 'true','false'"
    ),

    # --- Auditing ---
    "CreatedUserID": (
        "Identifier of the user who created the locality record. "
        "Example: '1'"
    ),

    "CreatedTtm": (
        "Timestamp indicating when the locality record was created in the system. "
        "Format: 'YYYY-MM-DD HH:MM:SS' when time is available; preserve the time. "
        "Example: '2023-01-15 10:30:00','2026-08-04'"
    ),

    "UpdatedTtm": (
        "Timestamp indicating when the locality record was last updated. Null if never updated."
    ),
}
