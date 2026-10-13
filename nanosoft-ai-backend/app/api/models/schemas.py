from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel, Field, validator
from typing import Optional, List

# ==========================================
# ✅ REQUEST MODELS
# ==========================================

_SMART_PUNCTUATION_TRANSLATION = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u201A": "'",
    "\u201B": "'",
    "\u201C": '"',
    "\u201D": '"',
    "\u201E": '"',
    "\u201F": '"',
})


def _normalize_smart_punctuation(value):
    if isinstance(value, str):
        return value.translate(_SMART_PUNCTUATION_TRANSLATION)
    return value


class AssetRequest(BaseModel):
    """Request schema for assets endpoint"""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    asset_tag_no: Optional[str] = None
    asset_barcode: Optional[str] = None       # NEW
    equipment_name: Optional[str] = None      # NEW
    equipment_ref_no: Optional[str] = None    # NEW
    serial_no: Optional[str] = None
    status: Optional[str] = None
    condition: Optional[str] = None
    priority: Optional[str] = None
    asset_type: Optional[str] = None
    division: Optional[str] = None
    discipline: Optional[str] = None
    locality: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    spot_name: Optional[str] = None
    owner: Optional[str] = None
    make: Optional[str] = None
    model: Optional[str] = None
    service_area: Optional[str] = None
    trade_group: Optional[str] = None
    drawing_no: Optional[str] = None          # NEW
    remarks: Optional[str] = None             # NEW
    on_hold: Optional[bool] = None
    is_snagged: Optional[bool] = None
    is_scraped: Optional[bool] = None
    enable_ppm: Optional[bool] = None
    enable_bdm: Optional[bool] = None
    enable_bms: Optional[bool] = None         # NEW
    enable_dsm: Optional[bool] = None         # NEW
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class AssetWarrantyRequest(BaseModel):
    """Request schema for asset_warranty endpoint — every column on
    public."AssetWarranty" is filterable; we can't predict which one a user
    will ask about."""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    asset_warranty_idpk: Optional[int] = None
    asset_warranty_code: Optional[str] = None
    asset_tag_no: Optional[str] = None
    asset_barcode: Optional[str] = None
    equipment_name: Optional[str] = None
    equipment_ref_no: Optional[str] = None
    sub_component_name: Optional[str] = None
    purchase_date: Optional[str] = None
    expiry_date: Optional[str] = None
    no_of_yrs_warr: Optional[int] = None
    remaining_period: Optional[int] = None
    warranty_notes: Optional[str] = None
    remarks: Optional[str] = None
    asset_id: Optional[int] = None
    sub_component_id: Optional[int] = None
    created_user_id: Optional[int] = None
    is_warranty_status: Optional[bool] = None
    is_warranty_p1: Optional[bool] = None
    is_default: Optional[bool] = None
    is_draft: Optional[bool] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class AssetFrequencyRequest(BaseModel):
    """Request schema for asset_frequency endpoint — every column on
    public."AssetFrequency" is filterable; we can't predict which one a user
    will ask about."""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    asset_freq_idpk: Optional[int] = None
    asset_freq_code: Optional[str] = None
    asset_freq_narration: Optional[str] = None
    is_draft: Optional[bool] = None
    remarks: Optional[str] = None
    asset_id: Optional[int] = None
    fm_frequency_id: Optional[int] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
    created_user_id: Optional[int] = None
    equipment_name: Optional[str] = None
    equipment_ref_no: Optional[str] = None
    asset_barcode: Optional[str] = None
    asset_tag_no: Optional[str] = None
    fm_frequency_code: Optional[str] = None
    fm_frequency_name: Optional[str] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class AssetSparePartsRequest(BaseModel):
    """Request schema for asset_spare_parts endpoint — every column on
    public."AssetSpareParts" is filterable; we can't predict which one a user
    will ask about."""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    ass_spare_parts_idpk: Optional[int] = None
    ass_spare_parts_code: Optional[str] = None
    ass_material_code: Optional[str] = None
    ass_material_name: Optional[str] = None
    ass_qty: Optional[float] = None
    ass_split_qty: Optional[float] = None
    is_default: Optional[bool] = None
    is_draft: Optional[bool] = None
    remarks: Optional[str] = None
    asset_id: Optional[int] = None
    ass_spare_parts_group_id: Optional[int] = None
    material_id: Optional[int] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
    created_user_id: Optional[int] = None
    equipment_name: Optional[str] = None
    equipment_ref_no: Optional[str] = None
    asset_barcode: Optional[str] = None
    asset_tag_no: Optional[str] = None
    ass_spare_parts_group_code: Optional[str] = None
    spare_part_group_name: Optional[str] = None
    uom_name: Optional[str] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class ContractHierarchyRequest(BaseModel):
    """Request schema for contract_hierarchy endpoint — every column on
    public."ContractHierarchy" is filterable; we can't predict which one a user
    will ask about."""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    hierarchy_idpk: Optional[int] = None
    hier_code: Optional[str] = None
    hier_name: Optional[str] = None
    is_enable_value: Optional[bool] = None
    is_draft: Optional[bool] = None
    remarks: Optional[str] = None
    contract_id: Optional[int] = None
    locality_id: Optional[int] = None
    menu_id: Optional[int] = None
    division_id: Optional[int] = None
    building_id: Optional[int] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
    created_user_id: Optional[int] = None
    contract_code: Optional[str] = None
    contract_name: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
    import_ico_ref: Optional[str] = None
    menu_code: Optional[str] = None
    menu_display_name: Optional[str] = None
    menu_icon_font: Optional[str] = None
    menu_order: Optional[int] = None
    menu_ref: Optional[int] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class EmpDeploymentRequest(BaseModel):
    """Request schema for emp_deployment endpoint — every column on
    public."EmpDeployment" is filterable; we can't predict which one a user
    will ask about."""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    emp_deployment_details_idpk: Optional[int] = None
    emp_deployment_details_code: Optional[str] = None
    emp_dep_start_date: Optional[str] = None
    emp_dep_end_date: Optional[str] = None
    no_of_days: Optional[int] = None
    is_default: Optional[bool] = None
    is_ppm: Optional[bool] = None
    is_bdm: Optional[bool] = None
    emp_rate: Optional[float] = None
    is_draft: Optional[bool] = None
    remarks: Optional[str] = None
    contract_id: Optional[int] = None
    locality_id: Optional[int] = None
    employee_id: Optional[int] = None
    emp_deployment_typ_id: Optional[int] = None
    building_id: Optional[int] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
    created_user_id: Optional[int] = None
    contract_code: Optional[str] = None
    contract_name: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
    employee_code: Optional[str] = None
    first_name: Optional[str] = None
    emp_contact_no1: Optional[str] = None
    emp_email_official: Optional[str] = None
    emp_deploy_typ_code: Optional[str] = None
    emp_deploy_typ_name: Optional[str] = None
    building_code: Optional[str] = None
    building_name: Optional[str] = None
    locality_group_name: Optional[str] = None
    designation_name: Optional[str] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class SubComponentRequest(BaseModel):
    """Request schema for sub_component endpoint — every column on
    public."SubComponent" is filterable; we can't predict which one a user
    will ask about."""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    sub_component_idpk: Optional[int] = None
    sub_component_code: Optional[str] = None
    sub_tag_no: Optional[str] = None
    sub_component_name: Optional[str] = None
    sub_asset_bar_code: Optional[str] = None
    serial_no: Optional[str] = None
    tech_spech_name: Optional[str] = None
    is_enable_ppm: Optional[bool] = None
    is_enable_bdm: Optional[bool] = None
    is_enable_bms: Optional[bool] = None
    is_enable_dsm: Optional[bool] = None
    is_house_keeping: Optional[bool] = None
    barcode_stat: Optional[bool] = None
    asset_sub_serial_no: Optional[int] = None
    installed_date: Optional[str] = None
    sub_component_purchase_date: Optional[str] = None
    life_in_year: Optional[int] = None
    is_scraped: Optional[bool] = None
    scrap_date: Optional[str] = None
    scrap_value: Optional[str] = None
    longitude: Optional[str] = None
    latitude: Optional[str] = None
    is_snagged: Optional[bool] = None
    snagged_remarks: Optional[str] = None
    grn_no: Optional[int] = None
    order_key: Optional[int] = None
    is_draft: Optional[bool] = None
    bms_key: Optional[int] = None
    remarks: Optional[str] = None
    asset_id: Optional[int] = None
    locality_id: Optional[int] = None
    discipline_id: Optional[int] = None
    division_id: Optional[int] = None
    building_id: Optional[int] = None
    spot_id: Optional[int] = None
    floor_id: Optional[int] = None
    service_area_id: Optional[int] = None
    make_id: Optional[int] = None
    model_id: Optional[int] = None
    trade_group_id: Optional[int] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
    created_user_id: Optional[int] = None
    equipment_name: Optional[str] = None
    equipment_ref_no: Optional[str] = None
    asset_barcode: Optional[str] = None
    asset_tag_no: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
    discipline_code: Optional[str] = None
    discipline_name: Optional[str] = None
    division_code: Optional[str] = None
    division_name: Optional[str] = None
    building_code: Optional[str] = None
    building_name: Optional[str] = None
    spot_code: Optional[str] = None
    spot_name: Optional[str] = None
    floor_code: Optional[str] = None
    floor_name: Optional[str] = None
    service_area_code: Optional[str] = None
    service_area_name: Optional[str] = None
    make_code: Optional[str] = None
    make_name: Optional[str] = None
    model_code: Optional[str] = None
    model_name: Optional[str] = None
    trade_group_code: Optional[str] = None
    trade_group_name: Optional[str] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class PPMRequest(BaseModel):
    """Request schema for PPM (planned preventive maintenance) endpoint"""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    work_order: Optional[str] = None
    asset_tag_no: Optional[str] = None
    equipment_ref_no: Optional[str] = None    # NEW
    status: Optional[str] = None
    stage: Optional[str] = None
    frequency: Optional[str] = None
    division: Optional[str] = None
    discipline: Optional[str] = None
    locality: Optional[str] = None
    locality_code: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    spot_name: Optional[str] = None
    equipment: Optional[str] = None
    contract: Optional[str] = None
    tech: Optional[str] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    comp_from: Optional[str] = None
    comp_to: Optional[str] = None
    sla_min: Optional[int] = None
    sla_max: Optional[int] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class BDMRequest(BaseModel):
    """Request schema for BDM (breakdown maintenance / complaints) endpoint"""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    complaint_no: Optional[str] = None
    asset_tag_no: Optional[str] = None        # NEW
    asset_barcode: Optional[str] = None       # NEW
    client_wo_no: Optional[str] = None        # NEW
    status: Optional[str] = None
    priority: Optional[str] = None
    stage: Optional[str] = None
    complaint_type: Optional[str] = None
    complaint_header: Optional[str] = None    # NEW
    complaint_mode: Optional[str] = None
    complaint_nature: Optional[str] = None
    wo_type: Optional[str] = None
    service_type: Optional[str] = None
    division: Optional[str] = None
    discipline: Optional[str] = None
    locality: Optional[str] = None
    locality_code: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    spot_name: Optional[str] = None
    contract: Optional[str] = None
    complainer: Optional[str] = None
    register_by: Optional[str] = None         # NEW
    analysis_tech: Optional[str] = None
    execution_tech: Optional[str] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    completed_from: Optional[str] = None
    completed_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)

    @validator("*", pre=True)
    def normalize_text_fields(cls, value):
        return _normalize_smart_punctuation(value)
    
    
