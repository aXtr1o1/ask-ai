"""
Retrieval Mappings — Metadata Column Name -> SP Parameter Name
"""

ASSETS_MAPPINGS: dict[str, str] = {
    "AssetTagNo":       "asset_tag_no",
    "AssetBarcode":     "asset_barcode",
    "EquipmentName":    "equipment_name",
    "EquipmentRefNo":   "equipment_ref_no",
    "SerialNo":         "serial_no",
    "StatusName":       "status",
    "ConditionName":    "condition",
    "PriorityName":     "priority",
    "AssetTypeName":    "asset_type",
    "DivisionName":     "division",
    "DisciplineName":   "discipline",
    "LocalityName":     "locality",
    "BuildingName":     "building",
    "FloorName":        "floor",
    "SpotName":         "spot_name",
    "MakeName":         "make",
    "ModelName":        "model",
    "Owner":            "owner",
    "ServiceAreaName":   "service_area",
    "TradeGroupName":    "trade_group",
    "DrawingNo":        "drawing_no",
    "Remarks":          "remarks",
    "Keyword":          "keyword",
    "date_from":        "date_from",
    "date_to":          "date_to",
}

ASSETS_BOOL_MAPPINGS: dict[str, str] = {
    "OnHold":           "on_hold",
    "IsSnagged":        "is_snagged",
    "IsScraped":        "is_scraped",
    "IsEnablePPM":      "enable_ppm",
    "IsEnableBDM":      "enable_bdm",
    "IsEnableBMS":      "enable_bms",
    "IsEnableDSM":      "enable_dsm",
}

ASSETS_NUMERIC_MAPPINGS: dict[str, str] = {}


PPM_MAPPINGS: dict[str, str] = {
    "WorkOrder":        "work_order",
    "AssetTagNo":       "asset_tag_no",
    "EquipmentRefNo":   "equipment_ref_no",
    "PPMStatus":        "status",
    "PPMStageName":     "stage",
    "FrequencyName":    "frequency",
    "DivisionName":     "division",
    "DisciplineName":   "discipline",
    "ContractName":     "contract",
    "EquipmentName":    "equipment",
    "LocalityName":     "locality",
    "LocalityCode":     "locality_code",
    "BuildingName":     "building",
    "FloorName":        "floor",
    "SpotName":         "spot_name",
    "PMTechName":       "tech",
    "Keyword":          "keyword",
    "date_from":        "date_from",
    "date_to":          "date_to",
    "WoCompletedDate":  "comp_from",
    "comp_to":          "comp_to",
}

PPM_BOOL_MAPPINGS: dict[str, str] = {}

PPM_NUMERIC_MAPPINGS: dict[str, str] = {
    "sla_min": "sla_min",
    "sla_max": "sla_max",
}


BDM_MAPPINGS: dict[str, str] = {
    "ComplaintNo":          "complaint_no",
    "AssetTagNo":           "asset_tag_no",
    "AssetBarcode":         "asset_barcode",
    "ClientWoNo":           "client_wo_no",
    "WoStatus":             "status",
    "PriorityName":         "priority",
    "StageName":            "stage",
    "ComplaintTypeName":    "complaint_type",
    "ComplaintHeaderName":  "complaint_header",
    "ComplaintModeName":    "complaint_mode",
    "ComplaintNatureName":  "complaint_nature",
    "WoTypeName":           "wo_type",
    "ServiceTypeName":      "service_type",
    "ContractName":         "contract",
    "AnalysisTechName":     "analysis_tech",
    "ExecutionTechName":    "execution_tech",
    "ComplainerName":       "complainer",
    "RegisterBy":           "register_by",
    "LocalityName":         "locality",
    "LocalityCode":         "locality_code",
    "BuildingName":         "building",
    "FloorName":            "floor",
    "SpotName":             "spot_name",
    "DivisionName":         "division",
    "DisciplineName":       "discipline",
    "Keyword":              "keyword",
    "date_from":            "date_from",
    "date_to":              "date_to",
    "BDMWOCompletedDate":   "completed_from",
    "completed_to":         "completed_to",
}

BDM_BOOL_MAPPINGS: dict[str, str] = {}
BDM_NUMERIC_MAPPINGS: dict[str, str] = {}


