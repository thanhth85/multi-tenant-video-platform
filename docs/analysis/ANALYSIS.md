# Business analysis

This analysis follows the [requirements](../requirements/REQUIREMENTS.md). Full data rules are in the [database design](../database/DATABASE_DESIGN.md).

## Main use cases

### Sign-in

1. The user opens the correct console and submits a username or email with a password.
2. That console's API looks up the account in its own database and accepts exactly one matching row.
3. Status must be Active. The API asks Keycloak to check the password, then checks that the token subject matches the stored subject.
4. The browser keeps the access token and the refresh token. On the local realm the access token lasts 3600 seconds. Refresh runs about 60 seconds before expiry.

Failure results:

| Situation | Console | Message |
| --- | --- | --- |
| No account on this console | Platform | No platform account uses that username or email. Tenant users sign in on the Tenant Console. |
| No account on this console | Tenant | No tenant account uses that username or email. Platform users sign in on the Platform Console. |
| Account exists but is not Active | Both | This account is inactive, blocked, or deleted, so it cannot sign in. |
| Wrong password | Both | That password does not match this username. |
| Keycloak does not answer | Both | Sign-in is unavailable. Try again in a moment. |

Username `viewer` is a tenant account. Signing in with that username on the Platform Console returns the "no platform account" message, even when the realm-file password is correct.

### Create an account and change status

A platform manager creates a platform manager or operator in CommonDB and creates the Keycloak user with attribute `console=platform`. Creating or editing a platform manager, and any change to the network list, is also checked against the caller IP. Operator and tenant-manager actions are not IP-checked.

Creating a tenant manager writes `tenant_manager_profiles` and queues outbox event `account.status`. The provisioner writes a manager membership on TenantDB. Later status changes use the same event, because no process opens both databases.

A tenant manager creates an operator, viewer, or billing user directly on TenantDB and grants the ticked sites. Delete sets `status = -1` and keeps the row. The Keycloak user is disabled when status is not Active. If disabling Keycloak fails, the database still blocks sign-in.

### Tenant address

`console_url(base, slug)` in `backend/platform/api/v1/accounts.py`:

- `https://{slug}.example.com` with slug `demo-a` becomes `https://demo-a.example.com`.
- `http://127.0.0.1:5173` becomes `http://127.0.0.1:5173/t/demo-a`.

After sign-in, the Tenant Console replaces the browser address with `/t/{slug}` for the selected tenant.

### Sites on the member form

"Sites this person can open" lists the sites the tenant manager holds. Each ticked box is a site the new member can use for cameras. "Demo site", "File publisher fixtures", and "Restricted demo site" are sample site names of tenant `demo-a`. They are not a separate screen. The restricted site shows denial inside the same tenant.

## Settled analysis rules

- Passwords are never written to Postgres.
- A username is unique in Keycloak. Pattern `^[a-z][a-z0-9._-]{1,62}$`. Tenant slug `^[a-z0-9][a-z0-9-]{2,62}$`.
- Soft delete keeps the username. The same username cannot be created again while the record is not deleted.
- UI notices use color: error red, warning amber, success green, info blue. The request id is a secondary line, not part of the main sentence.
