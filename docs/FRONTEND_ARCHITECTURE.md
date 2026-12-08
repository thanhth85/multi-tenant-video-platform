# React consoles — v0.3

The same feature-oriented React/TypeScript source produces two **independent Vite dev processes/build modes**. Tenant Console is at 127.0.0.1:5173, Platform Console at 127.0.0.1:5174. The Platform dev proxy forwards only /api/platform to platform-api; the Tenant proxy forwards /api/tenant, /api/tenants and /api/plans to tenant-api. Each console has a separate Keycloak client/audience and its own in-memory token. The link to the other console starts a separate authentication flow. A proxy/UI setting is a convenience, never a security boundary; server and PostgreSQL enforce authorization.

~~~text
src/
  app/                 PKCE auth, shell and role-specific navigation
  components/          common KPI/status widgets
  shared/api/          typed HTTP client, common errors/request IDs,
                       validated config/identity and form contracts
  shared/types/        role, session and stream states
  features/platform/   tenant reporting and administration
  features/tenants/    per-site member delegation
  features/sites/      assigned sites and gateway enrollment
  features/cameras/    scoped list, filters, registration, secrets
  features/live-stream/
    components/        one memoized camera tile per stream
    hooks/             visibility gate and WebRTC lifecycle
    services/          WHEP session setup/cleanup
  features/playback/   authorized recording list and short clip player
  features/alerts/     incident list and acknowledgment
  features/policy/     versioned recording policy/estimator
  features/usage/      scoped usage and quota
  features/billing/    invoice preview/close
  PlatformApp.tsx      platform page composition and OIDC session
  TenantApp.tsx        tenant page composition and OIDC session
  main.tsx             build-time console selection; separate route bundles
~~~

Platform Manager can add an existing OIDC subject as Platform Operator, grant/revoke tenant IDs and provision tenant/first site Manager. An assigned Platform Operator can create tenants and new site Managers in those tenants; its report query excludes tenants without an assignment. Tenant Manager can select a subset of assigned sites when creating/updating Operator, Viewer or Billing. New sites and their first Manager are created in the Platform Console. The restricted demo site demonstrates same-tenant isolation: site-manager sees only the offline camera there, whereas Alice is granted every site.

Live and playback have separate lifecycles. A tile opens WHEP only while visible and closes its peer, tracks, HTTP resource and video source on unmount, page change or tenant change. An asynchronous route/SDP response is aborted on cleanup. An eight-second missing decoded video signal triggers bounded retry; a fatal authorization error stops retrying. The 1×1/2×2/3×3/4×4 grid pages cameras and caps simultaneous peers at 1/4/9/16. The browser may need a smaller limit based on codec/device measurements. A React playback screen fetches one authorized segment into memory; range-aware playlist/timeline playback remains to be built.

shared/api/client.ts sends bearer tokens only to the console's own API prefixes, parses shared error JSON (error.code/message/fields) and includes the request ID in the user-visible error. shared/api/contracts.ts checks critical forms before sending; shared/api/validate.ts rejects malformed config/identity responses. The Pydantic backend models and SQL constraints remain authoritative. Success DTOs preserve existing endpoint-specific shapes; this is not a globally wrapped data envelope.

The pilot does not implement sub-stream/main-stream switching, PTZ, hls.js fallback, browser snapshot or real-time event push. Source heartbeat is not proof of decoded browser frames. Vite builds validate TypeScript/bundling only; browser login, video cleanup and WebRTC/ICE behavior require a live Compose run. Local Sign out clears in-memory token but does not log out Keycloak SSO.