FA_MAPPINGS: dict[str, str] = {
    "RMComplaintNo":        "complaint_no",
    "RMCCMComplaintCode":   "complaint_code",
    "RMXComplaintNo":       "x_complaint_no",
    "PriorityName":         "priority",
    "RMStageName":          "stage",
    "RMCategoryName":       "category",
    "RMCategorySubName":    "category_sub",
    "DivisionName":         "division",
    "ContractName":         "contract",
    "FrequencyName":        "frequency",
    "RMRequestDetailsDesc": "request_desc",
    "RMTechName":           "tech",
    "LocalityName":         "locality",
    "LocalityCode":         "locality_code",
    "BuildingName":         "building",
    "FloorName":            "floor",
    "SpotName":             "spot_name",
    "Keyword":              "keyword",
    "date_from":            "date_from",
    "date_to":              "date_to",
    "RMBDMWOCompletedDate": "comp_from",
    "comp_to":              "comp_to",
}

FA_BOOL_MAPPINGS: dict[str, str] = {
    "IsRMWithdraw": "is_withdraw",
    "IsRMRework":   "is_rework",
    "IsRMBMS":      "is_bms",
    "IsActive":     "is_active",
    "IsDraft":      "is_draft",
}

FA_NUMERIC_MAPPINGS: dict[str, str] = {}


SB_MAPPINGS: dict[str, str] = {
    "SBCreMRNo":          "work_order",
    "PPMStageName":       "stage",
    "ServiceTypeName":   "service_type",
    "FrequencyName":     "frequency",
    "DivisionName":      "division",
    "DisciplineName":    "discipline",
    "ContractName":      "contract",
    "SBTechName":         "tech",
    "LocalityName":      "locality",
    "LocalityCode":      "locality_code",
    "BuildingName":      "building",
    "FloorName":         "floor",
    "SpotName":          "spot_name",
    "Keyword":           "keyword",
    "date_from":         "date_from",
    "date_to":           "date_to",
    "CompletedDateTime": "comp_from",
    "comp_to":           "comp_to",
}

SB_BOOL_MAPPINGS: dict[str, str] = {
    "IsSBCreWithDraw":   "is_withdraw",
    "IsSbCreReschedule": "is_reschedule",
    "IsSBCreRework":     "is_rework",
    "IsActive":          "is_active",
    "IsDraft":           "is_draft",
}

SB_NUMERIC_MAPPINGS: dict[str, str] = {
    "sla_min": "sla_min",
    "sla_max": "sla_max",
}


CONTRACT_MAPPINGS: dict[str, str] = {
    "ContractIDPK":         "contract_id",
    "ContractCode":         "contract_code",
    "ContractName":         "contract_name",
    "CustomerName":         "customer_name",
    "ContractTypeName":     "contract_type",
    "ContractCategName":    "contract_categ",
    "ContractGroupName":    "contract_group",
    "OrganisationName":     "organisation",
    "ContStStatus":         "status",
    "ContStTypes":          "status_type",
    "TaxName":              "tax_name",
    "Period":               "period",
    "ConPaymentTermsName":  "payment_terms",
    "Keyword":              "keyword",
    "date_from":            "date_from",
    "date_to":              "date_to",
}

CONTRACT_BOOL_MAPPINGS: dict[str, str] = {
    "IsActive":       "is_active",
    "IsDraft":        "is_draft",
    "IsRenewal":      "is_renewal",
    "IsExtended":     "is_extended",
    "IsTerminate":    "is_terminate",
    "IsNonContract":  "is_non_contract",
    "IsPPM":          "is_ppm",
    "IsBDM":          "is_bdm",
    "IsDSM":          "is_dsm",
    "IsIncident":     "is_incident",
    "IsCase":         "is_case",
}

CONTRACT_NUMERIC_MAPPINGS: dict[str, str] = {}


EMPLOYEE_MAPPINGS: dict[str, str] = {
    "EmployeeIDPK":       "employee_id",
    "EmployeeCode":       "employee_code",
    "EmployeeFullName":   "employee_name",
    "FirstName":          "first_name",
    "LastName":           "last_name",
    "OrganisationName":   "organisation",
    "DepartmentName":     "department",
    "DesignationName":    "designation",
    "ClassificationName": "classification",
    "Branch":             "branch",
    "NatureOfWorkName":   "nature_of_work",
    "EmployeeTypeName":   "employee_type",
    "EmploymentTypeName": "employment_type",
    "ShiftName":          "shift_name",
    "ShiftCode":          "shift_code",
    "EmpGenderName":      "gender",
    "MaritalStatus":      "marital_status",
    "NationalityName":    "nationality",
    "CountryName":        "country",
    "EmployeeGroupName":  "employee_group",
    "EmpGradeName":       "emp_grade",
    "EmpTitleName":       "emp_title",
    "VehicleNo":          "vehicle_no",
    "Keyword":            "keyword",
    "date_from":          "date_from",
    "date_to":            "date_to",
}

