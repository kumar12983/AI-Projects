# School Location Setup (Component Reference)

School location setup and execution order are consolidated into:

- `database/DEPLOYMENT_DATABASE_SETUP.md`

Use the canonical runbook for:
- source file prerequisites (`School Location 2025.xlsx`)
- import sequence and script order
- verification SQL and smoke checks

---

## Component Files

- `database/setup/create_school_location_table.sql`
- `database/migrations/002_add_coordinates_to_school_profile.sql`
- `scripts/import_school_location.py`
- `scripts/verify_school_location.py`

