# Database design

The product uses two PostgreSQL 17.6 databases. Nothing joins them, and there is no foreign key from one database to the other. This page is the logical ERD, the physical schema, and the normalized table catalog for the SQL in [`database/commondb/schema.sql`](../../database/commondb/schema.sql) and [`database/tenantdb/schema.sql`](../../database/tenantdb/schema.sql). Cardinality below is the cardinality the keys allow. Provisioning usually inserts the first site, membership, grant, policy, and balance together; the keys still allow those children to be absent.

| Database | Process logins | What it owns |
| --- | --- | --- |
| CommonDB (`common`) | `platform_api` (function EXECUTE only), `common_dispatcher` | Plans, tenant and site identity, platform users and assignments, audit, operations, outbox, report rollups |
| TenantDB (`tenant`) | `tenant_api`, `media_runtime`, `tenant_worker` (BYPASSRLS), `tenant_provisioner` (function EXECUTE only) | Memberships, cameras, media metadata, usage, invoices, payments, route cutoffs, reconciliation findings |

`plans`, `tenants`, and `sites` exist in both databases with the same columns. CommonDB is canonical. TenantDB holds a projection applied by `tenant_apply_provision`, keyed by the outbox event id in `provision_inbox`. `source_version` decides which projection wins. [`ADR 0002`](../adr/0002-two-databases.md) records why the copy is not a join.

```mermaid
flowchart LR
  plansC["CommonDB plans, tenants, sites"] --> outbox["platform_outbox"]
  outbox -->|"site.provision, site.activate, subscription.change"| inbox["provision_inbox"]
  inbox --> plansT["TenantDB plans, tenants, sites"]
  health["TenantDB cameras and camera_health"] -->|"tenant_report_rollups()"| rollup["CommonDB tenant_report_rollups"]
```

`platform_api` cannot `SELECT` tenant tables. Reconciliation findings and payments stay in TenantDB, so the platform API does not read them.

## How to read the diagrams

| Mark on one side of a relationship | Cardinality |
| --- | --- |
| two vertical bars | exactly one |
| a bar and a circle | zero or one |
| a circle and a brace | zero or more |

`PK`, `FK`, and `UK` on an attribute mark a primary key, a foreign key, or a unique constraint. A column can be more than one of those.

An `n—n` relationship is drawn as two `1—n` links into a junction table. Inside one database that junction is `platform_tenant_assignments` or `tenant_site_grants`.

Unless a key says `ON DELETE CASCADE`, PostgreSQL uses `ON DELETE NO ACTION`. The only cascade is `tenant_site_grants` → `tenant_memberships`. A primary key or `UNIQUE` constraint creates its own unique btree index. The named indexes below are the extra `CREATE INDEX` statements.

## Normalization

Each database is in third normal form. Three copies are deliberate read models, not a second place to edit the same fact.

**1NF.** Repeating groups are rows.

- Cameras are rows in `cameras`, not a list of columns on `sites`.
- Operator access is `platform_tenant_assignments`, not an array on `platform_users`.
- Site access is `tenant_site_grants`, not an array on `tenant_memberships`.
- Each stored object is a `recordings` row. Each meter tick is a `usage_events` row. `usage_balances` keeps the running total; it does not replace the event rows.
- `invoices.snapshot` is one `jsonb` value, the frozen statement for that month. The meter lines stay in `usage_events`, so a later event does not rewrite a closed invoice.

**2NF.** Attributes on a composite key depend on the whole key.

- Plan limits and price depend on `(code, version)`. A new commercial version is a new row. Callers treat a published version as immutable.
- Policy mode and retention depend on `(tenant_id, version)`.
- `granted_by` depends on the assignment `(subject, tenant_id)` or the grant `(tenant_id, subject, site_id)`, not on the subject alone.

**3NF.** Facts that describe another entity live on that entity.

- A tenant stores `plan_code` and `plan_version`. Camera limit, retention cap, included hot storage, and monthly price live on `plans`.
- Camera configuration stays on `cameras`. Latest liveness is `camera_health` (one to zero-or-one). The publish secret is `publisher_credentials`. Media placement is `camera_assignments`. Those rows change on a different clock from the camera definition.
- Site name lives on `sites`. Camera rows store `site_id`.

**Copies that are not a second source of truth.**

- `tenant_report_rollups` stores counts taken from TenantDB. CommonDB has no camera table, so the counts are not derivable there. `measured_at` is the poll time. The console treats an old `measured_at` as stale.
- `usage_balances` is the maintained sum of `usage_events` deltas. `reconciliation_findings` compares that sum with the balance and with ready recording bytes.
- TenantDB `plans`, `tenants`, and `sites` are updated only by the provisioner, and only when `source_version` moves forward.

## Logical ERD

### CommonDB

Platform identity, canonical tenant and site, the provisioning outbox, and the copied health counts. `platform_audit_events.subject` is plain text. It has no foreign key to `platform_users`.

```mermaid
erDiagram
  plans ||--o{ tenants : "plan version"
  tenants ||--o{ sites : "has"
  tenants ||--o| tenant_report_rollups : "copied counts"
  platform_users ||--o{ platform_tenant_assignments : "operator grant"
  tenants ||--o{ platform_tenant_assignments : "assigned to"
  tenants ||--o{ platform_operations : "tracks"
  sites |o--o{ platform_operations : "optional site"
  platform_operations ||--o{ platform_outbox : "emits"
  plans {
    text code PK
    int version PK
    int camera_limit
    int max_retention_days
    numeric monthly_usd
  }
  tenants {
    uuid id PK
    text slug UK
    text plan_code FK
    int plan_version FK
    text status
    bigint source_version
  }
  sites {
    uuid id PK
    uuid tenant_id FK
    text name
    text status
    bigint source_version
  }
  platform_users {
    text subject PK
    smallint role
  }
  platform_tenant_assignments {
    text subject PK, FK
    uuid tenant_id PK, FK
    text granted_by
  }
  platform_operations {
    uuid id PK
    uuid tenant_id FK
    uuid site_id FK
    text kind
    text status
  }
  platform_outbox {
    uuid id PK
    uuid operation_id FK
    text kind
    jsonb payload
    timestamptz delivered_at
  }
  tenant_report_rollups {
    uuid tenant_id PK, FK
    bigint registered
    bigint online
    timestamptz measured_at
  }
  platform_audit_events {
    bigint id PK
    text subject
    text action
    timestamptz occurred_at
  }
```

