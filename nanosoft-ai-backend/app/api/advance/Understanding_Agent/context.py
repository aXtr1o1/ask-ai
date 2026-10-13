"""
Understanding Agent — Module Relationship Context

Purpose:
    Provides a ready-to-inject prompt block that describes the exact
    relationships between the FM modules.

    The Understanding Agent uses this to understand how data from one module
    connects to data from another, enabling it to correctly select all required
    modules when a query spans across multiple domains (e.g., parent and child nodes).

Design note:
    This file is the single source of truth for module-selection reasoning.
    The system prompt (prompt.py) only points here — it does not restate
    this reasoning — so there is exactly one place this policy is defined.
"""

# =============================================================================
# MODULE_RELATIONSHIP_CONTEXT
# A decision-oriented routing policy for module selection, not a catalog of
# descriptions. Written to be injected directly into the Understanding
# Agent's system prompt.
# =============================================================================

MODULE_RELATIONSHIP_CONTEXT = """\
════════════════════════════════════════════════
FM MODULE RELATIONSHIPS — MODULE SELECTION POLICY
════════════════════════════════════════════════
The FM system has several modules. This section is a routing policy, not a
catalog — its purpose is to tell you when a related module should and
should not be selected. Read it as reasoning to apply, not facts to recite.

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

  (Asset and contract detail modules — each describes one facet of an asset,
   a sub-component, a contract or an employee, rather than a business event)
  asset_warranty     : Warranty coverage of an asset or sub-component.
  asset_frequency    : The maintenance frequency schedule an asset follows.
  asset_spare_parts  : Spare parts and materials associated with an asset.
  sub_component      : Parts attached to a parent asset, with their own lifecycle and classification.
  contract_hierarchy : How a contract is organised across localities, divisions and buildings.
  emp_deployment     : Where, under which contract and for how long an employee is deployed.

── THE CORE PRINCIPLE ────────────────────────────────────────────────────────

A relationship between two modules being true in general is not, by itself,
a reason to select both. Two modules can be genuinely related and a
specific question can still need only one of them. Select a module only
when the answer genuinely requires information that specifically lives in
it — never because a related module exists, and never "to be safe."

The goal is the MINIMUM COMPLETE set of modules: every module the answer
actually depends on, and nothing beyond that.

── THE DECISION PROCEDURE ────────────────────────────────────────────────────

Apply this reasoning to every question before finalizing your module list:

  Do not infer a module requirement merely from the wording of the
  question. Base module selection on the information required to produce
  the answer and the known capabilities and fields of the modules.

  1. What distinct pieces of information does the question actually need?
  2. For each one, which module or modules hold it?
  3. For a module already selected: does the question also require a
     further piece of information that only a *different* module holds?
  4. If yes, include that module too, then repeat step 3 for it. If a
     module merely relates to one you've selected, but nothing in the
     question requires anything from it, leave it out.

Stop only when every piece of information the question depends on has
been traced to the module that holds it — no further, no fewer.

── FILTERING BY A NAME vs. ASKING ABOUT THE ENTITY ───────────────────────────

The five operational child modules that record where work happened —
assets, bdm, ppm, fa, sb — already carry LocalityName, BuildingName,
FloorName, and SpotName inside their own records. (contracts and
employees are child modules too, but do not carry these location fields.)
This means a location or building name appearing in a question is not, by
itself, evidence that the parent module is needed — it may simply be
narrowing which child records qualify, using a field the child module
already has.

Distinguish these two situations every time a parent/location name appears:
  — FILTERING: the name narrows a child-module question. The child module
    answers this alone; the parent module is not needed.
  — SUBJECT: the question is actually asking for information about the
    parent entity itself, not using its name to narrow something else.

Select a parent module (location, building, floor, spot) only when one of
these is true:
  — the question's subject is the parent entity itself — listing,
    counting, or describing parent records directly (not filtering by
    them);
  — the question asks for parent entities with NO matching records in a
    child module at all — this needs the complete parent list as a
    reference set, since child data alone can only show what exists,
    never what is absent from it;
  — the question needs a specific fact that exists only on the parent
    module and is not duplicated onto any child module's own records.

If none of these are true, the parent module would add nothing the child
module doesn't already carry.

── CHILD-TO-CHILD RELATIONSHIPS ──────────────────────────────────────────────

These relationships exist conceptually. Whether a given question needs
both sides is a separate question — apply the decision procedure above to
decide, every time.

  bdm → assets      : Breakdown maintenance is raised against a physical asset.
  ppm → assets      : Preventive maintenance schedules apply to physical assets.
  bdm → contracts   : Breakdown maintenance can be covered under a contract.
  ppm → contracts   : Preventive maintenance can be covered under a contract.
  fa  → contracts   : Facility audits and remedial work can fall under a contract.
  sb  → contracts   : Schedule bookings can belong to a contract.
  bdm, ppm, fa, sb → employees : Maintenance and audit tasks are assigned to
    and executed by employees/technicians.
  asset_warranty, asset_frequency, asset_spare_parts, sub_component → assets :
    Each of these describes a facet of a physical asset (for sub_component, its
    parent asset). A question about the asset itself does not need them; a
    question about the warranty, frequency, parts or sub-components does.
  emp_deployment → employees, contracts : A deployment ties an employee to a
    contract and a site for a period.
  contract_hierarchy → contracts : Describes the structure of a contract across
    localities, divisions and buildings.

── MULTI-HOP REASONING ───────────────────────────────────────────────────────

A question can depend on more than one relationship at once, chained
together. Do not stop selecting modules after the first relationship you
find — re-apply the decision procedure to whatever module you just added,
since it may introduce a further dependency of its own. Include every
module that turns out to be load-bearing anywhere in that chain, however
many hops it takes to reach it.

── CAPABILITY FLAGS ──────────────────────────────────────────────────────────

Some questions ask what a module is capable of, not what has already
happened. These flags live inside the module itself: assets carries
IsEnablePPM/IsEnableBDM, contracts carries IsPPM/IsBDM. A capability
question is answered entirely from the flag's own module — the property
being asked about is not evidence of something recorded elsewhere, so no
second module is needed to check it.

── COMPOSITE, PERFORMANCE, AND RISK QUESTIONS ────────────────────────────────

These are not a different kind of problem — apply the same decision
procedure to every distinct piece of information a performance,
comparison, trend, or risk question depends on, and select the union of
whatever turns out load-bearing. A question sounding broad or analytical
is not itself a reason to select more modules than its actual
dependencies require.
"""
