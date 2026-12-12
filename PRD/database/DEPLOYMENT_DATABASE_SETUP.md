# Database Deployment Guide for Australia School Search App

> **Canonical runbook** for database + school search data setup.
> This document is the single source of truth for deployment sequencing.
> Related docs should reference this runbook:
> - `MD/DEPLOYMENT_GUIDE.md` (application/server deployment context)
> - `database/PRODUCTION_DEPLOYMENT_CHECKLIST.md` (operations checklist)

## End-to-End Deployment Runbook (Single Flow)

Use this order for a fresh environment or a full refresh:

1. **Pre-requisites**
2. **Application setup (Python env + config)**
3. **Source data acquisition (websites + files)**
4. **Database setup + school data import**
5. **Performance optimization setup**
6. **Smoke checks + production cutover**

---

### 1) Pre-requisites

- PostgreSQL 12+ (16 recommended)
- PostGIS installed on the PostgreSQL host
- Python 3.10+ (3.11+ recommended)
- `psql` CLI access
- Deployment user with table-owner/superuser privileges for DDL/index creation

---

### 2) Application Setup

```bash
# from PRD/
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r webapp/requirements.txt
```

Create/update `.env` (project root) with:

```bash
DB_HOST=localhost
DB_PORT=5432
DB_NAME=gnaf_db
DB_USER=<db_user>
DB_PASSWORD=<db_password>
```

---

### 3) Source Data Locations and Extracts

| Data set | Source website | Extract/file used in this repo |
|---|---|---|
| G-NAF core address data | https://data.gov.au/ | Imported into `gnaf.*` base tables |
| School profile data | School profile provider export workflow (project-specific) | `School Profile 2025.xlsx` |
| School location data | School location provider export workflow (project-specific) | `School Location 2025.xlsx` |
| NSW catchment boundaries (optional state data) | NSW education/open-data sources used by project scripts | Loaded to `public.school_catchments_*` then `gnaf.school_catchments` |
| VIC catchment boundaries (optional state data) | VIC education/open-data sources used by project scripts | Loaded via VIC migration/load scripts |

Place source Excel files in project root (`PRD/`):
- `School Profile 2025.xlsx`
- `School Location 2025.xlsx`

---

### 4) Database Setup and Run Sequence

#### 4.1 Base DB + geospatial capability

```bash
createdb gnaf_db
psql gnaf_db -c "CREATE EXTENSION IF NOT EXISTS postgis;"
psql gnaf_db -f PRD/database/setup/setup_gnaf_database.sql
psql gnaf_db -f PRD/database/setup/PostGIS/gnaf_geospatial_setup.sql
```

#### 4.2 School data import and derived tables

```bash
cd PRD
python3 scripts/setup_school_profile_2025.py
python3 scripts/import_school_profile_2025.py
python3 scripts/import_school_location.py

# school lookup + geometry
psql gnaf_db -c "SET search_path TO gnaf, public;" -f PRD/database/setup/create_school_lookup_table.sql
psql gnaf_db -f PRD/database/setup/create_school_geometry.sql
```

---

### 5) Performance Optimization Setup

```bash
psql gnaf_db -f PRD/database/setup/performance_optimization_indexes.sql
```

Important:
- Ensure `gnaf.address_default_geocode.geom` exists before running index creation.
- Ensure `gnaf.school_geometry` exists before school-geometry index statements.
- Run index DDL as owner/superuser if permission errors occur.

---

### 6) Smoke Checks and Cutover

Run SQL checks from **Verification (Smoke Checks)** and then app checks:

```bash
cd PRD/webapp
python3 tests/test_app.py
```

Use `database/PRODUCTION_DEPLOYMENT_CHECKLIST.md` for operational sign-off.

---

## Critical Database Setup Considerations

### 1. **PostGIS Extension (REQUIRED)**
The app requires PostGIS for spatial queries.

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
SELECT PostGIS_Version();  -- Verify installation
```

**Considerations:**
- PostGIS must be installed on the PostgreSQL server
- Requires PostgreSQL 12+ and PostGIS 3.0+
- On RDS/Aurora: PostGIS is available as an extension
- On Docker: Use `postgis/postgis` official image

---

### 2. **Geometry Column Population (REQUIRED)**
The `geom` column must be populated from latitude/longitude.

```sql
-- Add geom column (if not exists)
ALTER TABLE gnaf.address_default_geocode 
ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);