`platform_users` and `tenants` are many-to-many through `platform_tenant_assignments`. Role `1` (Manager) has no assignment rows and can see every tenant. Role `2` (Operator) sees only assigned tenants. `platform_operations.site_id` is null for `subscription.change`, so a site is zero or one on that side.

### TenantDB identity and access

The projection of plans, tenants, and sites, plus membership and policy. There is no local user table. `subject` is the OIDC identifier.

```mermaid
erDiagram
  plans ||--o{ tenants : "plan version"
  tenants ||--o{ sites : "has"
  tenants ||--o{ tenant_memberships : "member"
  tenant_memberships ||--o{ tenant_site_grants : "granted"
  sites ||--o{ tenant_site_grants : "opened to"
  tenants ||--o{ tenant_policies : "versioned policy"
  tenants ||--o| usage_balances : "running total"
  plans {
    text code PK
    int version PK
    int camera_limit
    numeric monthly_usd
  }
  tenants {
    uuid id PK
    text slug UK
    text status
    bigint source_version
  }
  sites {
    uuid id PK
    uuid tenant_id FK
    text name
    text status
  }
  tenant_memberships {
    uuid tenant_id PK, FK
    text subject PK
    smallint role
  }
  tenant_site_grants {
    uuid tenant_id PK, FK
    text subject PK, FK
    uuid site_id PK, FK
  }
  tenant_policies {
    uuid tenant_id PK, FK
    int version PK
    text record_mode
    int retention_days
  }
  usage_balances {
    uuid tenant_id PK, FK
    bigint hot_bytes
    bigint archive_bytes
  }
```

A membership and a site are many-to-many through `tenant_site_grants`. Both foreign keys include `tenant_id`, so a grant cannot point at another tenant's member or site. Role `1` Manager, `2` Operator, `3` Viewer, `4` Billing. Billing does not receive a video role; invoice reads go through `tenant_all_sites`.

`provision_inbox` is not on this drawing. It has no tenant column and no foreign key. Its primary key is the event id from CommonDB.

### TenantDB cameras and media

```mermaid
erDiagram
  tenants ||--o{ cameras : "owns"
  sites |o--o{ cameras : "optional site"
  sites ||--o{ gateway_agents : "connector"
  cameras ||--o| camera_health : "latest state"
  cameras ||--o| publisher_credentials : "publish secret"
  cameras ||--o| camera_assignments : "placement"
  media_nodes ||--o{ camera_assignments : "serves"
  cameras ||--o| route_cutoffs : "token cutoff"
  cameras ||--o{ camera_events : "status log"
  cameras ||--o{ recording_events : "event window"
  cameras ||--o{ recordings : "object"
  cameras |o--o{ alerts : "optional camera"
  tenants ||--o{ alerts : "owns"
  cameras {
    uuid id PK
    uuid tenant_id FK
    uuid site_id FK
    text stream_path UK
    int target_fps
    timestamptz deleted_at
  }
  camera_health {
    uuid camera_id PK, FK
    uuid tenant_id FK
    text state
    timestamptz reported_at
  }
  publisher_credentials {
    uuid camera_id PK, FK
    bytea secret_hash
    bool enabled
  }
  camera_assignments {
    uuid camera_id PK, FK
    text node_id FK
    bigint epoch
    timestamptz lease_until
  }
  media_nodes {
    text id PK
    text webrtc_base
    int capacity
    bool active
  }
  route_cutoffs {
    uuid tenant_id PK, FK
    uuid camera_id PK, FK
    timestamptz revoked_at
  }
  recordings {
    uuid id PK
    uuid camera_id FK
    text object_key
    bigint size_bytes
    text state
  }
```

`cameras.site_id` may be null. The composite foreign key `(tenant_id, site_id)` is not checked when `site_id` is null (`MATCH SIMPLE`). `camera_events.camera_id` and, in the next diagram, `usage_events.camera_id` reference `cameras(id)` only. The other camera children use `(tenant_id, camera_id) → cameras(tenant_id, id)`, which also forces the same tenant. `media_nodes` has no `tenant_id`.

`deleted_at` is a soft delete. The partial unique index on `(tenant_id, source_url)` applies only while `deleted_at` is null, so a removed camera does not block a new one with the same URL.

### TenantDB usage, recording, and billing

`recordings` is the same table as in the camera diagram. It is repeated here because it also depends on `tenant_policies`.

