# Solution architecture

The decisions below are accepted. The original reasons are in [ADR 0001](../adr/0001-control-plane.md) and [ADR 0002](../adr/0002-two-databases.md).

## Problem

Many organizations share one video platform, but one organization's cameras, recordings, and invoices must not be readable by another. The platform operations team needs to create tenants and assign administrators without receiving video access.

## Choices

| Decision | Approach | Consequence |
| --- | --- | --- |
| Separate platform authority from tenant authority | Two consoles, two APIs, two OIDC audiences (`platform-api`, `tenant-api`) | A token from one console is rejected by the other API. |
| Two databases | CommonDB holds platform identity, tenants, sites, plans, and the outbox. TenantDB holds membership, cameras, media, policy, usage, and invoices. | No cross-database join. Sync uses an event id and can be retried. |
| Video does not pass through the Python API | MediaMTX and FFmpeg carry the stream. The API grants access and stores metadata. | The API does not decode every channel. |
| Passwords stay in Keycloak | The databases store subject, username, email, and status. | Losing a database does not expose passwords. Sign-in still checks status before returning a token to the browser. |
| Tenant-manager status reaches TenantDB through the outbox | Event kind `account.status` | The provisioner is the only process that writes a manager membership from the platform side. |
| Console address is configuration | String `tenant_console_base`, with or without `{slug}` | Changing the domain does not require a code change. DNS and TLS are pointed by the operator. |

## Tenant creation flow

1. The Platform API writes the tenant, the site, and one `site.provision` outbox row in one CommonDB transaction.
2. The dispatcher reads CommonDB and POSTs to the private provisioner, with a secret.
3. The provisioner writes the TenantDB inbox. A repeated event id is ignored.
4. The site and tenant become `active` only after the activation event. Until then the Tenant Console does not open that tenant.

A plan change uses the same path with kind `subscription.change`.

## What this design does not do

There is no distributed transaction between the two Postgres instances. If an acknowledgement is lost after TenantDB has written, the same event id is sent again. This build does not shard the database per tenant. Redis only limits short-lived route issuance. It is not the source of truth.
