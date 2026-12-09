# Frontend structure

One Vite package builds two consoles. `VITE_CONSOLE=platform` or `VITE_CONSOLE=tenant` selects the entry. The consoles stay separate bundles; they share layout and the path guard in `src/shared/api/client.ts`.

Generated clients live in `src/generated/`. Each console re-exports the calls it owns from `src/apps/*/api/index.ts`:

* Platform: plan list, subscription change, OIDC login creation
* Tenant: reconciliation findings, invoice payments, route revocation

Those functions only call `/api/v1/...` on that console. Older screens still use the typed `api()` helper, which rejects a path that belongs to the other console.

Navigation adds **Subscriptions** on the platform console and **Reconciliation** for a tenant manager. Billing can record a payment. Camera operators and managers can revoke route grants. A platform manager can create an identity-provider login.

`VITE_OTHER_CONSOLE_URL` overrides the link to the other console. The local default is port 5173 for the tenant console and 5174 for the platform console.

The two consoles are not separate npm workspaces. They already build from one package and two modes, which matches the current Vite config.