```mermaid
erDiagram
  tenants ||--o{ tenant_policies : "versions"
  tenant_policies ||--o{ usage_events : "rated by"
  tenant_policies ||--o{ recordings : "retention rule"
  tenants ||--o{ usage_events : "metered"
  cameras |o--o{ usage_events : "optional camera"
  cameras ||--o{ recordings : "object"
  tenants ||--o| usage_balances : "aggregate"
  tenants ||--o{ invoices : "closed month"
  invoices ||--o{ invoice_payments : "settled by"
  tenants ||--o{ invoice_payments : "records"
  tenants ||--o{ reconciliation_findings : "daily drift"
  tenants ||--o{ audit_events : "actor log"
  usage_events {
    bigint id PK
    uuid tenant_id FK
    text event_key
    uuid camera_id FK
    int policy_version FK
    bigint egress_bytes
  }
  usage_balances {
    uuid tenant_id PK, FK
    bigint hot_bytes
    bigint archive_bytes
  }
  recordings {
    uuid id PK
    uuid camera_id FK
    text object_key UK
    int policy_version FK
    timestamptz retention_until
    bool legal_hold
  }
  invoices {
    uuid id PK
    uuid tenant_id FK
    text month UK
    numeric amount_usd
    jsonb snapshot
  }
  invoice_payments {
    uuid id PK
    uuid tenant_id FK
    uuid invoice_id FK
    text idempotency_key UK
    numeric amount_usd
  }
  reconciliation_findings {
    bigint id PK
    uuid tenant_id FK
    text kind
    date found_on
  }
```

`invoice_payments.invoice_id` references `invoices(id)` and does not include `tenant_id`. The payment's own `tenant_id` is a separate foreign key. Uniqueness of the idempotency key is per tenant, `(tenant_id, idempotency_key)`.

## Physical schema

Column nullability, defaults, keys, checks, and indexes match the bootstrap SQL, including the `ALTER` at the bottom of the CommonDB script (`platform_operations.site_id` is nullable, and `platform_outbox.kind` allows `subscription.change`).

### Shared shape: `plans`, `tenants`, `sites`

Defined in both databases. Rows are not the same physical rows. CommonDB is written by platform functions. TenantDB is written by `tenant_apply_provision`.

#### `plans`

Sellable plan version. Seeded with `standard`, `business`, and `enterprise` at version `1`. A version's limits are the attributes of the key `(code, version)`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| code | text | NOT NULL | — |
| version | integer | NOT NULL | — |
| camera_limit | integer | NOT NULL | — |
| max_retention_days | integer | NOT NULL | — |
| hot_included_tb | numeric | NOT NULL | — |
| monthly_usd | numeric | NOT NULL | — |

- Primary key `(code, version)`. That unique index is the lookup. There is no secondary index. The table stays small and is read by the whole key.
- No `CHECK` on the numeric limits. Callers pass the canonical plan row through the outbox payload.

#### `tenants`

Canonical tenant in CommonDB. Projection in TenantDB. `status` stays `provisioning` until `site.activate` is applied.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| slug | text | NOT NULL | — |
| plan_code | text | NOT NULL | — |
| plan_version | integer | NOT NULL | — |
| created_at | timestamptz | NOT NULL | `now()` |
| status | text | NOT NULL | `'provisioning'` |
| source_version | bigint | NOT NULL | `0` |

- Primary key `(id)`. Unique `(slug)`.
- Foreign key `(plan_code, plan_version) → plans(code, version)`.
- `CHECK (status IN ('provisioning','active','suspended'))`.
- No secondary index on `(plan_code, plan_version)`. Reads are by `id` or `slug`.

#### `sites`

A named site inside one tenant. `UNIQUE (tenant_id, id)` is what lets camera, grant, and gateway foreign keys carry the tenant with the site.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| name | text | NOT NULL | — |
| created_at | timestamptz | NOT NULL | `now()` |
| status | text | NOT NULL | `'provisioning'` |
| source_version | bigint | NOT NULL | `0` |

- Primary key `(id)`. Unique `(tenant_id, id)`. Unique `(tenant_id, name)`.
- Foreign key `tenant_id → tenants(id)`.
- `CHECK (status IN ('provisioning','active','suspended'))`.
- `tenant_id` leads both unique indexes, so "sites of this tenant" and "this tenant plus this site id" are indexed. No extra index.

### CommonDB only

#### `platform_users`

Platform Console identity. Role numbers here are not TenantDB role numbers.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| subject | text | NOT NULL | — |
| role | smallint | NOT NULL | — |
| created_by | text | NULL | — |
| granted_at | timestamptz | NOT NULL | `now()` |

- Primary key `(subject)`.
- `CHECK (role IN (1, 2))`. `1` Manager, `2` Operator.
- `created_by` has no foreign key.

#### `platform_tenant_assignments`

Junction for the operator ↔ tenant many-to-many. A manager is not a row here.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| subject | text | NOT NULL | — |
| tenant_id | uuid | NOT NULL | — |
| granted_by | text | NOT NULL | — |
| granted_at | timestamptz | NOT NULL | `now()` |

- Primary key `(subject, tenant_id)`.
- Foreign key `subject → platform_users(subject)`.
- Foreign key `tenant_id → tenants(id)`.
- Index `platform_tenant_assignments_tenant_idx` on `(tenant_id)`. The primary key leads with `subject`, which serves "tenants for this operator". The extra index serves "operators for this tenant", which is what `platform_tenant_stats` joins.

#### `platform_audit_events`

