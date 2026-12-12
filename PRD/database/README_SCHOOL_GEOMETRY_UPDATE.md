# School Geometry Update (Component Reference)

School geometry creation/update sequencing is consolidated into:

- `database/DEPLOYMENT_DATABASE_SETUP.md`

Use the canonical runbook for:
- prerequisites (profile + location data loaded first)
- when to run full rebuild vs incremental updates
- post-update verification

---

## Component Files

- `database/setup/create_school_geometry.sql`
- `database/migrations/003_update_school_geometry_coordinates.sql`
- `scripts/regenerate_school_geometry.py`

