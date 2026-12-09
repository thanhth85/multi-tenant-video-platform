# React consoles — v0.4

`frontend/src/apps/platform/App.tsx` and `frontend/src/apps/tenant/App.tsx` build as two Vite mode bundles and run at ports 5174 and 5173. Their `api/index.ts` adapters select the appropriate area in the shared typed HTTP transport. Vite proxies only their API prefixes. OIDC clients/audiences are distinct and tokens remain in memory. Server/DB authorization remains authoritative.

| Directory | Purpose |
| --- | --- |
| `apps/platform/features/platform` | Manager/Operator reports, assigned tenants, tenant/site provisioning and operation status |
| `apps/tenant/features/tenants,sites,cameras` | Site-scoped delegation, gateway enrollment and camera registry |
| `apps/tenant/features/live-stream` | Memoized camera tile, visibility gate, WebRTC/WHEP setup/teardown and grid |
| `apps/tenant/features/playback,alerts,policy,usage,billing,overview` | Recording viewer, incidents, versioned policy, usage/invoices and KPIs |
| `shared/app,ui,api,types` | PKCE/session/shell, reusable UI, strict request/error contract and stream state |

A tile starts a WebRTC session only while visible; component cleanup closes its peer/tracks and clears video on page/tenant change. Grid layouts 1×1/2×2/3×3/4×4 limit visible peers to 1/4/9/16. Playback is separate from live. A Platform create call returns 202 and an operation ID; the admin screen polls until active or a visible retry error. The tenant list shows provisioning state and marks missing/older-than-90-second rollups as stale. Browser rendering and network teardown still need live testing; Vite builds establish type/bundle correctness only. PTZ, adaptive low/high resolution, HLS fallback, live event push and payment UI are not implemented.