Append-only platform audit. Platform functions insert it. No current function reads it by subject or time.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | bigint | NOT NULL | `GENERATED ALWAYS AS IDENTITY` |
| subject | text | NOT NULL | — |
| action | text | NOT NULL | — |
| occurred_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`.
- No foreign key and no secondary index. An index on `subject` or `occurred_at` would matter only if a read path filtered or sorted on those columns.

#### `tenant_report_rollups`

One row per tenant. Counts are copied from TenantDB. They are not maintained by a trigger on CommonDB.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| registered | bigint | NOT NULL | `0` |
| online | bigint | NOT NULL | `0` |
| offline | bigint | NOT NULL | `0` |
| reconnecting | bigint | NOT NULL | `0` |
| unknown | bigint | NOT NULL | `0` |
| measured_at | timestamptz | NULL | — |

- Primary key `(tenant_id)`. Foreign key `tenant_id → tenants(id)`.
- `CHECK (registered >= 0 AND online >= 0 AND offline >= 0 AND reconnecting >= 0 AND unknown >= 0)`.
- `measured_at` stays null until the first successful poll.

#### `platform_operations`

Durable result the Platform Console polls. `platform_operation(id)` reads by primary key.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| site_id | uuid | NULL | — |
| kind | text | NOT NULL | — |
| status | text | NOT NULL | `'provisioning'` |
| attempts | integer | NOT NULL | `0` |
| last_error | text | NULL | — |
| created_at | timestamptz | NOT NULL | `now()` |
| updated_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `site_id → sites(id)`. It does not include `tenant_id`, so the schema does not require `sites.tenant_id` to equal `platform_operations.tenant_id`. `site_id` is null for `subscription.change`.
- `CHECK (status IN ('provisioning','active','failed'))`.
- `kind` has no check. Current writers insert `tenant.create`, `site.create`, and `subscription.change`.
- No secondary index. The read path is the primary key. `tenant_id` and `site_id` are not leading columns of an index; that would matter for a list-by-tenant query or for a parent delete, which this schema does not do.

#### `platform_outbox`

At-least-once events for the dispatcher. The dispatcher claims one undelivered row and does not open TenantDB.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| operation_id | uuid | NOT NULL | — |
| kind | text | NOT NULL | — |
| payload | jsonb | NOT NULL | — |
| delivered_at | timestamptz | NULL | — |
| attempts | integer | NOT NULL | `0` |
| next_attempt_at | timestamptz | NOT NULL | `now()` |
| lease_until | timestamptz | NULL | — |
| last_error | text | NULL | — |
| created_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`. Foreign key `operation_id → platform_operations(id)`.
- Named check `platform_outbox_kind_check`: `kind IN ('site.provision','site.activate','subscription.change')`.
- Partial index `platform_outbox_pending` on `(next_attempt_at) WHERE delivered_at IS NULL`. Delivered history stays out of the index. `claim()` also requires `lease_until` to be null or in the past and orders by `created_at, id`. The partial index matches the pending predicate. It does not include `lease_until` or `created_at`.
- `operation_id` has no secondary index. Ack and retry update the row by `id`.

### TenantDB only

TenantDB forces row level security on the tenant-owned tables. `plans`, `media_nodes`, and `provision_inbox` do not have a tenant policy: plans are the shared catalog, media nodes are cluster-wide, and the inbox is the provisioner's idempotency log. RLS is authorization. It is not a substitute for a foreign key.

#### `tenant_memberships`

One subject in one tenant, with one role.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| subject | text | NOT NULL | — |
| role | smallint | NOT NULL | — |

- Primary key `(tenant_id, subject)`. Foreign key `tenant_id → tenants(id)`.
- `CHECK (role IN (1, 2, 3, 4))`. `1` Manager, `2` Operator, `3` Viewer, `4` Billing.
- Index `tenant_memberships_subject_idx` on `(subject)`. The primary key already serves "members of this tenant". This index serves "tenants for this subject".

#### `tenant_site_grants`

Junction of a membership and a site.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| subject | text | NOT NULL | — |
| site_id | uuid | NOT NULL | — |
| granted_by | text | NOT NULL | — |
| granted_at | timestamptz | NOT NULL | `now()` |

- Primary key `(tenant_id, subject, site_id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, subject) → tenant_memberships(tenant_id, subject)` `ON DELETE CASCADE`.
- Foreign key `(tenant_id, site_id) → sites(tenant_id, id)`.
- Index `tenant_site_grants_site_idx` on `(tenant_id, site_id)`. The primary key leads with `(tenant_id, subject)`, which is the "sites for this member" lookup. The extra index is "members for this site".

#### `gateway_agents`

Site connector. The API loads one agent with `WHERE tenant_id = ? AND id = ?`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| site_id | uuid | NOT NULL | — |
| secret_hash | bytea | NOT NULL | — |
| enabled | boolean | NOT NULL | `true` |
| last_seen | timestamptz | NULL | — |
| status | text | NOT NULL | `'unknown'` |

- Primary key `(id)`. That index serves the heartbeat lookup; `tenant_id` is an extra predicate on the same row.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, site_id) → sites(tenant_id, id)`.
- `status` has no check.
- No secondary index on `(tenant_id, site_id)`. A list of agents for a site is not a current query.

#### `cameras`

Camera definition. Health, credentials, and placement are other tables.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| name | text | NOT NULL | — |
| source_url | text | NOT NULL | — |
| site_id | uuid | NULL | — |
| stream_path | text | NOT NULL | — |
| target_fps | integer | NOT NULL | `30` |
| width | integer | NOT NULL | `640` |
| height | integer | NOT NULL | `360` |
| config_revision | integer | NOT NULL | `1` |
| created_at | timestamptz | NOT NULL | `now()` |
| deleted_at | timestamptz | NULL | — |

- Primary key `(id)`. Unique `(tenant_id, id)`. Unique `(stream_path)` across the whole database, not per tenant.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, site_id) → sites(tenant_id, id)`, skipped when `site_id` is null.
- `CHECK (target_fps BETWEEN 1 AND 30)`.
- `CHECK (width BETWEEN 160 AND 1920)`.
- `CHECK (height BETWEEN 90 AND 1080)`.
- Unique index `cameras_active_source_idx` on `(tenant_id, source_url) WHERE deleted_at IS NULL`. Two live cameras in one tenant cannot share a source URL. A deleted row does not hold the URL.
- Index `cameras_tenant_idx` on `(tenant_id, id)`. The unique constraint `(tenant_id, id)` already indexes the same columns. The camera list filters `tenant_id` and `deleted_at IS NULL`.
- Partial index `cameras_site_idx` on `(tenant_id, site_id) WHERE deleted_at IS NULL`. This matches the live camera list when a site is selected. Deleted rows are outside the index on purpose.

#### `camera_health`

