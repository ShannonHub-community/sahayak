# Sahayak Backend Service Blueprint

## Purpose

Every Sahayak backend feature should follow a consistent service structure.

The goal is to allow six team members to work across separate features without
creating unnecessary coupling or inconsistent backend patterns.

---

## Standard Service Structure

```text
backend/services/<feature_name>/
├── __init__.py
├── router.py
├── schemas.py
├── service.py
└── tests/
    └── __init__.py
````

Additional files may be added when the feature genuinely requires them.

Examples:

```text
repository.py
models.py
utils.py
clients.py
workers.py
```

Do not add files merely to make the folder look complete.

---

## File Responsibilities

### `__init__.py`

Marks the feature directory as a Python package.

Keep this file minimal.

Do not put business logic here.

---

### `router.py`

Contains the FastAPI API routes for the feature.

Responsibilities:

* Define API endpoints.
* Receive HTTP requests.
* Validate input through Pydantic schemas.
* Call functions from `service.py`.
* Return API responses.

The router should remain thin.

Do not put substantial business logic inside route handlers.

---

### `schemas.py`

Contains Pydantic request and response models.

Responsibilities:

* Request validation.
* Response structure.
* Data transfer models.

Keep database queries and business logic out of this file.

---

### `service.py`

Contains the feature's business logic.

Responsibilities:

* Process feature operations.
* Coordinate database operations.
* Call external APIs when required.
* Apply feature-specific rules.
* Coordinate with shared infrastructure.

The router should call the service layer instead of implementing business logic itself.

---

### `tests/`

Contains tests belonging to that feature.

Tests should remain close to the feature they validate.

As the feature grows, this directory can contain:

```text
tests/
├── __init__.py
├── test_router.py
└── test_service.py
```

---

## Optional Files

Additional files are allowed when complexity requires them.

### `repository.py`

Use when database access becomes substantial enough to separate from business logic.

Preferred flow:

```text
router
   ↓
service
   ↓
repository
   ↓
database
```

Do not create a repository layer for trivial database operations.

---

### `models.py`

Use when the feature needs dedicated domain models that are different from
API request/response schemas.

Do not duplicate models unnecessarily.

---

### `clients.py`

Use for external service integrations.

Examples:

* Open-Meteo
* CWC data source
* AI provider
* Future SMS gateway

---

### `workers.py`

Use for background processing or scheduled jobs when required.

---

## Dependency Direction

The preferred dependency direction is:

```text
Router
  ↓
Service
  ↓
Repository / external clients
  ↓
Shared infrastructure
  ↓
