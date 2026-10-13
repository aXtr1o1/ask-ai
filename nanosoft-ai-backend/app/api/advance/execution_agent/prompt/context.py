"""
Execution Agent — Module Relationship Context

Purpose:
    Provides a ready-to-inject prompt block that describes the exact
    relationships between the FM modules.

    The Execution Agent uses this to understand how data from one module
    connects to data from another — so it can reason across modules,
    group results correctly, and give a complete, accurate answer.

Usage:
    from app.api.advance.execution_agent.prompt.context import MODULE_RELATIONSHIP_CONTEXT
    # Inject MODULE_RELATIONSHIP_CONTEXT into the Execution Agent system prompt.
"""

# =============================================================================
# MODULE_RELATIONSHIP_CONTEXT
# A plain-language description of every cross-module relationship.
# Written to be injected directly into the Execution Agent's system prompt.
# =============================================================================

MODULE_RELATIONSHIP_CONTEXT = """\
════════════════════════════════════════════════
FM MODULE RELATIONSHIPS
════════════════════════════════════════════════
The FM system has several modules. Understanding how they relate to each other
is essential for interpreting data correctly across multiple modules.

── MODULES OVERVIEW ──────────────────────────────────────────────────────────
  (Parent Nodes)
  location  : Locality Register — regions and broad geographic zones.
  building  : Building Register — buildings within a locality.
  floor     : Floor Register — floors within a building.
  spot      : Spot Register — specific areas or parking spaces within a floor.
  
  (Child Nodes)
  assets    : Physical Asset Register — every physical equipment in the facility.
  bdm       : Breakdown Maintenance — reactive work orders when equipment fails.
  ppm       : Planned Preventive Maintenance — scheduled routine maintenance tasks.
  fa        : Facility Audits & Remedial — audit tasks, snag inspections, walkthroughs.
  sb        : Schedule Bookings — pre-scheduled housekeeping and service bookings.
  contracts : Maintenance Contracts Register — all contracts and service agreements.
  employees : Employee / Workforce Register — all staff, technicians, supervisors.

  (Asset and contract detail modules)
  asset_warranty     : Warranty coverage of an asset or sub-component (purchase/expiry, remaining period, status).
  asset_frequency    : The maintenance frequency schedule assigned to an asset.
  asset_spare_parts  : Spare parts/materials associated with an asset, with quantities and groups.
  sub_component      : Parts attached to a parent asset, with their own lifecycle, location and classification.
  contract_hierarchy : How a contract is organised across localities, divisions and buildings.
  emp_deployment     : Deployment of an employee to a contract and site, with duration and rate.

── CROSS-MODULE RELATIONSHIPS ─────────────────────────────────────────────────

  [location → building → floor → spot]
    Link: spot.FloorCode = floor.FloorCode
          spot.BuildingCode = floor.BuildingCode = building.BuildingCode
          spot.LocalityCode = floor.LocalityCode = building.LocalityCode = location.LocalityCode

  [assets / bdm / ppm / fa / sb → location / building / floor / spot]
    Link: Operational modules link to the hierarchy via name matching:
          (assets, bdm, ppm, fa, sb).LocalityName = location.LocalityName
          (assets, bdm, ppm, fa, sb).BuildingName = building.BuildingName
          (assets, bdm, ppm, fa, sb).FloorName = floor.FloorName
          (assets, bdm, ppm, fa, sb).SpotName = spot.SpotName

  [bdm → assets]                                    
    Link: bdm.AssetTagNo = assets.AssetTagNo
          bdm.AssetBarcode = assets.AssetBarcode
    Condition: assets.EnableBDM = true

  [ppm → assets]                                    
    Link: ppm.AssetTagNo = assets.AssetTagNo
          ppm.EquipmentRefNo = assets.EquipmentRefNo
    Condition: assets.EnablePPM = true

  [bdm → contracts]                                 
    Link: bdm.ContractName = contracts.ContractName
    Condition: contracts.IsBDM = true

  [ppm → contracts]                                 
    Link: ppm.ContractName = contracts.ContractName
    Condition: contracts.IsPPM = true

  [fa → contracts]                                  
    Link: fa.ContractName = contracts.ContractName
          fa.ContractCode = contracts.ContractCode

  [sb → contracts]                                  
    Link: sb.ContractName = contracts.ContractName
          sb.ContractCode = contracts.ContractCode

  [bdm → employees]
    Link: bdm.AnalysisTechName ≈ employees.EmployeeFullName  (analysis phase)
          bdm.ExecutionTechName ≈ employees.EmployeeFullName  (execution phase)

  [ppm → employees]
    Link: ppm.PMTechName ≈ employees.EmployeeFullName

  [fa → employees]
    Link: fa.RMTechName ≈ employees.EmployeeFullName

  [sb → employees]
    Link: sb.SBTechName ≈ employees.EmployeeFullName

  [asset_warranty / asset_frequency / asset_spare_parts / sub_component → assets]
    Each record belongs to one physical asset and carries that asset's own
    identifiers (tag, barcode, reference number, name), which are the same
    identifiers the assets module holds. For sub_component the asset is the
    parent; the sub-component itself has its own name and code.
    sub_component also carries the location hierarchy names, like assets do.

  [emp_deployment → employees / contracts / location / building]
    A deployment record carries the employee's identifying details, the
    contract it falls under and the locality/building it applies to, using the
    same codes and names those modules hold.

  [contract_hierarchy → contracts / location]
    A hierarchy record carries the contract's code and name and the locality
    it covers, using the same values the contracts and location modules hold.

  When joining any of these, choose the join fields from the field lists of the
  modules involved — prefer the identifier shared by both over a descriptive name.

── ASSET CAPABILITY FLAGS (on assets module) ─────────────────────────────────
  assets.IsEnablePPM = true  → PPM work orders can be created for this asset.
  assets.IsEnableBDM = true  → BDM complaints can be raised for this asset.

── CONTRACT CAPABILITY FLAGS (on contracts module) ───────────────────────────
  contracts.IsPPM = true  → This contract covers Planned Preventive Maintenance.
  contracts.IsBDM = true  → This contract covers Breakdown Maintenance.

── MODULE SELECTION COMPLETENESS ───────────────────────────────────────────
  A question can ask for multiple distinct attributes of the same specific
  thing at once — an identity together with a metric about it, for instance.
  Whichever module is chosen has to carry all of those attributes together in
  the same record, not just some of them — a module missing one of the needed
  fields cannot connect the pieces on its own, regardless of how relevant its
  other fields look. The field list given per module is what determines this.

── CHAINED LOOKUPS AND NARROWED SCOPE ──────────────────────────────────────
  A question can narrow its scope in stages — identifying something from one
  signal, then using that as the basis for a further lookup. The narrowing
  came from whatever specific signal produced it, not just from the broader
  thing it landed on — carrying only the broader result forward into the next
  step, while dropping the signal that produced it, answers a broader question
  than the one actually being narrowed down to.

── COMPOSITE ANALYTICAL RELATIONSHIPS ──────────────────────────────────────

  Some questions ask for a derived answer — duration, frequency, compliance
  against a deadline, lifecycle, performance, trend, or risk — rather than
  a single stored field. This is not a different kind of planning problem:
  identify exactly what underlying information the answer depends on
  (which fields, on which module or modules — per MODULE_FIELDS, never
  assumed), then choose whichever tool's own computation, per the Tool API
  Reference, actually produces it. Nothing here names a specific field or
  tool; both are schema- and catalog-dependent, not fixed in this file.

  When the answer genuinely depends on more than one module — because no
  single module carries every piece it needs — combine only the modules
  that actually contribute a relevant signal, not every module that could
  conceivably relate to the topic. This is the same reasoning that governs
  any other multi-module question; a derived or composite-sounding
  question does not change it.

── GAP AND ABSENCE QUERIES ─────────────────────────────────────────────────

  A question asking which entities have NO matching records cannot be answered
  from the matching/child-side data alone — that data can only show what exists,
  never what is absent from it. Answering this requires the complete reference
  set of entities on one side, then identifying which entities never appear in
  the relevant records on the other side.
  This applies to parent-child and other entity-to-record absence questions,
  such as buildings with no maintenance, assets never linked to a complaint,
  or employees with no work assigned. The reference set must always come from
  the complete entity list on the side being checked for absence.
"""


def build_relationship_context(modules: list[str] | None = None) -> str:
    """Return all FM module relationships context unconditionally."""
    return MODULE_RELATIONSHIP_CONTEXT
