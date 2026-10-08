"""
Analysis Metadata — fa module

Facility Audits & Remedial.
Records represent structured audit tasks, facility inspections,
remedial snags, and quality assurance checks.

Field names verified against actual SP response data.
Note: FA records contain many internal DB keys — only operational fields listed here.
"""

FA_SCHEMA: dict[str, str] = {

    # --- Identifiers ---
    "RMComplaintNo": (
        "Unique audit / remedial complaint number. Primary reference ID. "
        "Example: '63','124'"
    ),

    # --- Classification ---
    "RMStageName": (
    "Current lifecycle stage of the audit workflow, not its category."
    ),

    "PriorityName": (
        "Priority level of the audit task. "
    ),

    "FrequencyName": (
        "How often this audit recurs. "
    ),

 "RMCategoryName": (
    "Checklist or template used for the audit — select only when a specific "
    "checklist type is named in the query."
),

    "RMCategorySubName": (
        "Specific audit checklist item within the category. "
        "Example: 'RODENT ACTIVITY','FLOOR CLEANLINESS'"
    ),

    "RMRequestDetailsDesc": (
        "Description of the audit or remedial task. "
        "Example: 'Pest Control','Monthly Housekeeping Audit'"
    ),

    "DivisionName": (
        "Service division responsible for the audit. "
        "Example: 'Housekeeping','Electrical System'"
    ),

    "ContractName": (
        "Maintenance contract under which this audit falls. "
        "Example: 'Facility Management Residential Area','Annual Maintenance Contract'"
    ),

    "LocalityCode": (
        "Short locality code. "
        "Example: 'DM','RUW'"
    ),

    # --- Personnel ---
    "RMTechName": (
        "Technician assigned to execute the audit. Null if not yet assigned. "
        "Example: 'Mohamed Ali','Ramesh Kumar'"
    ),

    "RMTechRemarks": (
        "Remarks entered by the technician after completing the task. "
        "Example: 'Audit completed successfully','Defects rectified'"
    ),

    "RMMaintenanceRemarks": (
        "Maintenance remarks recorded during or after the task. "
        "Example: 'Scheduled for follow-up','Maintenance completed'"
    ),

    "RMTechnicalFindings": (
    "Free-text technician notes from the audit. Null if not yet recorded. "
    "Not exact-match filterable — treat as text-search only. "
    "Example: 'Water leakage observed'."
    ),
    "ReworkRemarks": (
        "Remarks entered if the task was marked for rework. "
        "Example: 'Cleaning not satisfactory','Reinspection required'"
    ),

    # --- Location ---
    "LocalityName": (
        "Geographic locality. "
        "Example: 'Doha','Ruwi'"
    ),

    "BuildingName": (
        "Building being audited. "
        "Example: 'Building 1 - Residential High Rise','Reef Mall'"
    ),

    "FloorName": (
        "Floor within the building. "
        "Example: 'Floor 1','Ground Floor'"
    ),

    "SpotName": (
        "Specific spot being audited. "
        "Example: 'Garbage Room','Common Area'"
    ),

    # --- Timestamps ---
    "RMComplainedDateTime": (
        "Date and time the audit task was created. Format: 'YYYY-MM-DD HH:MM:SS'; preserve the time. "
        "Example: '2026-07-15 09:30:15','2026-07-18 14:45:00'"
    ),

    "RMTeStartDateTime": (
        "Date and time the technician started the audit work. Null if not started. "
        "Example: '2026-07-15 10:00:00','2026-07-18 15:00:00'"
    ),

    "RMTeEndDateTime": (
        "Date and time the technician completed the audit. Null if not done. "
        "Example: '2026-07-15 11:30:00','2026-07-18 16:20:00'"
    ),

    "RMBDMWOCompletedDate": (
    "Date and time the linked BDM work order was closed, format YYYY-MM-DD HH:MM:SS. "
    "Null if still open. Example: '2026-07-15 12:00:00'."
    ),

    "RMXComplaintDate": (
        "Date and time of the original complaint or request associated with this audit record. "
        "Format: 'YYYY-MM-DD HH:MM:SS'; preserve the time. "
        "Example: '2026-07-14 18:30:00','2026-07-17 08:45:00'"
    ),

    # --- Metrics ---
    "RMMaintenanceHrs": (
        "Planned maintenance duration for the audit task. "
        "Example: '1','2'"
    ),

    "RMManPower": (
        "Number of personnel allocated for this audit task. "
        "Example: '2','4'"
    ),

    "RMManHours": (
        "Total man-hours allocated for this audit task. "
        "Example: '8','16'"
    ),

    "RMTotalAmount": (
        "Total cost amount for this audit or remedial task. "
        "Example: '1500.00','3250.50'"
    ),

    # --- Flags ---
    "IsRMRework": (
        "Boolean — true if this task has been marked for rework. "
        "Example: 'true','false'"
    ),

    "IsRMWithdraw": (
        "Boolean — true if this task has been withdrawn. "
        "Example: 'true','false'"
    ),
    "RMCCMComplaintIDPK": (
        "Internal primary identifier for the RM complaint in the CCM system. "
        "Example: '1001','2058'"
    ),

    "RMCCMComplaintCode": (
        "Internal complaint code generated by the CCM system. "
        "Example: 'RM-000123','RM-000456'"
    ),

    "RMOverDueTime": (
        "Amount of time the audit or remedial task exceeded its scheduled deadline. "
        "Example: '02:30:00','01:15:00'"
    ),

    "RMETADate": (
        "Estimated completion date and time for the audit task. "
        "Example: '2026-07-20 17:00:00','2026-07-25 18:30:00'"
    ),

    "RMDownloadStat": (
        "Status indicating whether this audit record has been downloaded or synchronized. "
        "Example: 'Downloaded','Pending'"
    ),

    "RMFlowSeqNo": (
        "Workflow sequence number representing the current processing step. "
        "Example: '1','5'"
    ),

    "RMBDMStageDesc": (
        "Detailed description of the current workflow stage or status. "
        "Example: 'Facility Audit Request Raised','Work Execution Completed'"
    ),

    "RMXComplaintNo": (
        "External or cross-reference complaint number associated with this record. "
        "Example: 'XC-10021','XC-10245'"
    ),

    "RMResponseTime": (
        "Time taken to respond to the audit request. "
        "Example: '00:45:00','01:20:00'"
    ),

    "RMResolutionTime": (
        "Time taken to complete and resolve the audit request. "
        "Example: '05:30:00','08:15:00'"
    ),

    "IsRMBMS": (
        "Boolean — true if this record is integrated with the Building Management System (BMS). "
        "Example: 'true','false'"
    ),

    "IsRMTechManual": (
        "Boolean — true if technician intervention was recorded manually. "
        "Example: 'true','false'"
    ),

    "IsRMCCMAnaliyseClosed": (
        "Boolean — true if the analysis phase has been officially closed. "
        "Example: 'true','false'"
    ),

    "IsDraft": (
        "Boolean — true if the record is saved as a draft and not yet finalized. "
        "Example: 'true','false'"
    ),

    "IsActive": (
        "Boolean — true if the record is currently active. "
        "Example: 'true','false'"
    ),

   "DeleStat": (
        "Deletion status flag indicating whether the record has been marked as deleted. "
        "Example: 'true','false'"
    ),

    "RMWithdrawRemarks": (
        "Remarks explaining why the audit task was withdrawn. "
        "Example: 'Duplicate request','Client cancelled the audit'"
    ),

    "BDMLongitude": (
        "GPS longitude coordinate indicating the audit location. "
        "Example: '55.2708','54.3773'"
    ),

    "BDMLattitude": (
        "GPS latitude coordinate indicating the audit location. "
        "Example: '25.2048','24.4539'"
    ),

    "BuildingCode": (
        "Code identifying the building. "
        "Example: 'BLD001','BLD025'"
    ),

    "ContractCode": (
        "Code identifying the maintenance contract. "
        "Example: 'CNT001','AMC2026'"
    ),

    "DivisionCode": (
        "Code identifying the responsible service division. "
        "Example: 'DIV001','DIV015'"
    ),

    "RMStageSeqNo": (
        "Sequence number representing the current workflow stage. "
    ),

    "FrequencyCode": (
        "Code representing the audit frequency. "
        "Example: 'MTH','ANN'"
    ),

    "Remarks": (
        "General remarks, observations, or additional notes associated with the audit record. "
        "Example: 'Inspection completed successfully','Follow-up visit required'"
    ),

    "FilePath": (
        "File path or document attachment associated with the audit record. "
        "Example: '/uploads/audit_report.pdf','/attachments/image_001.jpg'"
    ),

    "CreatedUserID": (
        "Identifier of the user who created the audit record. "
        "Example: 'admin','tech001'"
    ),

    "CreatedTtm": (
        "Date and time when the audit record was created. "
        "Example: '2026-07-15 09:15:00','2026-07-18 14:20:00'"
    ),

    "UpdatedTtm": (
        "Date and time when the audit record was last updated. "
        "Example: '2026-07-15 17:30:00','2026-07-18 18:10:00'"
    ),
}