class FARequest(BaseModel):
    """Request schema for FA (Facility Audit / FacilityAudit table) endpoint"""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    complaint_no: Optional[str] = None        # maps to RMComplaintNo
    complaint_code: Optional[str] = None      # NEW — maps to RMCCMComplaintCode
    x_complaint_no: Optional[str] = None      # NEW — maps to RMXComplaintNo
    priority: Optional[str] = None
    stage: Optional[str] = None               # maps to RMStageName
    category: Optional[str] = None            # maps to RMCategoryName
    category_sub: Optional[str] = None        # maps to RMCategorySubName
    division: Optional[str] = None
    locality: Optional[str] = None
    locality_code: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    spot_name: Optional[str] = None
    contract: Optional[str] = None
    tech: Optional[str] = None                # maps to RMTechName
    frequency: Optional[str] = None
    request_desc: Optional[str] = None        # maps to RMRequestDetailsDesc
    is_withdraw: Optional[bool] = None        # maps to IsRMWithdraw
    is_rework: Optional[bool] = None          # maps to IsRMRework
    is_bms: Optional[bool] = None             # NEW — maps to IsRMBMS
    is_active: Optional[bool] = None
    is_draft: Optional[bool] = None           # NEW — maps to IsDraft
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    comp_from: Optional[str] = None           # maps to RMBDMWOCompletedDate
    comp_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)
 
 
