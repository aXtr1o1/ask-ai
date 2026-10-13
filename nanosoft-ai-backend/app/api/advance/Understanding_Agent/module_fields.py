"""
Understanding Agent — Module Fields Registry

Purpose:
    Provides a lightweight map of every FM module to its field names.
    NO descriptions, NO enum values — just the field names.

Why:
    The Understanding Agent only needs to know what fields exist per module
    so it can decide which modules are relevant to the user's query.
    Keeping this small avoids wasting tokens on schema descriptions that
    are only needed by the Analysis Agent.

Used by:
    prompt.py  →  injected into the Understanding Agent system prompt
"""

# =============================================================================
# MODULE_FIELDS
# Key   : module name (must match keys in analysis/metadata/)
# Value : list of field names that exist in that module
# =============================================================================
MODULE_FIELDS: dict[str, list[str]] = {

    # Physical Asset Register
    # Tracks every physical asset / equipment installed in the facility.
    "assets": [
        "AssetTagNo", "AssetBarcode", "EquipmentName", "EquipmentRefNo", "SerialNo",
        "StatusName", "ConditionName", "PriorityName",
        "LocalityName", "BuildingName", "FloorName", "SpotName",
        "Longitude", "Latitude",
        "AssetTypeName", "DivisionName", "DisciplineName",
        "MakeName", "ModelName", "Owner", "ServiceAreaName", "TradeGroupName",
        "DrawingNo", "Remarks",
        "OnHold", "IsSnagged", "IsScraped",
        "IsEnablePPM", "IsEnableBDM", "IsEnableBMS", "IsEnableDSM",
        "YearOfManuf", "LifeInYear",
        "PurDate", "PurValue",
        "InstalledDate", "ScrapDate", "ScrapValue",
    ],

    # Breakdown / Reactive Maintenance (Complaints)
    # Tracks reactive work orders raised when equipment fails or a user complains.
    "bdm": [
        "ComplaintNo", "AssetTagNo", "AssetBarcode", "ClientWoNo",
        "WoStatus", "PriorityName", "StageName",
        "ComplainedDateTime", "BDMWOCompletedDate",
        "LocalityName", "LocalityCode",
        "BuildingName", "FloorName", "SpotName",
        "ComplaintTypeName", "ComplaintHeaderName",
        "ComplaintModeName", "ComplaintNatureName",
        "WoTypeName", "ServiceTypeName",
        "DivisionName", "DisciplineName", "ContractName",
        "Description", "ComplainerName", "RegisterBy",
        "AnalysisTechName", "ExecutionTechName",
        "ResponseTAT", "ResolutionTAT",
        "SLACCMStartDateTime", "SLACCMEndDateTime",
        "SLABDMStartDateTime", "SLABDMEndDateTime",
        "AnalysisStartTime", "AnalysisEndTime",
        "ExecutionStartTime", "ExecutionEndTime",
        "StandByRemarks",
    ],

    # Planned Preventive Maintenance
    # Tracks scheduled routine maintenance tasks for registered assets.
    "ppm": [
        "WorkOrder", "AssetTagNo", "EquipmentRefNo",
        "PPMStatus", "PPMStageName", "FrequencyName",
        "WoDateTime", "WoCompletedDate",
        "LocalityName", "LocalityCode",
        "BuildingName", "FloorName", "SpotName",
        "EquipmentName",
        "DivisionName", "DisciplineName",
        "ContractName",
        "PMTechName", "PMTechStartDateTime", "PMTechEndDateTime",
        "PMTechRemarks", "LastStandByRemarks",
        "PPMPendingPeriod", "SLADuration",
    ],

    # Facility Audits & Remedial (Snags / Inspections)
    # Tracks audit tasks, inspections, and remedial snags from physical walkthroughs.
    "fa": [
        "RMCCMComplaintIDPK", "RMCCMComplaintCode", "RMComplaintNo",
        "RMComplainedDateTime", "RMBDMWOCompletedDate", "RMOverDueTime",
        "RMETADate", "RMRequestDetailsDesc", "RMTechnicalFindings",
        "RMMaintenanceRemarks", "RMDownloadStat", "RMTotalAmount",
        "RMMaintenanceHrs", "RMManPower", "RMManHours",
        "RMFlowSeqNo", "RMBDMStageDesc", "RMXComplaintNo",
        "RMXComplaintDate", "RMResponseTime", "RMResolutionTime",
        "IsRMBMS", "IsRMRework", "IsRMWithdraw",
        "IsRMTechManual", "IsRMCCMAnaliyseClosed", "IsDraft",
        "IsActive", "DeleStat", "ReworkRemarks",
        "RMWithdrawRemarks", "RMTechName", "RMTechRemarks",
        "RMTeStartDateTime", "RMTeEndDateTime",
        "BDMLongitude", "BDMLattitude",
        "LocalityCode", "LocalityName",
        "BuildingCode", "BuildingName",
        "FloorName", "SpotName",
        "ContractCode", "ContractName",
        "DivisionCode", "DivisionName",
        "RMStageSeqNo", "RMStageName",
        "FrequencyCode", "FrequencyName",
        "PriorityName", "RMCategoryName", "RMCategorySubName",
        "Remarks", "FilePath",
        "CreatedUserID", "CreatedTtm", "UpdatedTtm",
    ],

    # Schedule Booking (Housekeeping / Cleanliness Inspections)
    # Tracks pre-scheduled service bookings and cleanliness inspection tasks.
    "sb": [
        "SBCreMRNo", "SBCreWorkOrder", "SBCreWoDateTime",
        "SBCreGeneratedTtm", "SBCreActualDate", "SBCreWoCompletedDate",
        "SBCreParentCreationKey", "SBCreSLAHours", "SBCreMaintenanceHours",
        "IsSBCreWithDraw", "IsSbCreReschedule", "IsSBCreRework",
        "IsSBCreTechManual", "IsSBCreSupManual", "IsSBCreMaterial",
        "IsDraft", "IsActive", "DeleStat",
        "SBCreWithDrawRemarks", "SBCreRescheduleRemarks", "SBCreReworkRemarks",
        "SBTechName", "PMTechRemarks", "PMSBLastSBRemarks",
        "PMSBLastSBDateTime", "PMSBStaffAssignBy",
        "SBTechStartDateTime", "SBTechEndDateTime",
        "SBCrePPMLattitude", "SBCrePPMLongitude",
        "LocalityCode", "LocalityName",
        "BuildingName", "FloorName", "SpotName",
        "ContractCode", "ContractName",
        "DivisionCode", "DivisionName",
        "DisciplineCode", "DisciplineName",
        "PPMStageName", "StageSeqNo",
        "FrequencyCode", "FrequencyName",
        "ServiceTypCode", "ServiceTypeName",
        "SBCreChargeLedgerKey", "SBCreCostLedgerKey",
        "Remarks", "FilePath",
        "CreatedUserID", "CreatedTtm",
        
    ],

    # Maintenance Contracts Register
    # Tracks all maintenance contracts, service agreements, and sub-contracts.
    "contracts": [
        "ContractIDPK", "ContractCode", "ContractName",
        "CustomerName", "OrganisationName",
        "ContractTypeName", "ContractCategName", "ContractGroupName",
        "ContStStatus", "ContStTypes",
        "ContractDate", "StartDate", "EndDate", "AnnualReviewDate", "ExtendedDate",
        "ContractValue", "ConValueBeforVat", "VatAmount", "ExtendedValue", "TotalContractValue",
        "TaxName", "Period", "ConPaymentTermsName",
        "NoOfBilling", "NoofInvoice",
        "NoofEngineer", "NoofSupervisor", "NoofPrimary",
        "ShiftNoofPrimary", "ShiftNoofSecondary",
        "IsActive", "IsDraft", "IsRenewal", "IsExtended", "IsTerminate",
        "IsNonContract", "IsPPM", "IsBDM", "IsDSM", "IsIncident", "IsCase",
    ],

    # Employee / Workforce Register
    # Tracks every employee, technician, supervisor, and staff member in the system.
    "employees": [
        "EmployeeIDPK", "EmployeeCode", "EmployeeFullName", "FirstName", "LastName",
        "EmpGenderName", "MaritalStatus", "NationalityName", "CountryName",
        "EmpDateofBirth", "EmpDateOfJoin", "ProbationPeriod", "DateofConfirmation", "LeftJobOnDate",
        "CreatedTtm",
        "OrganisationName", "DepartmentName", "DesignationName", "ClassificationName",
        "Branch", "NatureOfWorkName", "EmployeeTypeName", "EmploymentTypeName",
        "ShiftName", "ShiftCode",
        "EmployeeGroupName", "EmpGradeName", "EmpTitleName",
        "Color", "VehicleNo",
        "WorkHours", "WrkPerDay",
        "IsActive", "IsAttendanceEnable", "IsSinglePunch",
        "Remarks",
    ],

    # Location / Locality
    # Tracks location data and locality regions
    "location": [
        "LocalityIDPK", "LocalityCode", "LocalityName",
        "LocAddress1", "LocAddress2", "LocAddress3",
        "LocalityLatitude", "LocalityLongitude", "FieldRadius",
        "LocalityGroupID", "LocalityGroupCode", "LocalityGroupName",
        "CityID", "CityCode", "CityName",
        "AdminLocalityTypeID", "AdminLocalityTypeCode", "AdminLocalityTypeName",
        "IsActive", "IsDraft", "IsPortalDisplay", "IsNonContract", "IsDefault",
        "DeleStat", "Remarks", "CreatedUserID", "CreatedTtm", "UpdatedTtm",
    ],

    # Building
    # Tracks building master data associated with a locality
    "building": [
        "BuildingIDPK", "BuildingCode", "BuildingName", "BuildingNo",
        "BuildingLatitude", "BulidingLongitude",
        "PermitNo", "MakaniNo", "BuiPlotNo",
        "BUPArea", "LeaseableArea", "FieldRadius", "BuildingArea",
        "NoOfFloors", "NoOfSpots", "NoOfUnits", "NoOfParkings",
        "AssBuildingTypeID", "AssBuildingTypeCode", "AssBuildingTypeName",
        "LocalityID", "LocalityCode", "LocalityName",
        "FinLedgerID", "LedgerCode", "LedgerName",
        "EmployeeID", "EmployeeCode", "FirstName", "LastName",
        "EmpContactNo1", "EmpEmailOfficial",
        "EmployeeID1", "EmployeeCode1", "FirstName1", "LastName1",
        "EmpContactNo11", "EmpEmailOfficial1",
        "IsActive", "IsDraft", "IsNonContract", "IsDefault", "DeleStat",
        "Remarks", "CreatedUserID", "CreatedTtm", "UpdatedTtm",
    ],

    # Floor
    # Tracks floor master data within buildings
    "floor": [
        "FloorIDPK", "FloorCode", "FloorName", "FloorArea",
        "FloorLatitude", "FloorLongitude",
        "BuildingID", "BuildingCode", "BuildingName",
        "LocalityID", "LocalityCode", "LocalityName",
        "IsActive", "IsDraft", "IsNonContract", "IsDefault", "DeleStat",
        "Remarks", "CreatedUserID", "CreatedTtm", "UpdatedTtm",
    ],

    # Asset Warranty
    # Tracks warranty coverage, period, and status for assets and sub-components.
    "asset_warranty": [
        "AssetWarrantyIDPK", "AssetWarrantyCode", "AssetTagNo", "AssetBarcode",
        "EquipmentName", "EquipmentRefNo", "SubComponentName",
        "PurchaseDate", "ExpiryDate", "NoOfYrsWarr", "RemainingPeriod",
        "WarrantyNotes", "AssetID", "SubComponentID", "CreatedUserID",
        "IsWarrantyStatus", "IsWarrantyP1", "IsDefault",
        "IsDraft", "IsActive", "DeleStat",
        "Remarks",
    ],

    # Spot
    # Tracks individual spaces/spots within floors
    "spot": [
        "SpotIDPK", "SpotCode", "SpotName", "SpotNo",
        "SpotLatitude", "SpotLongitude", "SpotArea", "SpotRadius", "SpotRefNo",
        "SpotTypeID", "SpotTypeCode", "SpotTypeName",
        "AssWingID", "AssWingCode", "AssWingName", "EmpGradeID",
        "FloorID", "FloorCode", "FloorName",
        "BuildingID", "BuildingCode", "BuildingName",
        "LocalityID", "LocalityCode", "LocalityName",
        "IsActive", "IsDraft", "IsOccupany", "IsParking", "IsAllocated",
        "IsNonContract", "IsDefault", "DeleStat",
        "Remarks", "CreatedUserID", "CreatedTtm", "UpdatedTtm",
    ],

    # Asset Frequency
    # Tracks which maintenance frequency schedule applies to which asset.
    "asset_frequency": [
        "AssetFreqIDPK", "AssetFreqCode", "AssetFreqNarration", "IsDraft",
        "Remarks", "AssetID", "FMFrequencyID", "IsActive",
        "DeleStat", "CreatedUserID", "EquipmentName", "EquipmentRefNo",
        "AssetBarcode", "AssetTagNo", "FMFrequencyCode", "FMFrequencyName",
    ],

    # Asset Spare Parts
    # Tracks spare parts/materials associated with an asset, with quantities and grouping.
    "asset_spare_parts": [
        "AssSparePartsIDPK", "AssSparePartsCode", "AssMaterialCode", "AssMaterialName",
        "AssQty", "AssSplitQty", "IsDefault", "IsDraft",
        "Remarks", "AssetID", "AssSparePartsGroupID", "MaterialID",
        "IsActive", "DeleStat", "CreatedUserID", "EquipmentName",
        "EquipmentRefNo", "AssetBarcode", "AssetTagNo", "AssSparePartsGroupCode",
        "SparePartGroupName", "UOMName",
    ],

    # Contract Hierarchy
    # Tracks the menu/hierarchy structure linking a contract to localities, divisions, and buildings.
    "contract_hierarchy": [
        "HierarchyIDPK", "HierCode", "HierName", "IsEnableValue",
        "IsDraft", "Remarks", "ContractID", "LocalityID",
        "MenuID", "DivisionID", "BuildingID", "IsActive",
        "DeleStat", "CreatedUserID", "ContractCode", "ContractName",
        "LocalityCode", "LocalityName", "ImportIcoRef", "MenuCode",
        "MenuDisplayName", "MenuIconFont", "MenuOrder", "MenuRef",
    ],

    # Employee Deployment
    # Tracks which employee is deployed to which contract/locality/building, for what duration and rate.
    "emp_deployment": [
        "EmpDeploymentDetailsIDPK", "EmpDeploymentDetailsCode", "EmpDepStartDate", "EmpDepEndDate",
        "NoOfDays", "IsDefault", "IsPPM", "IsBDM",
        "EmpRate", "IsDraft", "Remarks", "ContractID",
        "LocalityID", "EmployeeID", "EmpDeploymentTypID", "BuildingID",
        "IsActive", "DeleStat", "CreatedUserID", "ContractCode",
        "ContractName", "LocalityCode", "LocalityName", "EmployeeCode",
        "FirstName", "EmpContactNo1", "EmpEmailOfficial", "EmpDeployTypCode",
        "EmpDeployTypName", "BuildingCode", "BuildingName", "LocalityGroupName",
        "DesignationName",
    ],

    # Sub Component
    # Tracks sub-components/parts attached to a parent asset, with their own lifecycle
    # (install/purchase/scrap dates, life-in-years), location breakdown, and classification.
    "sub_component": [
        "SubComponentIDPK", "SubComponentCode", "SubTagNo", "SubComponentName",
        "SubAssetBarCode", "SerialNo", "TechSpechName",
        "IsEnablePPM", "IsEnableBDM", "IsEnableBMS", "IsEnableDSM",
        "IsHouseKeeping", "BarcodeStat",
        "AssetSubSerialNo", "InstalledDate", "SubComponentPurchaseDate",
        "LifeInYear", "IsScraped", "ScrapDate", "ScrapValue",
        "Longitude", "Latitude", "IsSnagged", "SnaggedRemarks",
        "GRNNo", "OrderKey", "IsDraft", "BMSKey", "Remarks",
        "AssetID", "LocalityID", "DisciplineID", "DivisionID", "BuildingID",
        "SpotID", "FloorID", "ServiceAreaID", "MakeID", "ModelID", "TradeGroupID",
        "IsActive", "DeleStat", "CreatedUserID",
        "EquipmentName", "EquipmentRefNo", "AssetBarcode", "AssetTagNo",
        "LocalityCode", "LocalityName", "DisciplineCode", "DisciplineName",
        "DivisionCode", "DivisionName", "BuildingCode", "BuildingName",
        "SpotCode", "SpotName", "FloorCode", "FloorName",
        "ServiceAreaCode", "ServiceAreaName", "MakeCode", "MakeName",
        "ModelCode", "ModelName", "TradeGroupCode", "TradeGroupName",
    ],
}