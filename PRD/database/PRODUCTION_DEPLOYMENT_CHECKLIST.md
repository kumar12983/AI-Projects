# Production Deployment Checklist (School Search)

This checklist is aligned to the canonical runbook:
**`database/DEPLOYMENT_DATABASE_SETUP.md`**.

Use the runbook for exact commands, sequencing, and verification SQL.

---

## 1) Pre-Deployment

- [ ] Confirm staging dry-run completed successfully
- [ ] Confirm source files are present:
  - `School Profile 2025.xlsx`
  - `School Location 2025.xlsx`
- [ ] Confirm PostGIS is enabled in `gnaf_db`
- [ ] Confirm deployment user has required ownership/DDL privileges
- [ ] Take backups:
  - Full DB backup (`pg_dump`)
  - Table-level backup for school catchment/school setup tables

---

## 2) Execute Runbook (No Reordering)

Follow the sequence in:
**School Data Setup Sequence (Source Data → Scripts → Additional Setup)**  
inside `database/DEPLOYMENT_DATABASE_SETUP.md`.

Mandatory ordering:
1. `setup_school_profile_2025.py`
2. `import_school_profile_2025.py`
3. `import_school_location.py`
4. `create_school_lookup_table.sql` (with `search_path`)
5. `create_school_geometry.sql`
6. `gnaf_geospatial_setup.sql` (if `geom` missing)
7. `performance_optimization_indexes.sql`

---

## 3) Validation / Smoke Checks

- [ ] Run SQL validation from:
  - **Verification (Smoke Checks)** section in `database/DEPLOYMENT_DATABASE_SETUP.md`
- [ ] Confirm required tables exist:
  - `gnaf.school_profile_2025`
  - `gnaf.school_location`
  - `gnaf.school_type_lookup`
  - `gnaf.school_geometry`
- [ ] Confirm school search API smoke tests pass

---

## 4) Rollback Readiness

- [ ] Latest backup location verified
- [ ] Restore commands tested/validated in staging
- [ ] Rollback owner and decision window confirmed

---

## 5) Post-Deployment

- [ ] Monitor slow queries and application errors
- [ ] Verify expected school search response times
- [ ] Record deployment notes and any follow-up actions