EMPLOYEE_BOOL_MAPPINGS: dict[str, str] = {
    "IsActive":             "is_active",
    "IsAttendanceEnable":   "is_attendance_enable",
    "IsSinglePunch":        "is_single_punch",
}

EMPLOYEE_NUMERIC_MAPPINGS: dict[str, str] = {}


LOCATION_MAPPINGS: dict[str, str] = {
    "LocalityIDPK":            "locality_id_pk",
    "LocalityCode":            "locality_code",
    "LocalityName":            "locality_name",
    "LocAddress1":             "loc_address1",
    "LocAddress2":             "loc_address2",
    "LocAddress3":             "loc_address3",
    "LocalityLatitude":        "locality_latitude",
    "LocalityLongitude":       "locality_longitude",
    "FieldRadius":             "field_radius",
    "LocalityGroupID":         "locality_group_id",
    "LocalityGroupCode":       "locality_group_code",
    "LocalityGroupName":       "locality_group_name",
    "CityID":                  "city_id",
    "CityCode":                "city_code",
    "CityName":                "city_name",
    "AdminLocalityTypeID":     "admin_locality_type_id",
    "AdminLocalityTypeCode":   "admin_locality_type_code",
    "AdminLocalityTypeName":   "admin_locality_type_name",
    "CreatedUserID":           "created_user_id",
    "CreatedTtm":              "created_ttm",
    "UpdatedTtm":              "updated_ttm",
    "Remarks":                 "keyword",
    "Keyword":                 "keyword",
    "date_from":               "date_from",
    "date_to":                 "date_to",
}

LOCATION_BOOL_MAPPINGS: dict[str, str] = {
    "IsActive":        "is_active",
    "IsDraft":         "is_draft",
    "IsPortalDisplay": "is_portal_display",
    "IsNonContract":   "is_non_contract",
    "IsDefault":       "is_default",
    "DeleStat":        "dele_stat",
}

LOCATION_NUMERIC_MAPPINGS: dict[str, str] = {}

BUILDING_MAPPINGS: dict[str, str] = {
    "BuildingIDPK":          "building_id_pk",
    "BuildingCode":          "building_code",
    "BuildingName":          "building_name",
    "BuildingNo":            "building_no",
    "BuildingLatitude":      "building_latitude",
    "BulidingLongitude":     "buliding_longitude",  # source-system typo, preserved intentionally
    "PermitNo":              "permit_no",
    "MakaniNo":              "makani_no",
    "BuiPlotNo":             "bui_plot_no",
    "BUPArea":               "bup_area",
    "LeaseableArea":         "leaseable_area",
    "FieldRadius":           "field_radius",
    "BuildingArea":          "building_area",
    "NoOfFloors":            "no_of_floors",
    "NoOfSpots":             "no_of_spots",
    "NoOfUnits":             "no_of_units",
    "NoOfParkings":          "no_of_parkings",
    "AssBuildingTypeID":     "ass_building_type_id",
    "AssBuildingTypeCode":   "ass_building_type_code",
    "AssBuildingTypeName":   "ass_building_type_name",
    "LocalityID":            "locality_id",
    "LocalityCode":          "locality_code",
    "LocalityName":          "locality_name",
    "FinLedgerID":           "fin_ledger_id",
    "LedgerCode":            "ledger_code",
    "LedgerName":            "ledger_name",
    "EmployeeID":            "employee_id",
    "EmployeeCode":          "employee_code",
    "FirstName":             "first_name",
    "LastName":              "last_name",
    "EmpContactNo1":         "emp_contact_no1",
    "EmpEmailOfficial":      "emp_email_official",
    "EmployeeID1":           "employee_id1",
    "EmployeeCode1":         "employee_code1",
    "FirstName1":            "first_name1",
    "LastName1":             "last_name1",
    "EmpContactNo11":        "emp_contact_no11",
    "EmpEmailOfficial1":     "emp_email_official1",
    "CreatedUserID":         "created_user_id",
    "CreatedTtm":            "created_ttm",
    "UpdatedTtm":            "updated_ttm",
    "Remarks":               "keyword",
    "Keyword":               "keyword",
    "date_from":             "date_from",
    "date_to":               "date_to",
}

