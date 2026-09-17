"""
Execution Agent — Module Relationship Context

Purpose:
    Provides a ready-to-inject prompt block that describes the exact
    relationships between the 11 FM modules.

    The Execution Agent uses this to understand how data from one module
    connects to data from another — so it can reason across modules,
    group results correctly, and give a complete, accurate answer.

Usage:
    from app.api.advance.execution_agent.context import MODULE_RELATIONSHIP_CONTEXT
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
The FM system has 11 modules. Understanding how they relate to each other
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
    """
    Dynamically build FM module relationship documentation scoped ONLY
    to the active modules in the query. Single module queries omit cross-module links.
    """
    if not modules or len(modules) <= 1:
        return ""

    mod_set = {m.lower().strip() for m in modules if m}
    sections = []

    # 1. Location hierarchy if any hierarchy nodes are involved
    hierarchy_nodes = {"location", "building", "floor", "spot"}
    if mod_set & hierarchy_nodes:
        sections.append(
            "  [location → building → floor → spot]\n"
            "    Link: spot.FloorCode = floor.FloorCode\n"
            "          spot.BuildingCode = floor.BuildingCode = building.BuildingCode\n"
            "          spot.LocalityCode = floor.LocalityCode = building.LocalityCode = location.LocalityCode"
        )

        operational_nodes = {"assets", "bdm", "ppm", "fa", "sb"}
        active_ops = mod_set & operational_nodes
        if active_ops:
            op_str = ", ".join(sorted(active_ops))
            sections.append(
                f"  [({op_str}) → location / building / floor / spot]\n"
                "    Link: Operational modules link to the hierarchy via name matching:\n"
                f"          ({op_str}).LocalityName = location.LocalityName\n"
                f"          ({op_str}).BuildingName = building.BuildingName\n"
                f"          ({op_str}).FloorName = floor.FloorName\n"
                f"          ({op_str}).SpotName = spot.SpotName"
            )

    # 2. bdm / ppm to assets
    if "bdm" in mod_set and "assets" in mod_set:
        sections.append(
            "  [bdm → assets]\n"
            "    Link: bdm.AssetTagNo = assets.AssetTagNo\n"
            "          bdm.EquipmentRefNo = assets.EquipmentRefNo\n"
            "          bdm.AssetBarcode = assets.AssetBarcode\n"
            "    Condition: assets.EnableBDM = true"
        )

    if "ppm" in mod_set and "assets" in mod_set:
        sections.append(
            "  [ppm → assets]\n"
            "    Link: ppm.AssetTagNo = assets.AssetTagNo\n"
            "          ppm.EquipmentRefNo = assets.EquipmentRefNo\n"
            "    Condition: assets.EnablePPM = true"
        )

    # 3. contracts relationships
    if "contracts" in mod_set:
        if "bdm" in mod_set:
            sections.append(
                "  [bdm → contracts]\n"
                "    Link: bdm.ContractName = contracts.ContractName\n"
                "    Condition: contracts.IsBDM = true"
            )
        if "ppm" in mod_set:
            sections.append(
                "  [ppm → contracts]\n"
                "    Link: ppm.ContractName = contracts.ContractName\n"
                "    Condition: contracts.IsPPM = true"
            )
        if "fa" in mod_set:
            sections.append(
                "  [fa → contracts]\n"
                "    Link: fa.ContractName = contracts.ContractName\n"
                "          fa.ContractCode = contracts.ContractCode"
            )
        if "sb" in mod_set:
            sections.append(
                "  [sb → contracts]\n"
                "    Link: sb.ContractName = contracts.ContractName\n"
                "          sb.ContractCode = contracts.ContractCode"
            )

    # 4. employees relationships
    if "employees" in mod_set:
        emp_links = []
        if "bdm" in mod_set:
            emp_links.append("bdm: bdm.AnalysisTechName / bdm.ExecutionTechName ≈ employees.EmployeeFullName")
        if "ppm" in mod_set:
            emp_links.append("ppm: ppm.PMTechName ≈ employees.EmployeeFullName")
        if "fa" in mod_set:
            emp_links.append("fa: fa.RMTechName ≈ employees.EmployeeFullName")
        if "sb" in mod_set:
            emp_links.append("sb: sb.SBTechName ≈ employees.EmployeeFullName")
        if emp_links:
            sections.append(
                "  [Operational modules → employees]\n" + "\n".join(f"    {l}" for l in emp_links)
            )

    # 5. Capability flags
    if "assets" in mod_set and ("ppm" in mod_set or "bdm" in mod_set):
        sections.append(
            "  [ASSET CAPABILITY FLAGS (on assets module)]\n"
            "    assets.IsEnablePPM = true → PPM work orders can be created for this asset.\n"
            "    assets.IsEnableBDM = true → BDM complaints can be raised for this asset."
        )

    if "contracts" in mod_set and ("ppm" in mod_set or "bdm" in mod_set):
        sections.append(
            "  [CONTRACT CAPABILITY FLAGS (on contracts module)]\n"
            "    contracts.IsPPM = true → Contract covers Planned Preventive Maintenance.\n"
            "    contracts.IsBDM = true → Contract covers Breakdown Maintenance."
        )

    if not sections:
        return ""

    header = (
        "════════════════════════════════════════════════\n"
        f"FM MODULE RELATIONSHIPS (relevant to: {', '.join(sorted(mod_set))})\n"
        "════════════════════════════════════════════════\n"
    )
    return header + "\n\n".join(sections)