class SBRequest(BaseModel):
    """Request schema for SB (Schedule Based / ScheduleBased table) endpoint"""
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    work_order: Optional[str] = None          # maps to SBCreWorkOrder
    stage: Optional[str] = None               # maps to PPMStageName
    frequency: Optional[str] = None
    service_type: Optional[str] = None        # NEW — maps to ServiceTypeName
    division: Optional[str] = None
    discipline: Optional[str] = None
    locality: Optional[str] = None
    locality_code: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    spot_name: Optional[str] = None
    contract: Optional[str] = None
    tech: Optional[str] = None                # maps to SBTechName
    is_withdraw: Optional[bool] = None        # NEW — maps to IsSBCreWithDraw
    is_reschedule: Optional[bool] = None      # NEW — maps to IsSbCreReschedule
    is_rework: Optional[bool] = None          # NEW — maps to IsSBCreRework
    is_active: Optional[bool] = None          # NEW — maps to IsActive
    is_draft: Optional[bool] = None           # NEW — maps to IsDraft
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    comp_from: Optional[str] = None           # maps to SBCreWoCompletedDate
    comp_to: Optional[str] = None
    sla_min: Optional[float] = None           # maps to SBCreSLAHours (numeric)
    sla_max: Optional[float] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class ContractRequest(BaseModel):
    """Request schema for contract_master endpoint"""
    contract_id: Optional[int] = None            # NEW — Exact ID match
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    contract_code: Optional[str] = None          # ContractCode
    contract_name: Optional[str] = None          # ContractName
    customer_name: Optional[str] = None          # CustomerName
    contract_type: Optional[str] = None          # ContractTypeName
    contract_categ: Optional[str] = None         # ContractCategName
    contract_group: Optional[str] = None         # ContractGroupName
    organisation: Optional[str] = None           # OrganisationName
    status: Optional[str] = None                 # ContStStatus
    status_type: Optional[str] = None            # ContStTypes
    tax_name: Optional[str] = None               # TaxName
    period: Optional[str] = None                 # Period
    payment_terms: Optional[str] = None          # ConPaymentTermsName
    is_active: Optional[bool] = None
    is_draft: Optional[bool] = None
    is_renewal: Optional[bool] = None
    is_extended: Optional[bool] = None
    is_terminate: Optional[bool] = None
    is_non_contract: Optional[bool] = None
    is_ppm: Optional[bool] = None
    is_bdm: Optional[bool] = None
    is_dsm: Optional[bool] = None
    is_incident: Optional[bool] = None
    is_case: Optional[bool] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None              
    date_to: Optional[str] = None              
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)


