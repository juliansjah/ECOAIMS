# Precooling Backend Runtime Decision — ECOAIMS

Date: 2026-05-31

## 1. Final runtime decision
- **Host/port final untuk FE:** `http://127.0.0.1:8008`
- **Demo endpoints:**
  - `GET /api/v5/precooling/health`
  - `GET /api/v5/precooling/config`
  - `GET /api/v5/precooling/zone/floor1_a`

## 2. Reachability outcome
- The backend endpoint set is reachable when the ECOAIMS backend service is running on port `8008`.
- In the prior runtime check, the service was not active on port `8008`.
- After starting the backend process, all three demo endpoints returned `200 OK`.

## 3. Patch decision
- **Patch code:** none required.
- The issue was runtime/service availability, not endpoint wiring or route logic.

## 4. Recommendation
- Ensure the ECOAIMS backend is running on port `8008` before FE re-verification.
- FE should target `http://127.0.0.1:8008` for the precooling demo endpoints.

## 5. Confirmation
- **Backend code unchanged.**
- **No optimizer changes.**
- **BMS unchanged.**
- **Ready for FE re-verification.**