BUILDING_BOOL_MAPPINGS: dict[str, str] = {
    "IsActive":        "is_active",
    "IsDraft":         "is_draft",
    "IsNonContract":   "is_non_contract",
    "IsDefault":       "is_default",
    "DeleStat":        "dele_stat",
}

BUILDING_NUMERIC_MAPPINGS: dict[str, str] = {}

FLOOR_MAPPINGS: dict[str, str] = {
    "FloorIDPK":     "floor_id_pk",
    "FloorCode":     "floor_code",
    "FloorName":     "floor_name",
    "FloorArea":     "floor_area",
    "FloorLatitude": "floor_latitude",
    "FloorLongitude":"floor_longitude",
    "BuildingID":    "building_id",
    "BuildingCode":  "building_code",
    "BuildingName":  "building_name",
    "LocalityID":    "locality_id",
    "LocalityCode":  "locality_code",
    "LocalityName":  "locality_name",
    "CreatedUserID": "created_user_id",
    "CreatedTtm":    "created_ttm",
    "UpdatedTtm":    "updated_ttm",
    "Remarks":       "keyword",
    "Keyword":       "keyword",
    "date_from":     "date_from",
    "date_to":       "date_to",
}

FLOOR_BOOL_MAPPINGS: dict[str, str] = {
    "IsActive":        "is_active",
    "IsDraft":         "is_draft",
    "IsNonContract":   "is_non_contract",
    "IsDefault":       "is_default",
    "DeleStat":        "dele_stat",
}

FLOOR_NUMERIC_MAPPINGS: dict[str, str] = {}

SPOT_MAPPINGS: dict[str, str] = {
    "SpotIDPK":      "spot_id_pk",
    "SpotCode":      "spot_code",
    "SpotName":      "spot_name",
    "SpotNo":        "spot_no",
    "SpotLatitude":  "spot_latitude",
    "SpotLongitude": "spot_longitude",
    "SpotArea":      "spot_area",
    "SpotRadius":    "spot_radius",
    "SpotRefNo":     "spot_ref_no",
    "SpotTypeID":    "spot_type_id",
    "SpotTypeCode":  "spot_type_code",
    "SpotTypeName":  "spot_type_name",
    "AssWingID":     "ass_wing_id",
    "AssWingCode":   "ass_wing_code",
    "AssWingName":   "ass_wing_name",
    "EmpGradeID":    "emp_grade_id",
    "FloorID":       "floor_id",
    "FloorCode":     "floor_code",
    "FloorName":     "floor_name",
    "BuildingID":    "building_id",
    "BuildingCode":  "building_code",
    "BuildingName":  "building_name",
    "LocalityID":    "locality_id",
    "LocalityCode":  "locality_code",
    "LocalityName":  "locality_name",
    "CreatedUserID": "created_user_id",
    "CreatedTtm":    "created_ttm",
    "UpdatedTtm":    "updated_ttm",
    "Remarks":       "keyword",
    "Keyword":       "keyword",
    "date_from":     "date_from",
    "date_to":       "date_to",
}

SPOT_BOOL_MAPPINGS: dict[str, str] = {
    "IsActive":      "is_active",
    "IsDraft":       "is_draft",
    "IsOccupany":    "is_occupied",  # real DB spelling — missing the 'c', not a typo to fix
    "IsParking":     "is_parking",
    "IsAllocated":   "is_allocated",
    "IsNonContract": "is_non_contract",
    "IsDefault":     "is_default",
    "DeleStat":      "dele_stat",
}

SPOT_NUMERIC_MAPPINGS: dict[str, str] = {}

ASSET_WARRANTY_MAPPINGS: dict[str, str] = {
    "AssetWarrantyCode": "asset_warranty_code",
    "AssetTagNo":        "asset_tag_no",
    "AssetBarcode":       "asset_barcode",
    "EquipmentName":      "equipment_name",
    "EquipmentRefNo":     "equipment_ref_no",
    "SubComponentName":   "sub_component_name",
    "PurchaseDate":       "purchase_date",
    "ExpiryDate":         "expiry_date",
    "WarrantyNotes":      "warranty_notes",
    "Remarks":            "remarks",
    "Keyword":            "keyword",
    "date_from":          "date_from",
    "date_to":            "date_to",
}