-- Populate geom from lat/lng
UPDATE gnaf.address_default_geocode 
SET geom = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)
WHERE longitude IS NOT NULL 
  AND latitude IS NOT NULL
  AND geom IS NULL;
```

**Considerations:**
- This UPDATE takes ~2-3 minutes for 16.7M rows
- Run during off-peak hours in production
- Monitor disk space (temporary files during UPDATE)

---

### 3. **CRITICAL Spatial Index (REQUIRED for Performance)**
**Without this index, queries take 31+ seconds. With it: 0.27 seconds.**

```sql
-- Create GIST spatial index
CREATE INDEX CONCURRENTLY idx_address_default_geocode_geom 
ON gnaf.address_default_geocode USING GIST (geom);
```

**Considerations:**
- Build time: 60-90 seconds for 16.7M rows
- Index size: ~664 MB disk space
- Use `CONCURRENTLY` to avoid table locks
- **CRITICAL**: This index is essential for production performance

**File:** [`PRD/database/setup/performance_optimization_indexes.sql`](../database/setup/performance_optimization_indexes.sql)

---

### 4. **Supporting Indexes**
These indexes support joins and filters in address queries.

```sql
-- Address detail indexes
CREATE INDEX IF NOT EXISTS idx_address_detail_active 
ON gnaf.address_detail(address_detail_pid) WHERE date_retired IS NULL;

CREATE INDEX IF NOT EXISTS idx_address_street_locality_pid 
ON gnaf.address_detail(street_locality_pid);

CREATE INDEX IF NOT EXISTS idx_address_locality_pid 
ON gnaf.address_detail(locality_pid);

-- Geocode join index
CREATE INDEX IF NOT EXISTS idx_address_geocode_pid 
ON gnaf.address_default_geocode(address_detail_pid);

-- School lookup indexes
CREATE INDEX IF NOT EXISTS idx_school_geom_acara_sml_id 
ON gnaf.school_geometry(acara_sml_id);

CREATE INDEX IF NOT EXISTS idx_school_geom_5km_buffer 
ON gnaf.school_geometry USING GIST(geom_5km_buffer);
```

---

### 5. **Database Configuration Tuning**

**For Production PostgreSQL (16.7M address records):**

```conf
# Memory settings (adjust based on available RAM)
shared_buffers = 4GB                  # 25% of RAM for dedicated DB server
effective_cache_size = 12GB           # 75% of RAM
work_mem = 64MB                       # Per operation memory
maintenance_work_mem = 2GB            # For index creation/VACUUM

# Query planner
random_page_cost = 1.1                # For SSD storage
effective_io_concurrency = 200        # For SSD

# Connection settings
max_connections = 100                 # Based on expected load
```

**RDS/Aurora Considerations:**
- Use appropriate instance size (db.t3.medium minimum for dev)
- Enable enhanced monitoring
- Configure automatic backups
- Set up read replicas for high-traffic scenarios

---

### 6. **Table Statistics (REQUIRED after index creation)**

```sql
ANALYZE gnaf.address_detail;
ANALYZE gnaf.address_default_geocode;
ANALYZE gnaf.school_geometry;
```

**Considerations:**
- Run after data loading and index creation
- Set up auto-vacuum for regular updates
- Monitor table bloat

---

### 7. **Optional: Remove Redundant Index (Save 664 MB)**

If `idx_address_geocode_point` exists, it's redundant:

```sql
-- Check if redundant index exists
SELECT pg_size_pretty(pg_relation_size('gnaf.idx_address_geocode_point'));

-- Drop it to save 664 MB (only after verifying all queries use geom column)
DROP INDEX CONCURRENTLY IF EXISTS gnaf.idx_address_geocode_point;
```

---

### 8. **Data Volume Considerations**

**Current Database Size:**
- Address records: ~16.7 million
- School records: ~9,500
- Spatial indexes: ~1.3 GB
- Total database: ~15-20 GB

**Deployment Requirements:**
- Minimum disk: 50 GB (with growth buffer)
- Recommended: 100 GB for logs, backups, temp files
- Backup strategy: Daily full + WAL archiving

---

### 9. **Connection Pooling**

For production, use connection pooling to handle concurrent requests:

**Option 1: PgBouncer (Recommended)**
```conf
[databases]
gnaf_db = host=localhost port=5432 dbname=gnaf_db

