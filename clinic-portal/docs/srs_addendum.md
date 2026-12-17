# Proposed SRS addendum — not approved

**FR23 — Patient Allergies (proposed, awaiting team approval).** Allow an authenticated active patient to manage only their own reported allergy entries. Allow read-only access to doctors with an appointment relationship to the patient, using the existing patient-history access guard. Deny other users; validate fields on the server and use CSRF-protected forms for changes. Tests must cover ownership, related/unrelated doctors, invalid values and CSRF.

This is a bonus proposal only. It does not amend the original Phase 2 SRS or authorize implementation. A future separately reviewed change should agree on data fields, history/deletion semantics and patient provenance with the team before adding tables or routes. Reported allergies should not be represented as verified medical diagnoses.
