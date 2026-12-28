# Requirements — multi-tenant video platform

This document describes the requirements of the running build (v0.4, including account management in the consoles). Detailed operating targets are in the [SLO](../SLO.md). The data diagram is in the [database design](../database/DATABASE_DESIGN.md).

## Actors

| Actor | Console | What they can do |
| --- | --- | --- |
| Platform manager | Platform, port 5174 | Create platform managers, platform operators, and tenant managers, and change their status. Assign tenants to operators. Edit the Tenant Console address and the networks allowed to create a platform manager. Provision a new tenant. |
| Platform operator | Platform, port 5174 | See only tenant managers of assigned tenants. Activate, deactivate, or block them. Cannot create or delete them. |
| Tenant manager | Tenant, port 5173 | Create operators, viewers, and billing users for sites they hold. Change those people's status. Cannot create another tenant manager or change their own status. |
| Tenant operator | Tenant | View and control cameras, live video, playback, and alerts in granted sites. |
| Tenant viewer | Tenant | View video and camera health in granted sites. |
| Tenant billing | Tenant | View usage and invoices for granted sites. Cannot view video. |

A person belongs to one console. A platform manager cannot sign in to the Tenant Console. A tenant user cannot sign in to the Platform Console.

## Functional requirements

1. Sign in with a username or email and a password. Passwords exist only in Keycloak. CommonDB and TenantDB store username, email, status, and subject.
2. Account status: 1 Active, 2 Inactive, 3 Blocked, −1 Deleted. The UI shows words, not numbers. Only Active accounts can sign in. A deleted username stays reserved.
3. Nobody changes their own status.
4. Creating an account generates a one-time password. If `SMTP_HOST` is set, the password is emailed. Otherwise it is shown once on screen and is not written to logs.
5. Email is required when creating an account, because the Keycloak profile requires email, first name, and last name.
6. A platform manager can create or edit a platform manager, and can edit the network list, only when the API caller address is in `platform_ip_allowlist`. An empty list blocks creating a platform manager. Local and private ranges are seeded for a development machine.
7. The Tenant Console address is a configuration string. If it contains `{slug}`, that placeholder is replaced. Otherwise `/t/{slug}` is appended. The default is `http://127.0.0.1:5173`.
8. The Tenant Console reads `/t/{slug}` and selects the signed-in person's active tenant.
9. When creating a member, the tenant manager ticks sites. The member can open only those sites.
10. Creating a tenant still goes through the CommonDB outbox, then the provisioner writes TenantDB. The tenant is usable only after activation.

## Non-functional requirements

The figures below are design targets in the [SLO](../SLO.md). They are not production measurements.

| Signal | Initial target |
| --- | --- |
| Control API | 99.9% per month |
| First playable frame | p95 under 3 seconds on supported networks and browsers |
| Usage metering | p99 reconciliation delay under 15 minutes |
| Recorded video | 99.999% of acknowledged segments remain readable |

The single-host Compose stack is an integration environment. It is not evidence for 100 tenants or hundreds of thousands of cameras. See [capacity](../CAPACITY_AND_PRICING.md).

## Out of scope

Real payments, a database per tenant, DNS and certificates for a custom domain, and Alertmanager are not in the product. A new domain is only an address string that an operator points at the Tenant Console.