class EmployeeRequest(BaseModel):
    """Request schema for employee_master endpoint"""
    employee_id: Optional[int] = None            # NEW — Exact ID match
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    employee_code: Optional[str] = None          # EmployeeCode
    employee_name: Optional[str] = None          # EmployeeFullName
    first_name: Optional[str] = None             # FirstName
    last_name: Optional[str] = None              # LastName
    organisation: Optional[str] = None           # OrganisationName
    department: Optional[str] = None             # DepartmentName
    designation: Optional[str] = None            # DesignationName
    classification: Optional[str] = None         # ClassificationName
    branch: Optional[str] = None                 # Branch
    nature_of_work: Optional[str] = None         # NatureOfWorkName
    employee_type: Optional[str] = None          # EmployeeTypeName
    employment_type: Optional[str] = None        # EmploymentTypeName
    shift_name: Optional[str] = None             # ShiftName
    shift_code: Optional[str] = None             # ShiftCode
    gender: Optional[str] = None                 # EmpGenderName
    marital_status: Optional[str] = None         # MaritalStatus
    nationality: Optional[str] = None            # NationalityName
    country: Optional[str] = None                # CountryName
    employee_group: Optional[str] = None         # EmployeeGroupName
    emp_grade: Optional[str] = None              # EmpGradeName
    emp_title: Optional[str] = None              # EmpTitleName
    vehicle_no: Optional[str] = None             # VehicleNo
    is_active: Optional[bool] = None
    is_attendance_enable: Optional[bool] = None
    is_single_punch: Optional[bool] = None
    keyword: Optional[str] = None
    date_from: Optional[str] = None              
    date_to: Optional[str] = None            
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)
 
class BuildingRequest(BaseModel):
    user_name: Optional[str] = None
    user_id: Optional[int] = None
 
    building_id_pk: Optional[str] = None
    building_code: Optional[str] = None
    building_name: Optional[str] = None
    building_no: Optional[str] = None
    building_latitude: Optional[str] = None
    buliding_longitude: Optional[str] = None  # source-system typo, preserved intentionally
    permit_no: Optional[str] = None
    makani_no: Optional[str] = None
    bup_area: Optional[str] = None
    leaseable_area: Optional[str] = None
    field_radius: Optional[str] = None
    building_area: Optional[str] = None
    no_of_floors: Optional[str] = None
    no_of_spots: Optional[str] = None
    no_of_units: Optional[str] = None
    no_of_parkings: Optional[str] = None
    bui_plot_no: Optional[str] = None
 
    locality_id: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
 
    ass_building_type_id: Optional[str] = None
    ass_building_type_code: Optional[str] = None
    ass_building_type_name: Optional[str] = None
 
    fin_ledger_id: Optional[str] = None
    ledger_code: Optional[str] = None
    ledger_name: Optional[str] = None
 
    employee_id: Optional[str] = None
    employee_code: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    emp_contact_no1: Optional[str] = None
    emp_email_official: Optional[str] = None
 
    employee_id1: Optional[str] = None
    employee_code1: Optional[str] = None
    first_name1: Optional[str] = None
    last_name1: Optional[str] = None
    emp_contact_no11: Optional[str] = None
    emp_email_official1: Optional[str] = None
 
    created_user_id: Optional[str] = None
    created_ttm: Optional[str] = None
    updated_ttm: Optional[str] = None
 
    is_non_contract: Optional[bool] = None
    is_draft: Optional[bool] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
 
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
 
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None) 
 
