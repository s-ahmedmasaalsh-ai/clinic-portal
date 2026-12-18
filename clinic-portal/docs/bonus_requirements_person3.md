# Person 3 Bonus Requirements (outside the official SRS)

These are optional additions for the lab, equipment, patient-records, and audit work owned by Person 3. They are **not** official Phase-2 SRS requirements and must not be counted as FR15–FR20 or FR22. All five are implemented on the `bonus` branch as additive workflows.

## BR-01 — Patient-owned records export *(implemented)*

A signed-in patient can download their own visit reports, prescriptions, and published lab results as a UTF-8 CSV file from **My records**.

**Acceptance criteria**
- Only a patient can use the export route.
- The export always uses the signed-in patient's ID; a caller cannot select another patient.
- It contains only published/visible records and handles commas, quotes, and line breaks correctly.
- The response is a CSV attachment and does not put the patient's ID in the filename.

## BR-02 — Filtered audit-log export *(implemented)*

An administrator can export the complete set of audit entries matching the filters currently supported by the audit-log page.

**Acceptance criteria**
- Only an administrator can download the export.
- Action, entity, user, and date filters match the on-screen audit search.
- The export has a fixed maximum row count and reports an actionable error if that limit is exceeded.
- CSV cells are escaped safely, including values that could be interpreted as spreadsheet formulas.

## BR-03 — Critical lab-result escalation *(implemented)*

A lab technician can mark a result as critical when publishing it; the ordering doctor and patient receive a clearly labelled urgent notification, and the result is visibly flagged in the patient's records.

**Acceptance criteria**
- The critical flag is recorded with the result and included in the audit trail.
- A normal result cannot be silently upgraded or downgraded after publication.
- Only an authorized lab technician can publish or classify a result.

## BR-04 — Lab specimen chain-of-custody *(implemented)*

Each lab request can hold a specimen identifier and a timestamped history of collection, receipt, processing, and publication, including the staff account that performed each transition. Receipt is recorded automatically when testing starts, preserving the existing FR16 status sequence.

**Acceptance criteria**
- Timeline entries are append-only and ordered chronologically.
- Invalid or skipped transitions remain blocked.
- The doctor and lab team can see the timeline; patients see only patient-safe milestones.

## BR-05 — Equipment calibration and maintenance reminders *(implemented)*

An equipment manager can maintain calibration and next-maintenance dates for clinic equipment and see due or overdue items in a dedicated queue.

**Acceptance criteria**
- Each maintenance entry records the equipment, action, date, responsible manager, and optional note.
- Due/overdue status is calculated from dates rather than manually typed.
- Only equipment managers can change maintenance data; doctors can view service due status but not internal manager notes.

## Implementation note

BR-01 and BR-02 are additive exports. BR-03–BR-05 use the separate Alembic revision `7fa2c91d5e30` for critical-result flags, specimen events, and equipment-maintenance records. All five remain optional bonus scope and do not change the official SRS.