[pgbouncer]
pool_mode = transaction
max_client_conn = 1000
default_pool_size = 25
```

**Option 2: SQLAlchemy Pool (in Flask app)**
```python
from sqlalchemy import create_engine
engine = create_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True
)
```

---

### 10. **Security Considerations**

```sql
-- Create read-only user for app
CREATE USER app_readonly WITH PASSWORD 'strong_password';
GRANT CONNECT ON DATABASE gnaf_db TO app_readonly;
GRANT USAGE ON SCHEMA gnaf TO app_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA gnaf TO app_readonly;

-- Restrict modifications
REVOKE INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA gnaf FROM app_readonly;
```

**Environment Variables:**
```bash
DB_HOST=your-db-host
DB_NAME=gnaf_db
DB_USER=app_readonly
DB_PASSWORD=your-secure-password
DB_PORT=5432
```

---

## Deployment Checklist

### Pre-Deployment
- [ ] PostgreSQL 12+ installed
- [ ] PostGIS extension installed
- [ ] Database created (`gnaf_db`)
- [ ] Schema created (`gnaf`)
- [ ] GNAF data loaded into tables

### Critical Setup (Run these scripts)
- [ ] `gnaf_geospatial_setup.sql` - Create geom columns
- [ ] **`performance_optimization_indexes.sql`** - Create spatial indexes
- [ ] Verify index creation with test queries
- [ ] Run ANALYZE on all tables

### Performance Verification
- [ ] Test address query: < 0.5 seconds for 100 results
- [ ] Check query plan uses spatial index
- [ ] Monitor first 100 queries for slow queries

### Production Configuration
- [ ] Configure PostgreSQL memory settings
- [ ] Set up connection pooling
- [ ] Configure backups
- [ ] Set up monitoring (slow query log)
- [ ] Create read-only database user
- [ ] Secure database credentials

### Post-Deployment
- [ ] Monitor query performance
- [ ] Set up auto-vacuum schedule
- [ ] Configure log rotation
- [ ] Plan for index maintenance (REINDEX if bloated)

---

## School Data Setup Sequence (Source Data → Scripts → Additional Setup)

Use this sequence when setting up or refreshing school search data.

### Source Data Files

Place these source files in the PRD project root:

- `School Profile 2025.xlsx`
- `School Location 2025.xlsx`

### Prerequisites

- PostGIS extension is installed and enabled (`CREATE EXTENSION IF NOT EXISTS postgis;`)
- Base GNAF tables exist in schema `gnaf`
- Run table/index DDL as the table owner (or superuser)
  - Example: creating indexes on `gnaf.address_default_geocode` requires owner privileges

### Ordered Steps

#### 1) Create school profile table
```bash
cd PRD
python3 scripts/setup_school_profile_2025.py
```

#### 2) Import School Profile 2025
```bash
cd PRD
python3 scripts/import_school_profile_2025.py
```

#### 3) Import School Location 2025 and update profile coordinates
This script:
- creates `gnaf.school_location`
- imports `School Location 2025.xlsx`
- updates `gnaf.school_profile_2025.latitude/longitude`
```bash
cd PRD
python3 scripts/import_school_location.py
```

#### 4) Build school lookup table used by school search
```bash
psql -d gnaf_db -c "SET search_path TO gnaf, public;" \
  -f PRD/database/setup/create_school_lookup_table.sql
```

#### 5) Build school geometry table (required before school geometry indexes)
```bash
psql -d gnaf_db -f PRD/database/setup/create_school_geometry.sql
```

#### 6) Ensure address geospatial columns exist before performance index script
If `gnaf.address_default_geocode.geom` is missing, run:
```bash
psql -d gnaf_db -f PRD/database/setup/PostGIS/gnaf_geospatial_setup.sql
```

#### 7) Run performance optimization indexes
```bash
psql -d gnaf_db -f PRD/database/setup/performance_optimization_indexes.sql
```

> Note: this script references `gnaf.school_geometry`. Run Step 5 first.

### Verification (Smoke Checks)

```sql
-- Row counts
SELECT COUNT(*) AS profile_rows, COUNT(latitude) AS profile_with_coords
FROM gnaf.school_profile_2025;

SELECT COUNT(*) AS location_rows, COUNT(latitude) AS location_with_coords
FROM gnaf.school_location;

SELECT COUNT(*) AS lookup_rows, COUNT(DISTINCT school_id) AS lookup_unique_schools
FROM gnaf.school_type_lookup;