ASSET_WARRANTY_BOOL_MAPPINGS: dict[str, str] = {
    "IsWarrantyStatus": "is_warranty_status",
    "IsWarrantyP1":     "is_warranty_p1",
    "IsDefault":        "is_default",
    "IsDraft":          "is_draft",
    "IsActive":         "is_active",
    "DeleStat":         "dele_stat",
}

ASSET_WARRANTY_NUMERIC_MAPPINGS: dict[str, str] = {
    "AssetWarrantyIDPK":   "asset_warranty_idpk",
    "NoOfYrsWarr":         "no_of_yrs_warr",
    "RemainingPeriod":     "remaining_period",
    "AssetID":             "asset_id",
    "SubComponentID":      "sub_component_id",
    "CreatedUserID":       "created_user_id",
}

ASSET_FREQUENCY_MAPPINGS: dict[str, str] = {
    "AssetFreqCode": "asset_freq_code",
    "AssetFreqNarration": "asset_freq_narration",
    "Remarks": "remarks",
    "EquipmentName": "equipment_name",
    "EquipmentRefNo": "equipment_ref_no",
    "AssetBarcode": "asset_barcode",
    "AssetTagNo": "asset_tag_no",
    "FMFrequencyCode": "fm_frequency_code",
    "FMFrequencyName": "fm_frequency_name",
    "Keyword": "keyword",
    "date_from": "date_from",
    "date_to": "date_to",
}

ASSET_FREQUENCY_BOOL_MAPPINGS: dict[str, str] = {
    "IsDraft": "is_draft",
    "IsActive": "is_active",
    "DeleStat": "dele_stat",
}

ASSET_FREQUENCY_NUMERIC_MAPPINGS: dict[str, str] = {
    "AssetFreqIDPK": "asset_freq_idpk",
    "AssetID": "asset_id",
    "FMFrequencyID": "fm_frequency_id",
    "CreatedUserID": "created_user_id",
}


ASSET_SPARE_PARTS_MAPPINGS: dict[str, str] = {
    "AssSparePartsCode": "ass_spare_parts_code",
    "AssMaterialCode": "ass_material_code",
    "AssMaterialName": "ass_material_name",
    "Remarks": "remarks",
    "EquipmentName": "equipment_name",
    "EquipmentRefNo": "equipment_ref_no",
    "AssetBarcode": "asset_barcode",
    "AssetTagNo": "asset_tag_no",
    "AssSparePartsGroupCode": "ass_spare_parts_group_code",
    "SparePartGroupName": "spare_part_group_name",
    "UOMName": "uom_name",
    "Keyword": "keyword",
    "date_from": "date_from",
    "date_to": "date_to",
}

ASSET_SPARE_PARTS_BOOL_MAPPINGS: dict[str, str] = {
    "IsDefault": "is_default",
    "IsDraft": "is_draft",
    "IsActive": "is_active",
    "DeleStat": "dele_stat",
}

ASSET_SPARE_PARTS_NUMERIC_MAPPINGS: dict[str, str] = {
    "AssSparePartsIDPK": "ass_spare_parts_idpk",
    "AssQty": "ass_qty",
    "AssSplitQty": "ass_split_qty",
    "AssetID": "asset_id",
    "AssSparePartsGroupID": "ass_spare_parts_group_id",
    "MaterialID": "material_id",
    "CreatedUserID": "created_user_id",
}


CONTRACT_HIERARCHY_MAPPINGS: dict[str, str] = {
    "HierCode": "hier_code",
    "HierName": "hier_name",
    "Remarks": "remarks",
    "ContractCode": "contract_code",
    "ContractName": "contract_name",
    "LocalityCode": "locality_code",
    "LocalityName": "locality_name",
    "ImportIcoRef": "import_ico_ref",
    "MenuCode": "menu_code",
    "MenuDisplayName": "menu_display_name",
    "MenuIconFont": "menu_icon_font",
    "Keyword": "keyword",
    "date_from": "date_from",
    "date_to": "date_to",
}

CONTRACT_HIERARCHY_BOOL_MAPPINGS: dict[str, str] = {
    "IsEnableValue": "is_enable_value",
    "IsDraft": "is_draft",
    "IsActive": "is_active",
    "DeleStat": "dele_stat",
}