External systems / database
```

Avoid circular dependencies.

A service should not import another service's internal implementation directly
unless the architecture explicitly requires it.

Prefer shared abstractions or clearly defined interfaces for cross-feature
integration.

---

## Shared Backend Rules

The following areas are shared:

```text
backend/main.py
backend/database/local_sqlite.py
backend/routers/citizen_router.py
backend/shared/
database/schema.sql
database/migrations/
```

Changes to these areas require review.

Feature developers should not modify shared infrastructure casually.

---

## Actual Module Layout Exceptions

While new services start from the standard `router.py` / `schemas.py` / `service.py` template, several production modules use specialized structures that `backend/main.py` mounts directly:

- **`ai_decision/` (`backend/services/ai_decision/`):** Organizes the 7-stage deterministic + LLM pipeline into stage modules: `orchestrator.py`, `snapshot.py`, `procedure.py`, `reasoning.py`, `validator.py`, `staleness.py`, and `router.py`.
- **`pdna_service/` & `workforce_orchestrator/` (`backend/services/pdna_service/main.py`, `backend/services/workforce_orchestrator/main.py`):** Expose standalone FastAPI ASGI sub-apps whose routers (`pdna_app.router`, `workforce_app.router`) are mounted into `backend/main.py`.
- **`flood_engine/` (`backend/services/flood_engine/`):** Uses a standalone package layout nesting `services/flood_engine/` (`router.py`, `service.py`, `schemas.py`, `mock_server.py`, `data/`) alongside `main.py`, `config.py`, and `database/supabase_client.py`.
- **IVR Telephony (`backend/routers/citizen_router.py`):** Lives in `backend/routers/` rather than `backend/services/`, reusing `services.sos_service` helpers.

---

## Feature-to-Code Directory

| Feature / Domain | Backend Path(s) | Frontend Path(s) |
| :--- | :--- | :--- |
| **Offline BLE Mesh** | *Client-side Web Bluetooth GATT* | `frontend/src/hooks/useBleMesh.ts`, `frontend/src/app/citizen/ble/page.tsx` |
| **Flood Engine** | `backend/services/flood_engine/services/flood_engine/` (`router.py`, `service.py`, `schemas.py`, `data/`), `backend/services/flood_engine/main.py` | Feeds Digital Twin risk layers |
| **IVR Telephony (Sim)** | `backend/routers/citizen_router.py` | `frontend/src/app/citizen/ivr/page.tsx` |
| **Digital Twin Map** | `backend/services/twin_aggregator/` (`router.py`, `service.py`, `schemas.py`) | `frontend/src/components/digital_twin/` (`DigitalTwinMap.tsx`, `EntityMarker.tsx`), `frontend/src/app/admin/twin/page.tsx` |
| **Audit Log & Tickets** | `backend/services/audit_log/` (`router.py`, `service.py`, `schemas.py`), `backend/database/local_sqlite.py` | `frontend/src/components/audit_log/`, `frontend/src/app/admin/audit-log/page.tsx` |
| **AI Decision Pipeline** | `backend/services/ai_decision/` (`orchestrator.py`, `procedure.py`, `reasoning.py`, `validator.py`, `snapshot.py`, `staleness.py`, `router.py`) | `frontend/src/components/ai_decision/CommandCenter.tsx` |
| **Workforce Console** | `backend/services/workforce_orchestrator/` (`main.py`, `router.py`, `schemas.py`, `service.py`) | `frontend/src/components/workforce_portal/` (`WorkforceDashboard.tsx`, `components/WorkforceManagement.tsx`), `frontend/src/app/admin/workforce/page.tsx` |
| **Resource Ledger** | `backend/services/resource_service/` (`router.py`, `service.py`, `schemas.py`) | `frontend/src/components/resource_manager/`, `frontend/src/app/admin/resource-ledger/page.tsx` |
| **PDNA (Damage Reports)** | `backend/services/pdna_service/` (`main.py`, `intake.py`, `admin.py`, `tracking.py`, `database.py`, `storage.py`) | `frontend/src/app/citizen/pdna/page.tsx`, `frontend/src/app/admin/damage-reports/page.tsx` |

See [ARCHITECTURE.md](ARCHITECTURE.md) and [LOGICAL_WORKFLOWS.md](../LOGICAL_WORKFLOWS.md) for system boundaries and runtime trigger chains.

---

## `main.py` Rule

`backend/main.py` is the application entry point.

It should primarily:

* Create the FastAPI application.
* Configure application-wide middleware.
* Configure application-wide startup/shutdown behavior.
* Register feature routers.
* Expose application-level health checks.

It should NOT contain feature business logic.

Feature implementation belongs inside:

```text
backend/services/
```

---

## Feature Ownership

Each feature should primarily stay inside its assigned service folder.

Example:

```text
SOS owner
→ backend/services/sos_service/
```

A feature owner should not modify another feature's internal implementation
without coordination and review.

---

## Naming Convention

Use `snake_case` for backend directories and Python modules.

Examples:

```text
sos_service
twin_aggregator
resource_service
donation_service
```

Do not introduce alternate spellings for the same feature.

---

## Minimal Service Principle

Start with:

```text
__init__.py
router.py
schemas.py
service.py
tests/
```

Add complexity only when the feature needs it.

This keeps the codebase understandable while allowing individual services
to grow independently.

