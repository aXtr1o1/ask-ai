"""
Analysis Metadata — emp_deployment module

emp_deployment ->  which employee is deployed to which contract/locality/building, for what duration, and at what rate
"""

EMP_DEPLOYMENT_SCHEMA: dict[str, str] = {

    "EmpDeploymentDetailsIDPK": (
        "Internal numeric ID for this employee-deployment record."
    ),

    "EmpDeploymentDetailsCode": (
        "Unique code for this employee-deployment record. Primary reference ID."
    ),

    "EmpDepStartDate": (
        "Date the employee's deployment starts. Format: 'YYYY-MM-DD'. Example: '2023-01-15'"
    ),

    "EmpDepEndDate": (
        "Date the employee's deployment ends. Format: 'YYYY-MM-DD'. Example: '2023-12-31'"
    ),

    "NoOfDays": (
        "Number of days the employee is deployed for. Example: '30','90'"
    ),

    "IsDefault": (
        "Boolean — true means this is the default deployment record for the employee. Example: 'true','false'"
    ),

    "IsPPM": (
        "Boolean — true means this deployment is enabled for planned preventive maintenance work. Example: 'true','false'"
    ),

    "IsBDM": (
        "Boolean — true means this deployment is enabled for breakdown maintenance work. Example: 'true','false'"
    ),

    "EmpRate": (
        "Pay/billing rate applicable to the employee for this deployment. Example: '50.00','120.5'"
    ),

    "IsDraft": (
        "Boolean — true means this record is still a draft, not finalized. Example: 'true','false'"
    ),

    "Remarks": (
        "Free-text remarks about this deployment record."
    ),

    "ContractID": (
        "Internal numeric ID of the contract the employee is deployed to. ContractCode/ContractName are the user-facing identifiers for the same contract."
    ),

    "LocalityID": (
        "Internal numeric ID of the locality the employee is deployed to. LocalityCode/LocalityName are the user-facing identifiers for the same locality."
    ),

    "EmployeeID": (
        "Internal numeric ID of the employee being deployed. EmployeeCode/FirstName are the user-facing identifiers for the same employee."
    ),

    "EmpDeploymentTypID": (
        "Internal numeric ID of the deployment type assigned to the employee."
    ),

    "BuildingID": (
        "Internal numeric ID of the building the employee is deployed to. BuildingCode/BuildingName are the user-facing identifiers for the same building."
    ),

    "IsActive": (
        "Boolean — true means this deployment record is active in the system. Example: 'true','false'"
    ),

    "DeleStat": (
        "Boolean — true means this record has been soft-deleted. Example: 'true','false'"
    ),

    "CreatedUserID": (
        "Internal numeric ID of the user who created this record."
    ),

    "ContractCode": (
        "Code of the contract the employee is deployed to."
    ),

    "ContractName": (
        "Name of the contract the employee is deployed to."
    ),

    "LocalityCode": (
        "Code of the locality the employee is deployed to."
    ),

    "LocalityName": (
        "Name of the locality the employee is deployed to."
    ),

    "EmployeeCode": (
        "Code of the employee being deployed."
    ),

    "FirstName": (
        "First name of the employee being deployed."
    ),

    "EmpContactNo1": (
        "Primary contact number of the deployed employee."
    ),

    "EmpEmailOfficial": (
        "Official email address of the deployed employee."
    ),

    "EmpDeployTypCode": (
        "Code of the deployment type assigned to the employee. Example: 'PRI','SEC'"
    ),

    "EmpDeployTypName": (
        "Name of the deployment type assigned to the employee. Example: 'Primary','Secondary'"
    ),

    "BuildingCode": (
        "Code of the building the employee is deployed to."
    ),

    "BuildingName": (
        "Name of the building the employee is deployed to."
    ),

    "LocalityGroupName": (
        "Name of the locality group the deployment's locality belongs to."
    ),

    "DesignationName": (
        "Designation/job title of the deployed employee."
    ),
}