CONTRACT_HIERARCHY_NUMERIC_MAPPINGS: dict[str, str] = {
    "HierarchyIDPK": "hierarchy_idpk",
    "ContractID": "contract_id",
    "LocalityID": "locality_id",
    "MenuID": "menu_id",
    "DivisionID": "division_id",
    "BuildingID": "building_id",
    "CreatedUserID": "created_user_id",
    "MenuOrder": "menu_order",
    "MenuRef": "menu_ref",
}


EMP_DEPLOYMENT_MAPPINGS: dict[str, str] = {
    "EmpDeploymentDetailsCode": "emp_deployment_details_code",
    "EmpDepStartDate": "emp_dep_start_date",
    "EmpDepEndDate": "emp_dep_end_date",
    "Remarks": "remarks",
    "ContractCode": "contract_code",
    "ContractName": "contract_name",
    "LocalityCode": "locality_code",
    "LocalityName": "locality_name",
    "EmployeeCode": "employee_code",
    "FirstName": "first_name",
    "EmpContactNo1": "emp_contact_no1",
    "EmpEmailOfficial": "emp_email_official",
    "EmpDeployTypCode": "emp_deploy_typ_code",
    "EmpDeployTypName": "emp_deploy_typ_name",
    "BuildingCode": "building_code",
    "BuildingName": "building_name",
    "LocalityGroupName": "locality_group_name",
    "DesignationName": "designation_name",
    "Keyword": "keyword",
    "date_from": "date_from",
    "date_to": "date_to",
}

EMP_DEPLOYMENT_BOOL_MAPPINGS: dict[str, str] = {
    "IsDefault": "is_default",
    "IsPPM": "is_ppm",
    "IsBDM": "is_bdm",
    "IsDraft": "is_draft",
    "IsActive": "is_active",
    "DeleStat": "dele_stat",
}

EMP_DEPLOYMENT_NUMERIC_MAPPINGS: dict[str, str] = {
    "EmpDeploymentDetailsIDPK": "emp_deployment_details_idpk",
    "NoOfDays": "no_of_days",
    "EmpRate": "emp_rate",
    "ContractID": "contract_id",
    "LocalityID": "locality_id",
    "EmployeeID": "employee_id",
    "EmpDeploymentTypID": "emp_deployment_typ_id",
    "BuildingID": "building_id",
    "CreatedUserID": "created_user_id",
}

SUB_COMPONENT_MAPPINGS: dict[str, str] = {
    "SubComponentCode": "sub_component_code",
    "SubTagNo": "sub_tag_no",
    "SubComponentName": "sub_component_name",
    "SubAssetBarCode": "sub_asset_bar_code",
    "SerialNo": "serial_no",
    "TechSpechName": "tech_spech_name",
    "InstalledDate": "installed_date",
    "SubComponentPurchaseDate": "sub_component_purchase_date",
    "ScrapDate": "scrap_date",
    "ScrapValue": "scrap_value",
    "Longitude": "longitude",
    "Latitude": "latitude",
    "SnaggedRemarks": "snagged_remarks",
    "Remarks": "remarks",
    "EquipmentName": "equipment_name",
    "EquipmentRefNo": "equipment_ref_no",
    "AssetBarcode": "asset_barcode",
    "AssetTagNo": "asset_tag_no",
    "LocalityCode": "locality_code",
    "LocalityName": "locality_name",
    "DisciplineCode": "discipline_code",
    "DisciplineName": "discipline_name",
    "DivisionCode": "division_code",
    "DivisionName": "division_name",
    "BuildingCode": "building_code",
    "BuildingName": "building_name",
    "SpotCode": "spot_code",
    "SpotName": "spot_name",
    "FloorCode": "floor_code",
    "FloorName": "floor_name",
    "ServiceAreaCode": "service_area_code",
    "ServiceAreaName": "service_area_name",
    "MakeCode": "make_code",
    "MakeName": "make_name",
    "ModelCode": "model_code",
    "ModelName": "model_name",
    "TradeGroupCode": "trade_group_code",
    "TradeGroupName": "trade_group_name",
    "Keyword": "keyword",
    "date_from": "date_from",
    "date_to": "date_to",
}