# =======================================================================
# FLOOR
# =======================================================================
  
class FloorRequest(BaseModel):
    user_name: Optional[str] = None
    user_id: Optional[int] = None
 
    floor_id_pk: Optional[str] = None
    floor_code: Optional[str] = None
    floor_name: Optional[str] = None
    floor_area: Optional[str] = None
    floor_latitude: Optional[str] = None
    floor_longitude: Optional[str] = None
 
    locality_id: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
 
    building_id: Optional[str] = None
    building_code: Optional[str] = None
    building_name: Optional[str] = None
 
    created_user_id: Optional[str] = None
    created_ttm: Optional[str] = None
    updated_ttm: Optional[str] = None
 
    is_non_contract: Optional[bool] = None
    is_draft: Optional[bool] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
 
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
 
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default="COUNT")
 
  
class LocationRequest(BaseModel):
    user_name: Optional[str] = None
    user_id: Optional[int] = None
 
    locality_id_pk: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
    loc_address1: Optional[str] = None
    loc_address2: Optional[str] = None
    loc_address3: Optional[str] = None
    locality_latitude: Optional[str] = None
    locality_longitude: Optional[str] = None
    field_radius: Optional[str] = None
 
    locality_group_id: Optional[str] = None
    locality_group_code: Optional[str] = None
    locality_group_name: Optional[str] = None
 
    city_id: Optional[str] = None
    city_code: Optional[str] = None
    city_name: Optional[str] = None
 
    admin_locality_type_id: Optional[str] = None
    admin_locality_type_code: Optional[str] = None
    admin_locality_type_name: Optional[str] = None
 
    created_user_id: Optional[str] = None
    created_ttm: Optional[str] = None
    updated_ttm: Optional[str] = None
 
    is_portal_display: Optional[bool] = None
    is_non_contract: Optional[bool] = None
    is_default: Optional[bool] = None
    is_draft: Optional[bool] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
 
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
 
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default=None)
 
 
# =======================================================================
# SPOT
# ======================================================================= 
class SpotRequest(BaseModel):
    user_name: Optional[str] = None
    user_id: Optional[int] = None
 
    spot_id_pk: Optional[str] = None
    spot_code: Optional[str] = None
    spot_name: Optional[str] = None
    spot_no: Optional[str] = None
    spot_latitude: Optional[str] = None
    spot_longitude: Optional[str] = None
    spot_area: Optional[str] = None
    spot_radius: Optional[str] = None
    spot_ref_no: Optional[str] = None
 
    spot_type_id: Optional[str] = None
    spot_type_code: Optional[str] = None
    spot_type_name: Optional[str] = None
 
    locality_id: Optional[str] = None
    locality_code: Optional[str] = None
    locality_name: Optional[str] = None
 
    building_id: Optional[str] = None
    building_code: Optional[str] = None
    building_name: Optional[str] = None
 
    floor_id: Optional[str] = None
    floor_code: Optional[str] = None
    floor_name: Optional[str] = None
 
    ass_wing_id: Optional[str] = None
    ass_wing_code: Optional[str] = None
    ass_wing_name: Optional[str] = None
 
    emp_grade_id: Optional[str] = None
 
    created_user_id: Optional[str] = None
    created_ttm: Optional[str] = None
    updated_ttm: Optional[str] = None
 
    is_occupied: Optional[bool] = None  # maps to "IsOccupany" (source-system spelling)
    is_non_contract: Optional[bool] = None
    is_parking: Optional[bool] = None
    is_allocated: Optional[bool] = None
    is_default: Optional[bool] = None
    is_draft: Optional[bool] = None
    is_active: Optional[bool] = None
    dele_stat: Optional[bool] = None
 
    keyword: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: Optional[int] = None
    offset: int = Field(default=0, ge=0)
 
    is_aggregate: Optional[bool] = Field(default=False)
    group_by_columns: Optional[List[str]] = Field(default=None)
    aggregate_function: Optional[str] = Field(default="COUNT")