-- Run as database owner. Runtime role cannot bypass tenant row security.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TABLE IF NOT EXISTS plans (
  code text NOT NULL, version integer NOT NULL, camera_limit integer NOT NULL,
  max_retention_days integer NOT NULL, hot_included_tb numeric NOT NULL,
  monthly_usd numeric NOT NULL, PRIMARY KEY (code, version)
);
INSERT INTO plans VALUES
 ('standard',1,1000,30,10,4000),('business',1,3000,90,25,10000),
 ('enterprise',1,5000,365,50,16000)
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS tenants (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), slug text NOT NULL UNIQUE,
  plan_code text NOT NULL, plan_version integer NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  status text NOT NULL DEFAULT 'provisioning' CHECK (status IN ('provisioning','active','suspended')),
  source_version bigint NOT NULL DEFAULT 0,
  FOREIGN KEY (plan_code,plan_version) REFERENCES plans(code,version)
);
-- 1 Manager, 2 Operator; grants never imply tenant membership or video access.
-- status: 1 active, 2 inactive, 3 blocked, -1 deleted.
CREATE TABLE IF NOT EXISTS platform_users (
  subject text PRIMARY KEY, role smallint NOT NULL CHECK (role IN (1,2)),
  created_by text, granted_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE platform_users ADD COLUMN IF NOT EXISTS username text;
ALTER TABLE platform_users ADD COLUMN IF NOT EXISTS email text;
ALTER TABLE platform_users ADD COLUMN IF NOT EXISTS status smallint NOT NULL DEFAULT 1;
ALTER TABLE platform_users DROP CONSTRAINT IF EXISTS platform_users_status_check;
ALTER TABLE platform_users ADD CONSTRAINT platform_users_status_check CHECK (status IN (1,2,3,-1));
CREATE UNIQUE INDEX IF NOT EXISTS platform_users_username_uidx
  ON platform_users (lower(username)) WHERE username IS NOT NULL AND status <> -1;
CREATE UNIQUE INDEX IF NOT EXISTS platform_users_email_uidx
  ON platform_users (lower(email)) WHERE email IS NOT NULL AND status <> -1;
CREATE TABLE IF NOT EXISTS platform_ip_allowlist (
  cidr cidr PRIMARY KEY, note text NOT NULL DEFAULT '',
  created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS platform_settings (
  key text PRIMARY KEY, value text NOT NULL
);
CREATE TABLE IF NOT EXISTS tenant_manager_profiles (
  subject text PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants(id),
  username text NOT NULL, email text, status smallint NOT NULL DEFAULT 1,
  created_by text, created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (status IN (1,2,3,-1))
);
CREATE UNIQUE INDEX IF NOT EXISTS tenant_manager_username_uidx
  ON tenant_manager_profiles (tenant_id, lower(username)) WHERE status <> -1;
CREATE TABLE IF NOT EXISTS platform_tenant_assignments (
  subject text NOT NULL REFERENCES platform_users(subject),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  granted_by text NOT NULL, granted_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (subject,tenant_id)
);
CREATE INDEX IF NOT EXISTS platform_tenant_assignments_tenant_idx ON platform_tenant_assignments(tenant_id);
CREATE TABLE IF NOT EXISTS platform_audit_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  subject text NOT NULL, action text NOT NULL,
  occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sites (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  status text NOT NULL DEFAULT 'provisioning' CHECK (status IN ('provisioning','active','suspended')),
  source_version bigint NOT NULL DEFAULT 0,
  UNIQUE(tenant_id,id), UNIQUE(tenant_id,name)
);
CREATE TABLE IF NOT EXISTS tenant_report_rollups (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  registered bigint NOT NULL DEFAULT 0, online bigint NOT NULL DEFAULT 0,
  offline bigint NOT NULL DEFAULT 0, reconnecting bigint NOT NULL DEFAULT 0,
  unknown bigint NOT NULL DEFAULT 0, measured_at timestamptz,
  CHECK (registered>=0 AND online>=0 AND offline>=0 AND reconnecting>=0 AND unknown>=0)
);
CREATE TABLE IF NOT EXISTS platform_operations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  site_id uuid REFERENCES sites(id), kind text NOT NULL,
  status text NOT NULL DEFAULT 'provisioning' CHECK (status IN ('provisioning','active','failed')),
  attempts integer NOT NULL DEFAULT 0, last_error text,
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS platform_outbox (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), operation_id uuid NOT NULL REFERENCES platform_operations(id),
  kind text NOT NULL CHECK (kind IN ('site.provision','site.activate','subscription.change')),
  payload jsonb NOT NULL, delivered_at timestamptz, attempts integer NOT NULL DEFAULT 0,
  next_attempt_at timestamptz NOT NULL DEFAULT now(), lease_until timestamptz,
  last_error text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS platform_outbox_pending ON platform_outbox(next_attempt_at) WHERE delivered_at IS NULL;
GRANT CONNECT ON DATABASE common TO platform_api,common_dispatcher;
GRANT USAGE ON SCHEMA public TO platform_api,common_dispatcher;
GRANT SELECT,INSERT,UPDATE ON platform_outbox,platform_operations TO common_dispatcher;
GRANT UPDATE ON tenants,sites,tenant_report_rollups TO common_dispatcher;
GRANT INSERT ON tenant_report_rollups TO common_dispatcher;

ALTER TABLE platform_operations ALTER COLUMN site_id DROP NOT NULL;
ALTER TABLE platform_outbox DROP CONSTRAINT IF EXISTS platform_outbox_kind_check;
ALTER TABLE platform_outbox ADD CONSTRAINT platform_outbox_kind_check
  CHECK (kind IN ('site.provision','site.activate','subscription.change','account.status'));