SUB_COMPONENT_BOOL_MAPPINGS: dict[str, str] = {
    "IsEnablePPM": "is_enable_ppm",
    "IsEnableBDM": "is_enable_bdm",
    "IsEnableBMS": "is_enable_bms",
    "IsEnableDSM": "is_enable_dsm",
    "IsHouseKeeping": "is_house_keeping",
    "BarcodeStat": "barcode_stat",
    "IsScraped": "is_scraped",
    "IsSnagged": "is_snagged",
    "IsDraft": "is_draft",
    "IsActive": "is_active",
    "DeleStat": "dele_stat",
}

SUB_COMPONENT_NUMERIC_MAPPINGS: dict[str, str] = {
    "SubComponentIDPK": "sub_component_idpk",
    "AssetSubSerialNo": "asset_sub_serial_no",
    "LifeInYear": "life_in_year",
    "GRNNo": "grn_no",
    "OrderKey": "order_key",
    "BMSKey": "bms_key",
    "AssetID": "asset_id",
    "LocalityID": "locality_id",
    "DisciplineID": "discipline_id",
    "DivisionID": "division_id",
    "BuildingID": "building_id",
    "SpotID": "spot_id",
    "FloorID": "floor_id",
    "ServiceAreaID": "service_area_id",
    "MakeID": "make_id",
    "ModelID": "model_id",
    "TradeGroupID": "trade_group_id",
    "CreatedUserID": "created_user_id",
}


ALL_MAPPINGS: dict[str, tuple[dict, dict, dict]] = {
    "assets":    (ASSETS_MAPPINGS,    ASSETS_BOOL_MAPPINGS,    ASSETS_NUMERIC_MAPPINGS),
    "asset_warranty": (ASSET_WARRANTY_MAPPINGS, ASSET_WARRANTY_BOOL_MAPPINGS, ASSET_WARRANTY_NUMERIC_MAPPINGS),
    "bdm":       (BDM_MAPPINGS,       BDM_BOOL_MAPPINGS,       BDM_NUMERIC_MAPPINGS),
    "ppm":       (PPM_MAPPINGS,       PPM_BOOL_MAPPINGS,       PPM_NUMERIC_MAPPINGS),
    "fa":        (FA_MAPPINGS,        FA_BOOL_MAPPINGS,        FA_NUMERIC_MAPPINGS),
    "sb":        (SB_MAPPINGS,        SB_BOOL_MAPPINGS,        SB_NUMERIC_MAPPINGS),
    "contracts": (CONTRACT_MAPPINGS,  CONTRACT_BOOL_MAPPINGS,  CONTRACT_NUMERIC_MAPPINGS),
    "employees": (EMPLOYEE_MAPPINGS,  EMPLOYEE_BOOL_MAPPINGS,  EMPLOYEE_NUMERIC_MAPPINGS),
    "location":  (LOCATION_MAPPINGS,  LOCATION_BOOL_MAPPINGS,  LOCATION_NUMERIC_MAPPINGS),
    "building":  (BUILDING_MAPPINGS,  BUILDING_BOOL_MAPPINGS,  BUILDING_NUMERIC_MAPPINGS),
    "floor":     (FLOOR_MAPPINGS,     FLOOR_BOOL_MAPPINGS,     FLOOR_NUMERIC_MAPPINGS),
    "spot":      (SPOT_MAPPINGS,      SPOT_BOOL_MAPPINGS,      SPOT_NUMERIC_MAPPINGS),
    "asset_frequency": (ASSET_FREQUENCY_MAPPINGS, ASSET_FREQUENCY_BOOL_MAPPINGS, ASSET_FREQUENCY_NUMERIC_MAPPINGS),
    "asset_spare_parts": (ASSET_SPARE_PARTS_MAPPINGS, ASSET_SPARE_PARTS_BOOL_MAPPINGS, ASSET_SPARE_PARTS_NUMERIC_MAPPINGS),
    "contract_hierarchy": (CONTRACT_HIERARCHY_MAPPINGS, CONTRACT_HIERARCHY_BOOL_MAPPINGS, CONTRACT_HIERARCHY_NUMERIC_MAPPINGS),
    "emp_deployment": (EMP_DEPLOYMENT_MAPPINGS, EMP_DEPLOYMENT_BOOL_MAPPINGS, EMP_DEPLOYMENT_NUMERIC_MAPPINGS),
    "sub_component": (SUB_COMPONENT_MAPPINGS, SUB_COMPONENT_BOOL_MAPPINGS, SUB_COMPONENT_NUMERIC_MAPPINGS),
}