Latest liveness for one camera. One to zero-or-one.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| camera_id | uuid | NOT NULL | — |
| tenant_id | uuid | NOT NULL | — |
| state | text | NOT NULL | — |
| detail | text | NOT NULL | `''` |
| reported_at | timestamptz | NOT NULL | `now()` |

- Primary key `(camera_id)`. Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`.
- `CHECK (state IN ('connected','disconnected','reconnecting','decoder_stalled'))`.
- Index `camera_health_tenant_idx` on `(tenant_id, state, reported_at)`. Health summaries group by tenant and compare `state` with `reported_at`. The primary key still serves the join from `cameras.id`.

#### `publisher_credentials`

Publish secret for one camera. One to zero-or-one.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| camera_id | uuid | NOT NULL | — |
| tenant_id | uuid | NOT NULL | — |
| secret_hash | bytea | NOT NULL | — |
| enabled | boolean | NOT NULL | `true` |
| created_at | timestamptz | NOT NULL | `now()` |

- Primary key `(camera_id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`.
- Point reads use `camera_id`. There is no secondary index on `tenant_id`.

#### `camera_events`

Append-only camera status log.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | bigint | NOT NULL | `GENERATED ALWAYS AS IDENTITY` |
| tenant_id | uuid | NOT NULL | — |
| camera_id | uuid | NOT NULL | — |
| status | text | NOT NULL | — |
| detail | text | NOT NULL | — |
| occurred_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `camera_id → cameras(id)`. This does not include `tenant_id`, unlike `camera_health` and `recordings`.
- `status` has no check.
- Index `camera_events_tenant_idx` on `(tenant_id, occurred_at DESC)`.
- The events API reads `WHERE tenant_id = ? AND camera_id = ? ORDER BY id DESC`. `camera_id` is not a leading index column, and the sort key is `id`, not `occurred_at`. The existing index serves a tenant time scan. It does not match that camera page exactly.

#### `tenant_policies`

Immutable policy version for one tenant. Recordings and usage events point at the version they were rated under.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| version | integer | NOT NULL | — |
| record_mode | text | NOT NULL | — |
| retention_days | integer | NOT NULL | — |
| effective_at | timestamptz | NOT NULL | `now()` |
| created_by | text | NOT NULL | — |

- Primary key `(tenant_id, version)`. Foreign key `tenant_id → tenants(id)`.
- `CHECK (record_mode IN ('continuous','event'))`.
- `CHECK (retention_days > 0)`.

#### `usage_events`

One meter line. Idempotent on `(tenant_id, event_key)`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | bigint | NOT NULL | `GENERATED ALWAYS AS IDENTITY` |
| tenant_id | uuid | NOT NULL | — |
| event_key | text | NOT NULL | — |
| camera_id | uuid | NULL | — |
| occurred_at | timestamptz | NOT NULL | — |
| hot_delta_bytes | bigint | NOT NULL | `0` |
| archive_delta_bytes | bigint | NOT NULL | `0` |
| egress_bytes | bigint | NOT NULL | `0` |
| policy_version | integer | NOT NULL | — |
| ingested_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`. Unique `(tenant_id, event_key)`. The usage ingest looks up that unique pair before inserting.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `camera_id → cameras(id)`, nullable, and not composite with `tenant_id`.
- Foreign key `(tenant_id, policy_version) → tenant_policies(tenant_id, version)`.
- `CHECK (egress_bytes >= 0)`.
- `hot_delta_bytes` and `archive_delta_bytes` have no `>= 0` check. They are deltas and may be negative. The non-negative rule is on `usage_balances`.
- Index `usage_events_tenant_time_idx` on `(tenant_id, occurred_at, id)`. Invoice and usage reads filter `tenant_id` and `occurred_at`. Reconciliation sums by `tenant_id`, which is the leading column.

#### `usage_balances`

One running total per tenant. One to zero-or-one. Provisioning inserts the zero row.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| hot_bytes | bigint | NOT NULL | `0` |
| archive_bytes | bigint | NOT NULL | `0` |
| last_storage_event_at | timestamptz | NULL | — |

- Primary key `(tenant_id)`. Foreign key `tenant_id → tenants(id)`.
- `CHECK (hot_bytes >= 0)` and `CHECK (archive_bytes >= 0)`.

#### `recording_events`

Requested recording window. This is not the stored object. The object is `recordings`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| camera_id | uuid | NOT NULL | — |
| starts_at | timestamptz | NOT NULL | — |
| ends_at | timestamptz | NOT NULL | — |
| kind | text | NOT NULL | — |
| created_by | text | NOT NULL | — |

- Primary key `(id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`.
- `CHECK (ends_at > starts_at)`.
- `kind` has no check. The API limits length before insert.
- Index `recording_events_window_idx` on `(tenant_id, camera_id, starts_at, ends_at)` for a window lookup on one camera.

#### `recordings`

One object in MinIO. The byte size and the time range are columns, not a nested document.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| camera_id | uuid | NOT NULL | — |
| object_key | text | NOT NULL | — |
| sha256 | text | NOT NULL | — |
| size_bytes | bigint | NOT NULL | — |
| starts_at | timestamptz | NOT NULL | — |
| ends_at | timestamptz | NOT NULL | — |
| policy_version | integer | NOT NULL | — |
| retention_until | timestamptz | NOT NULL | — |
| legal_hold | boolean | NOT NULL | `false` |
| state | text | NOT NULL | `'ready'` |
| created_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`. Unique `(tenant_id, object_key)`. The recorder uses that pair to skip an object it already stored.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`.
- Foreign key `(tenant_id, policy_version) → tenant_policies(tenant_id, version)`.
- `CHECK (size_bytes > 0)`.
- `CHECK (ends_at > starts_at)`.
- `CHECK (state IN ('ready','deleted'))`.
- Index `recordings_time_idx` on `(tenant_id, camera_id, starts_at DESC)`. The playback list orders by `starts_at DESC` and can filter one `camera_id`. A list of every camera in the tenant can use the `tenant_id` prefix; the index order is then per camera, not one global `starts_at` sequence.
- Partial index `recordings_expiry_idx` on `(retention_until) WHERE state = 'ready' AND NOT legal_hold`. The retention worker deletes with that exact predicate and orders by `retention_until`. Held and already deleted rows stay out of the index.

#### `alerts`

Tenant alert. `camera_id` may be null for a tenant-wide alert.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | bigint | NOT NULL | `GENERATED ALWAYS AS IDENTITY` |
| tenant_id | uuid | NOT NULL | — |
| camera_id | uuid | NULL | — |
| kind | text | NOT NULL | — |
| detail | text | NOT NULL | — |
| event_key | text | NULL | — |
| occurred_at | timestamptz | NOT NULL | `now()` |
| acknowledged_at | timestamptz | NULL | — |

- Primary key `(id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`. When `camera_id` is null the foreign key is not checked.
- `kind` has no check.
- Index `alerts_tenant_idx` on `(tenant_id, occurred_at DESC)`. The alerts API filters `tenant_id` and orders by `id DESC`, so the index matches the tenant filter and not the sort key.
- Unique index `alerts_dedupe_idx` on `(tenant_id, event_key) WHERE event_key IS NOT NULL`. Rows without an event key are not deduped.

#### `invoices`

Closed month. `snapshot` is the frozen statement. Line-level usage remains in `usage_events`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| month | text | NOT NULL | — |
| amount_usd | numeric | NOT NULL | — |
| snapshot | jsonb | NOT NULL | — |
| closed_at | timestamptz | NOT NULL | `now()` |
| closed_by | text | NOT NULL | — |

- Primary key `(id)`. Unique `(tenant_id, month)`.
- Foreign key `tenant_id → tenants(id)`.
- `amount_usd` has no `>= 0` check.

#### `audit_events`

Tenant audit visible to the acting subject under RLS.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | bigint | NOT NULL | `GENERATED ALWAYS AS IDENTITY` |
| tenant_id | uuid | NOT NULL | — |
| actor | text | NOT NULL | — |
| action | text | NOT NULL | — |
| target | text | NOT NULL | — |
| detail | jsonb | NOT NULL | `'{}'` |
| occurred_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`. Foreign key `tenant_id → tenants(id)`.
- Index `audit_events_tenant_time_idx` on `(tenant_id, occurred_at DESC)` for a tenant timeline.

#### `media_nodes`

Cluster media node. No tenant column and no row level security.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | text | NOT NULL | — |
| webrtc_base | text | NOT NULL | — |
| capacity | integer | NOT NULL | — |
| active | boolean | NOT NULL | `true` |
| last_seen | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`.
- `CHECK (capacity > 0)`.

#### `camera_assignments`

Current media placement of one camera. One to zero-or-one. The route API reads `tenant_id` plus `camera_id` and joins `media_nodes` on `node_id`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| camera_id | uuid | NOT NULL | — |
| node_id | text | NOT NULL | — |
| epoch | bigint | NOT NULL | `1` |
| lease_until | timestamptz | NOT NULL | — |
| updated_at | timestamptz | NOT NULL | `now()` |

- Primary key `(camera_id)`. That is the route lookup. `tenant_id` is a predicate on the same row.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `node_id → media_nodes(id)`.
- Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`.
- No secondary index on `node_id` or `tenant_id`. The controller reads the whole assignment set when it places cameras.

#### `provision_inbox`

Idempotency log for the provisioner. Same event id and same payload hash return without applying again. A reused event id with a different hash is rejected.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| event_id | uuid | NOT NULL | — |
| kind | text | NOT NULL | — |
| payload_hash | bytea | NOT NULL | — |
| applied_at | timestamptz | NOT NULL | `now()` |

- Primary key `(event_id)`. The caller supplies the CommonDB outbox event id. There is no foreign key across databases.
- No tenant column, no secondary index, no row level security.

#### `route_cutoffs`

Latest revoke time for one camera. A route token is rejected when its `iat` is at or before `revoked_at`.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| tenant_id | uuid | NOT NULL | — |
| camera_id | uuid | NOT NULL | — |
| revoked_at | timestamptz | NOT NULL | `now()` |

- Primary key `(tenant_id, camera_id)`.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `(tenant_id, camera_id) → cameras(tenant_id, id)`.
- The primary key is the revoke and the media-auth lookup. No secondary index.

#### `invoice_payments`

One recorded payment against an invoice. Replay of the same idempotency key returns the existing row.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | uuid | NOT NULL | `gen_random_uuid()` |
| tenant_id | uuid | NOT NULL | — |
| invoice_id | uuid | NOT NULL | — |
| idempotency_key | text | NOT NULL | — |
| amount_usd | numeric | NOT NULL | — |
| method | text | NOT NULL | — |
| external_reference | text | NOT NULL | `''` |
| status | text | NOT NULL | — |
| recorded_by | text | NOT NULL | — |
| recorded_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`. Unique `(tenant_id, idempotency_key)`. The payment write looks up that pair.
- Foreign key `tenant_id → tenants(id)`.
- Foreign key `invoice_id → invoices(id)`. It does not require `invoices.tenant_id` to equal `invoice_payments.tenant_id`.
- `CHECK (amount_usd >= 0)`.
- `CHECK (method IN ('ledger','external'))`.
- `CHECK (status IN ('recorded'))`.
- `invoice_id` is not a leading index column. Listing payments for one invoice would not use the idempotency unique index.

#### `reconciliation_findings`

One finding per tenant, kind, and UTC day.

| Column | Type | Null | Default |
| --- | --- | --- | --- |
| id | bigint | NOT NULL | `GENERATED ALWAYS AS IDENTITY` |
| tenant_id | uuid | NOT NULL | — |
| kind | text | NOT NULL | — |
| expected_bytes | bigint | NOT NULL | — |
| actual_bytes | bigint | NOT NULL | — |
| detail | text | NOT NULL | — |
| found_on | date | NOT NULL | — |
| found_at | timestamptz | NOT NULL | `now()` |

- Primary key `(id)`. Unique `(tenant_id, kind, found_on)`.
- Foreign key `tenant_id → tenants(id)`.
- `kind` has no check. The unique key stops a second finding of the same kind on the same day.

## Table catalog

### CommonDB

| Table | Role | Primary key | Foreign keys and other links |
| --- | --- | --- | --- |
| `plans` | Versioned commercial plan. Limits live here, not on the tenant. | `(code, version)` | Referenced by `tenants (plan_code, plan_version)` |
| `tenants` | Canonical tenant identity, plan pointer, and lifecycle status. | `id` | `(plan_code, plan_version) → plans`. Unique `slug` |
| `sites` | Canonical site inside a tenant. | `id` | `tenant_id → tenants`. Unique `(tenant_id, id)` and `(tenant_id, name)` |
| `platform_users` | Platform Manager or Operator. | `subject` | Role check `(1, 2)`. No child user table |
| `platform_tenant_assignments` | Many-to-many between operators and tenants. | `(subject, tenant_id)` | `subject → platform_users`, `tenant_id → tenants` |
| `platform_audit_events` | Append-only platform audit. | `id` | No foreign key |
| `tenant_report_rollups` | One copied health count per tenant. | `tenant_id` | `tenant_id → tenants`. Counts must be `>= 0` |
| `platform_operations` | Pollable provisioning or subscription operation. | `id` | `tenant_id → tenants`, nullable `site_id → sites(id)` |
| `platform_outbox` | Undelivered and delivered provision events. | `id` | `operation_id → platform_operations`. Kind check on the three event names |

### TenantDB

| Table | Role | Primary key | Foreign keys and other links |
| --- | --- | --- | --- |
| `plans` | Projection of the CommonDB plan version. | `(code, version)` | Same columns as CommonDB. No cross-database foreign key |
| `tenants` | Projection of tenant identity. Active only after `site.activate`. | `id` | `(plan_code, plan_version) → plans` |
| `sites` | Projection of site identity. | `id` | `tenant_id → tenants`. Unique `(tenant_id, id)` and `(tenant_id, name)` |
| `tenant_memberships` | Subject and role inside one tenant. | `(tenant_id, subject)` | `tenant_id → tenants`. Role check `(1, 2, 3, 4)` |
| `tenant_site_grants` | Many-to-many between a membership and a site. | `(tenant_id, subject, site_id)` | Membership FK `ON DELETE CASCADE`. Site FK `(tenant_id, site_id) → sites` |
| `gateway_agents` | Site connector credential and last heartbeat. | `id` | `(tenant_id, site_id) → sites` |
| `cameras` | Camera definition and soft delete. | `id` | `tenant_id → tenants`. Optional `(tenant_id, site_id) → sites`. Unique live `(tenant_id, source_url)`. Unique `stream_path` |
| `camera_health` | Latest connectivity for one camera. | `camera_id` | `(tenant_id, camera_id) → cameras`. State check |
| `publisher_credentials` | Publish secret for one camera. | `camera_id` | `(tenant_id, camera_id) → cameras` |
| `camera_events` | Append-only camera status log. | `id` | `tenant_id → tenants`, `camera_id → cameras(id)` |
| `tenant_policies` | Immutable recording policy version. | `(tenant_id, version)` | `tenant_id → tenants`. Mode and retention checks |
| `usage_events` | Meter line. Idempotent per tenant and event key. | `id` | `tenant_id → tenants`. Nullable `camera_id → cameras(id)`. `(tenant_id, policy_version) → tenant_policies`. Unique `(tenant_id, event_key)` |
| `usage_balances` | Running hot and archive total. | `tenant_id` | `tenant_id → tenants`. Both byte columns `>= 0` |
| `recording_events` | Requested recording window. | `id` | `(tenant_id, camera_id) → cameras`. `ends_at > starts_at` |
| `recordings` | Stored object, checksum, and retention. | `id` | `(tenant_id, camera_id) → cameras`. `(tenant_id, policy_version) → tenant_policies`. Unique `(tenant_id, object_key)` |
| `alerts` | Tenant or camera alert. | `id` | `tenant_id → tenants`. Nullable `(tenant_id, camera_id) → cameras`. Partial unique `(tenant_id, event_key)` |
| `invoices` | Closed monthly statement. | `id` | `tenant_id → tenants`. Unique `(tenant_id, month)` |
| `audit_events` | Tenant audit row for one actor. | `id` | `tenant_id → tenants` |
| `media_nodes` | Cluster WebRTC node. | `id` | Referenced by `camera_assignments.node_id`. `capacity > 0` |
| `camera_assignments` | One current media node for one camera. | `camera_id` | `node_id → media_nodes`. `(tenant_id, camera_id) → cameras` |
| `provision_inbox` | Applied provision event. No tenant column. | `event_id` | Logical link to CommonDB `platform_outbox.id`. No SQL foreign key |
| `route_cutoffs` | Revoke time that invalidates older route tokens. | `(tenant_id, camera_id)` | `(tenant_id, camera_id) → cameras` |
| `invoice_payments` | Ledger or external payment, idempotent per tenant. | `id` | `tenant_id → tenants`, `invoice_id → invoices(id)`. Unique `(tenant_id, idempotency_key)` |
| `reconciliation_findings` | One drift finding per tenant, kind, and day. | `id` | `tenant_id → tenants`. Unique `(tenant_id, kind, found_on)` |

## Where indexes and checks sit

Secondary indexes are limited to columns the current reads filter, sort, or join from the non-leading side of a key.

| Index | Why it is there |
| --- | --- |
| `platform_tenant_assignments_tenant_idx (tenant_id)` | Primary key leads with `subject`. Stats join assignments by tenant. |
| `platform_outbox_pending (next_attempt_at) WHERE delivered_at IS NULL` | Dispatcher claim of undelivered rows. Delivered rows are not indexed. |
| `tenant_memberships_subject_idx (subject)` | Primary key leads with `tenant_id`. Login resolves the subject. |
| `tenant_site_grants_site_idx (tenant_id, site_id)` | Primary key leads with subject. Site-side grant checks need the site. |
| `cameras_active_source_idx (tenant_id, source_url) WHERE deleted_at IS NULL` | One live source URL per tenant. Deleted cameras do not collide. |
| `cameras_site_idx (tenant_id, site_id) WHERE deleted_at IS NULL` | Camera list filtered by site, ignoring deleted rows. |
| `camera_health_tenant_idx (tenant_id, state, reported_at)` | Health counts by tenant, state, and freshness. |
| `camera_events_tenant_idx (tenant_id, occurred_at DESC)` | Tenant time scan of the status log. |
| `usage_events_tenant_time_idx (tenant_id, occurred_at, id)` | Usage and invoice windows. Idempotency uses unique `(tenant_id, event_key)`. |
| `recording_events_window_idx (tenant_id, camera_id, starts_at, ends_at)` | Window lookup for one camera. |
| `recordings_time_idx (tenant_id, camera_id, starts_at DESC)` | Playback list. |
| `recordings_expiry_idx (retention_until) WHERE state = 'ready' AND NOT legal_hold` | Retention sweep. Other states stay out of the index. |
| `alerts_tenant_idx (tenant_id, occurred_at DESC)` | Tenant alert filter. |
| `alerts_dedupe_idx (tenant_id, event_key) WHERE event_key IS NOT NULL` | One alert per event key. Null keys are allowed to repeat. |
| `audit_events_tenant_time_idx (tenant_id, occurred_at DESC)` | Tenant audit timeline. |

`cameras_tenant_idx` on `(tenant_id, id)` repeats the unique constraint `(tenant_id, id)`.

These foreign keys are not the leading columns of an index. Current point reads still hit a primary key (`platform_operations.id`, `gateway_agents.id`, `publisher_credentials.camera_id`, `camera_assignments.camera_id`). A list or a parent delete on the other column would not:

- `platform_operations.tenant_id` and `platform_operations.site_id`
- `platform_outbox.operation_id`
- `tenants (plan_code, plan_version)` in either database
- `gateway_agents (tenant_id, site_id)`
- `publisher_credentials.tenant_id`
- `camera_events.camera_id` (the events API filters this column)
- `usage_events.camera_id` and `usage_events (tenant_id, policy_version)`
- `recordings (tenant_id, policy_version)`
- `alerts.camera_id`
- `camera_assignments.node_id` and `camera_assignments.tenant_id`
- `invoice_payments.invoice_id`

Checks that reject a bad value at insert time:

| Check | What it stops |
| --- | --- |
| Tenant and site `status` | Any status outside `provisioning`, `active`, `suspended` |
| `platform_operations.status` | Any status outside `provisioning`, `active`, `failed` |
| `platform_outbox.kind` | Any event outside `site.provision`, `site.activate`, `subscription.change` |
| `platform_users.role`, `tenant_memberships.role` | A role number outside that console's set |
| Rollup counts, `usage_balances` bytes, `egress_bytes`, `invoice_payments.amount_usd` | Negative totals, egress, or payment amounts |
| `recordings.size_bytes > 0` | An empty object row |
| `ends_at > starts_at` on recording windows and objects | A reversed interval |
| `target_fps`, `width`, `height` | A frame size or rate outside the supported range |
| `retention_days > 0`, `media_nodes.capacity > 0` | A zero-length policy or a node that cannot take a camera |
| `camera_health.state`, `record_mode`, payment `method` and `status`, recording `state` | A value outside the named set |

Not checked in SQL today: `usage_events` storage deltas (they are signed), `invoices.amount_usd`, plan limit columns, and free-text `kind` or `status` on `platform_operations`, `gateway_agents`, `camera_events`, `recording_events`, `alerts`, and `reconciliation_findings`. The camera-page query shape and the non-composite foreign keys called out above are also unchanged. This document records that schema. It does not migrate it.

## Provisioning and subscription changes

Creating a tenant or site writes CommonDB and an outbox row (`site.provision`, then `site.activate`). `common_outbox` POSTs the event to the private provisioner. `tenant_apply_provision` is idempotent on event id.

A subscription change uses `platform_set_subscription`. That function updates the CommonDB plan and enqueues `subscription.change`. The provisioner applies the plan on TenantDB only when `source_version` is newer. The dispatcher does not open TenantDB.

## Route cutoff, payments, reconciliation

* `route_cutoffs` stores `revoked_at` per camera. A route token is revoked when its `iat` is at or before that timestamp. `media_runtime` can read the row under RLS.
* `invoice_payments` records a ledger or external payment against a closed invoice. The idempotency key is unique per tenant.
* `reconciliation_findings` stores one row per tenant, kind, and UTC day. The worker compares usage-event sums with `usage_balances` and ready recording bytes.

SQL lives in `database/commondb/` and `database/tenantdb/`. Bootstrap is idempotent (`CREATE TABLE IF NOT EXISTS`, `CREATE OR REPLACE FUNCTION`). Role names are part of RLS (`current_user = 'media_runtime'`) and stay the same in every environment.
