"""
Analysis Metadata — building module

Building Register.
Records represent physical building structures tied to a specific locality.

Field names verified against the actual public.building table DDL and a
real sample record (2026-09).
"""

BUILDING_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "BuildingIDPK": (
        "Internal primary key for the building record. "
        "Example: '132'"
    ),

    "BuildingCode": (
        "Unique system code assigned to the building. "
        "Example: 'BLD-001','B1-HK','TWR-A'"
    ),

    "BuildingName": (
        "Full name or title of the building. "
        "Example: 'Bhawan Tower','Building 1 - HK','Crystal Plaza'"
    ),

    "BuildingNo": (
        "Building number as registered. Often blank."
    ),

    # --- Geography ---
    "BuildingLatitude": (
        "GPS latitude coordinate of the building. Often blank."
    ),

    "BulidingLongitude": (
        "GPS longitude coordinate of the building. Source-system spelling — "
        "this is not a typo to correct, it is the actual column name. Often blank."
    ),

    "FieldRadius": (
        "Geofence radius (in meters) used for field-location validation around this building. "
        "Often 0 or blank."
    ),

    # --- Registration / Compliance ---
    "PermitNo": (
        "Government or municipal permit number for the building. Often blank."
    ),

    "MakaniNo": (
        "Makani address number (Dubai's official geographic addressing system) "
        "for the building. Often blank."
    ),

    "BuiPlotNo": (
        "Plot number the building is constructed on. Often blank."
    ),

    # --- Area / Capacity Metrics ---
    "BUPArea": (
        "Built-up area of the building. Often blank."
    ),

    "LeaseableArea": (
        "Total leaseable area of the building. Often blank."
    ),

    "BuildingArea": (
        "Total area of the building. "
        "Example: '0' (not recorded for this building)"
    ),

    "NoOfFloors": (
        "Number of floors registered for this building. "
        "Example: '8'"
    ),

    "NoOfSpots": (
        "Number of spots registered for this building. "
        "Example: '282'"
    ),

    "NoOfUnits": (
        "Number of units registered for this building. "
        "Example: '0' (not recorded for this building)"
    ),

    "NoOfParkings": (
        "Number of parking spaces registered for this building. Often blank."
    ),

    # --- Classification ---
    "AssBuildingTypeID": (
        "Internal reference ID to the building's classification type. Often blank."
    ),

    "AssBuildingTypeCode": (
        "Code for the building's classification type. Often blank."
    ),

    "AssBuildingTypeName": (
        "Classification or architectural type of the building. "
        "Example: 'High-Rise Residential','Commercial Mall'. Often blank."
    ),

    # --- Parent Locality ---
    "LocalityID": (
        "Internal reference ID to the locality this building belongs to. "
        "Example: '13'"
    ),

    "LocalityCode": (
        "Code of the locality where this building is geographically situated. "
        "Example: 'LOC-01','DXB'"
    ),

    "LocalityName": (
        "Name of the locality where this building is geographically situated. "
        "Example: 'Ajman','Bur Dubai','Dubai'"
    ),

    # --- Ledger ---
    "FinLedgerID": (
        "Internal reference ID to the financial ledger linked to this building. Often blank."
    ),

    "LedgerCode": (
        "Code of the financial ledger linked to this building. Often blank."
    ),

    "LedgerName": (
        "Name of the financial ledger linked to this building. Often blank."
    ),

    # --- Assigned Employee (primary contact) ---
    "EmployeeID": (
        "Internal reference ID to the primary employee assigned to this building. Often blank."
    ),

    "EmployeeCode": (
        "Employee code of the primary employee assigned to this building. Often blank."
    ),

    "FirstName": (
        "First name of the primary employee assigned to this building. Often blank."
    ),

    "LastName": (
        "Last name of the primary employee assigned to this building. Often blank."
    ),

    "EmpContactNo1": (
        "Contact number of the primary employee assigned to this building. Often blank."
    ),

    "EmpEmailOfficial": (
        "Official email of the primary employee assigned to this building. Often blank."
    ),

    # --- Assigned Employee (secondary contact) ---
    "EmployeeID1": (
        "Internal reference ID to the secondary employee assigned to this building. Often blank."
    ),

    "EmployeeCode1": (
        "Employee code of the secondary employee assigned to this building. Often blank."
    ),

    "FirstName1": (
        "First name of the secondary employee assigned to this building. Often blank."
    ),

    "LastName1": (
        "Last name of the secondary employee assigned to this building. Often blank."
    ),

    "EmpContactNo11": (
        "Contact number of the secondary employee assigned to this building. Often blank."
    ),

    "EmpEmailOfficial1": (
        "Official email of the secondary employee assigned to this building. Often blank."
    ),

    "Remarks": (
        "Free-text remarks or observations about the building. "
        "Example: 'Migrated','Under renovation'"
    ),

    # --- Flags ---
    "IsActive": (
        "Boolean — true means the building is active and operational in the system. "
        "Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true means the building record is in a draft state. "
        "Example: 'true','false'"
    ),

    "IsNonContract": (
        "Boolean — true means the building is excluded from standard service contracts. "
        "Example: 'true','false'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default building for its locality. "
        "Example: 'true','false'"
    ),

    "DeleStat": (
        "Deletion status flag indicating whether the record has been marked as deleted. "
        "Example: 'true','false'"
    ),

    # --- Auditing ---
    "CreatedUserID": (
        "Identifier of the user who created the building record. "
        "Example: '1'"
    ),

    "CreatedTtm": (
        "Timestamp indicating when the building record was created in the system. "
        "Example: '2023-01-15 11:45:00','22-08-2026 10:53:12'"
    ),

    "UpdatedTtm": (
        "Timestamp indicating when the building record was last updated. Null if never updated."
    ),
}
