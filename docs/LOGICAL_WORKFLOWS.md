# Sahayak: Logical Workflows

Step-by-step trigger chains showing how a request moves through the system.

---

## Scenario 1: Total Network Blackout

Citizen Phone (BLE GATT) ➔ Local Edge Node ➔ Satellite Uplink / SMS Gateway ➔ EOC PostGIS Database ➔ Twin Marker updates

| Step | What happens |
|---|---|
| 1 | Citizen sends an SOS from their phone over Bluetooth (Web Bluetooth GATT) |
| 2 | A nearby local edge node receives it |
| 3 | The edge node forwards it by satellite uplink or SMS gateway |
| 4 | The request is stored in the EOC PostGIS database |
| 5 | A new marker appears on the Command Center digital twin |

---

## Scenario 2: AI Dispatch

New SOS inserted ➔ Supabase Realtime triggers FastAPI `ai_decision` ➔ Lyzr evaluates SOP + Inventory ➔ Human Operator clicks "Approve" ➔ Audit Log locked

| Step | What happens |
|---|---|
| 1 | A new SOS row is inserted into the database |
| 2 | Supabase Realtime triggers the FastAPI `ai_decision` service |
| 3 | The Lyzr agent checks the SOP and the current inventory |
| 4 | A dispatch recommendation is shown to the human operator |
| 5 | The operator clicks "Approve" |
| 6 | The decision is written to the audit log and locked |

---

## Scenario 3: Workforce Deployment & Resource Handover

Workforce Console (`/admin/workforce`) ➔ `POST /api/v1/dispatch` & `PUT /api/v1/officers/{officer_id}/status` (`workforce_orchestrator`) ➔ In-Memory `DB_LOGS` audit entry + Resource Ledger `POST /api/v1/resources/dispatch/handover` (`resource_service`) ➔ `HANDOVER_EXECUTED` WebSocket broadcast

| Step | What happens |
|---|---|
| 1 | The Workforce Console (`frontend/src/components/workforce_portal/`) fetches active officers (`GET /api/v1/officers`), incidents (`GET /api/v1/incidents`), and SOS requests (`GET /api/v1/sos-requests`) from `backend/services/workforce_orchestrator/main.py` |
| 2 | To reassign an officer's sector or duty status, the console calls `PUT /api/v1/officers/{officer_id}/status` (or `PUT /api/v1/officers/{officer_id}/offline` to set `Standby`), updating `DB_OFFICERS` and logging an entry in `DB_LOGS` |
| 3 | To dispatch a team to an incident or SOS request, the console calls `POST /api/v1/dispatch` (`{ incidentId, assignedTeam }`), which sets `status = "Dispatched"` and `assignedTeam` on the matching record in `DB_INCIDENTS` or `DB_SOS` and prepends a `"Resource Lock & Unit Dispatched"` entry to `DB_LOGS` (`GET /api/v1/audit-logs`) |
| 4 | Separately in the Resource Ledger (`/admin/resource-ledger`), executing an equipment handover calls `POST /api/v1/resources/dispatch/handover` (`backend/services/resource_service/router.py`), marking the item `assigned` in `FALLBACK_RESOURCES` and broadcasting `HANDOVER_EXECUTED` over `WS /api/v1/resources/ws/resources` (note: `workforce_orchestrator` is currently an in-memory service, and `GET /api/v1/resources/workforce/queue` is a stub returning `[]` until consolidated with PostGIS) |