-- Required table existence
SELECT tablename
FROM pg_tables
WHERE schemaname = 'gnaf'
  AND tablename IN ('school_profile_2025','school_location','school_type_lookup','school_geometry')
ORDER BY tablename;
```

Optional application smoke checks:
```bash
cd PRD/webapp
python3 tests/test_app.py
```

---

## Production Cutover Checklist (Runbook-Aligned)

Use this checklist for production deployment/change windows.

### Before Change Window
- [ ] Run this runbook end-to-end on staging
- [ ] Confirm PostGIS installed and enabled
- [ ] Confirm source files available (`School Profile 2025.xlsx`, `School Location 2025.xlsx`)
- [ ] Confirm DB user has required ownership/DDL privileges
- [ ] Take external backups (`pg_dump` full DB + key school tables)

### During Change Window
- [ ] Run ordered setup steps from **School Data Setup Sequence**
- [ ] Run geospatial setup if `gnaf.address_default_geocode.geom` is missing
- [ ] Run `performance_optimization_indexes.sql` as owner/superuser
- [ ] Verify `school_geometry` exists before school geometry index steps

### Validation Before Sign-off
- [ ] Execute SQL smoke checks in **Verification (Smoke Checks)**
- [ ] Validate key API/database smoke tests
- [ ] Confirm no critical errors in app/database logs

### Rollback Readiness
- [ ] Have restore command ready for latest backup
- [ ] Have table-level restore for `gnaf.school_catchments` and school setup artifacts
- [ ] Define rollback decision owner and decision window

---

## Quick Start for New Deployment

```bash
# 1. Create database
createdb gnaf_db

# 2. Enable PostGIS
psql gnaf_db -c "CREATE EXTENSION postgis;"

# 3. Load GNAF schema and data (use existing scripts)
psql gnaf_db < PRD/database/setup/setup_gnaf_database.sql

# 4. Create geom columns and populate
psql gnaf_db < PRD/database/setup/PostGIS/gnaf_geospatial_setup.sql

# 5. Load school source datasets
cd PRD
python3 scripts/setup_school_profile_2025.py
python3 scripts/import_school_profile_2025.py
python3 scripts/import_school_location.py

# 6. Build school lookup + geometry tables
psql gnaf_db -c "SET search_path TO gnaf, public;" -f PRD/database/setup/create_school_lookup_table.sql
psql gnaf_db -f PRD/database/setup/create_school_geometry.sql

# 7. Create CRITICAL performance indexes
psql gnaf_db < PRD/database/setup/performance_optimization_indexes.sql

# 8. Verify performance
psql gnaf_db -c "SELECT COUNT(*) FROM gnaf.address_default_geocode WHERE geom IS NOT NULL;"
```

---

## Performance Benchmarks

| Query Type | Without Index | With Index | Improvement |
|------------|---------------|------------|-------------|
| Get 100 addresses within 5km | 31 seconds | 0.27 seconds | **114x faster** |
| Count addresses in zone | 15 seconds | 6 seconds | 2.5x faster |
| School autocomplete | 2 seconds | 0.1 seconds | 20x faster |

---

## Troubleshooting

### Query is slow (> 2 seconds)
```sql
-- Check if spatial index exists
SELECT indexname FROM pg_indexes 
WHERE tablename = 'address_default_geocode' 
AND indexname = 'idx_address_default_geocode_geom';

-- Rebuild if needed
REINDEX INDEX CONCURRENTLY gnaf.idx_address_default_geocode_geom;
```

### Out of memory during index creation
```sql
-- Increase maintenance_work_mem temporarily
SET maintenance_work_mem = '2GB';
CREATE INDEX ...
```

### Table bloat
```sql
-- Check bloat
SELECT schemaname, tablename, 
       pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size
FROM pg_tables WHERE schemaname = 'gnaf' ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

-- Vacuum if needed
VACUUM ANALYZE gnaf.address_default_geocode;
```

---

## Summary of Critical SQL Files

1. **`performance_optimization_indexes.sql`** ⭐ **CRITICAL**
   - Creates the essential spatial index
   - Must run for production deployment
   - Provides 114x performance improvement

2. **`gnaf_geospatial_setup.sql`** (Existing)
   - Creates geom columns
   - Populates geometry data

3. **`create_indexes.sql`** (Existing)
   - Creates supporting B-tree indexes

4. **`create_school_geometry.sql`** (Existing)
   - School spatial data and indexes

All scripts are in: `PRD/database/setup/`
