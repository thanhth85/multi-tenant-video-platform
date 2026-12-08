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
  FOREIGN KEY (plan_code,plan_version) REFERENCES plans(code,version)
);
-- 1 Manager, 2 Operator; grants never imply tenant membership or video access.
CREATE TABLE IF NOT EXISTS platform_users (
  subject text PRIMARY KEY, role smallint NOT NULL CHECK (role IN (1,2)),
  created_by text, granted_at timestamptz NOT NULL DEFAULT now()
);
DO $$ BEGIN
  IF to_regclass('public.platform_admins') IS NOT NULL THEN
    INSERT INTO platform_users(subject,role)
      SELECT subject,1 FROM platform_admins ON CONFLICT DO NOTHING;
  END IF;
END $$;
DROP FUNCTION IF EXISTS is_platform_admin();
DROP TABLE IF EXISTS platform_admins;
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
CREATE TABLE IF NOT EXISTS tenant_memberships (
  tenant_id uuid NOT NULL REFERENCES tenants(id), subject text NOT NULL,
  role smallint NOT NULL CHECK (role IN (1,2,3,4)),
  PRIMARY KEY (tenant_id,subject)
);
-- Upgrade PostgreSQL development volumes from the previous text role layout.
DO $$ BEGIN
  IF (SELECT data_type FROM information_schema.columns
      WHERE table_schema='public' AND table_name='tenant_memberships' AND column_name='role')='text' THEN
    ALTER TABLE tenant_memberships DROP CONSTRAINT IF EXISTS tenant_memberships_role_check;
    ALTER TABLE tenant_memberships ALTER COLUMN role TYPE smallint USING
      CASE role WHEN 'admin' THEN 1 WHEN 'manager' THEN 1
        WHEN 'operator' THEN 2 WHEN 'viewer' THEN 3 WHEN 'billing' THEN 4 END;
    ALTER TABLE tenant_memberships ADD CONSTRAINT tenant_memberships_role_check CHECK (role IN (1,2,3,4));
  END IF;
END $$;
CREATE INDEX IF NOT EXISTS tenant_memberships_subject_idx ON tenant_memberships(subject);
CREATE OR REPLACE FUNCTION tenant_is_admin(check_tenant uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT EXISTS(SELECT 1 FROM public.tenant_memberships
    WHERE tenant_id=check_tenant AND subject=current_setting('app.subject',true) AND role=1)
$$;
REVOKE ALL ON FUNCTION tenant_is_admin(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_is_admin(uuid) TO tenant_api;
CREATE TABLE IF NOT EXISTS sites (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(tenant_id,id), UNIQUE(tenant_id,name)
);
CREATE TABLE IF NOT EXISTS tenant_site_grants (
  tenant_id uuid NOT NULL REFERENCES tenants(id), subject text NOT NULL,
  site_id uuid NOT NULL, granted_by text NOT NULL, granted_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id,subject,site_id),
  FOREIGN KEY (tenant_id,subject) REFERENCES tenant_memberships(tenant_id,subject) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id,site_id) REFERENCES sites(tenant_id,id)
);
CREATE INDEX IF NOT EXISTS tenant_site_grants_site_idx ON tenant_site_grants(tenant_id,site_id);
CREATE TABLE IF NOT EXISTS gateway_agents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  site_id uuid NOT NULL, secret_hash bytea NOT NULL, enabled boolean NOT NULL DEFAULT true,
  last_seen timestamptz, status text NOT NULL DEFAULT 'unknown',
  FOREIGN KEY (tenant_id,site_id) REFERENCES sites(tenant_id,id)
);
CREATE TABLE IF NOT EXISTS cameras (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL, source_url text NOT NULL, site_id uuid,
  stream_path text NOT NULL UNIQUE, target_fps integer NOT NULL DEFAULT 30,
  width integer NOT NULL DEFAULT 640, height integer NOT NULL DEFAULT 360,
  config_revision integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(), deleted_at timestamptz,
  UNIQUE (tenant_id,id),
  FOREIGN KEY (tenant_id,site_id) REFERENCES sites(tenant_id,id),
  CHECK (target_fps BETWEEN 1 AND 30),
  CHECK (width BETWEEN 160 AND 1920), CHECK (height BETWEEN 90 AND 1080)
);
CREATE TABLE IF NOT EXISTS camera_health (
  camera_id uuid PRIMARY KEY, tenant_id uuid NOT NULL,
  state text NOT NULL CHECK (state IN ('connected','disconnected','reconnecting','decoder_stalled')),
  detail text NOT NULL DEFAULT '', reported_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id,camera_id) REFERENCES cameras(tenant_id,id)
);
CREATE INDEX IF NOT EXISTS camera_health_tenant_idx ON camera_health(tenant_id,state,reported_at);
CREATE UNIQUE INDEX IF NOT EXISTS cameras_active_source_idx ON cameras(tenant_id,source_url) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS cameras_tenant_idx ON cameras(tenant_id,id);
CREATE INDEX IF NOT EXISTS cameras_site_idx ON cameras(tenant_id,site_id) WHERE deleted_at IS NULL;
CREATE TABLE IF NOT EXISTS publisher_credentials (
  camera_id uuid PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants(id),
  secret_hash bytea NOT NULL, enabled boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id,camera_id) REFERENCES cameras(tenant_id,id)
);
CREATE TABLE IF NOT EXISTS camera_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id), camera_id uuid NOT NULL REFERENCES cameras(id),
  status text NOT NULL, detail text NOT NULL, occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS camera_events_tenant_idx ON camera_events(tenant_id,occurred_at DESC);
CREATE TABLE IF NOT EXISTS tenant_policies (
  tenant_id uuid NOT NULL REFERENCES tenants(id), version integer NOT NULL,
  record_mode text NOT NULL CHECK (record_mode IN ('continuous','event')),
  retention_days integer NOT NULL CHECK (retention_days > 0),
  effective_at timestamptz NOT NULL DEFAULT now(), created_by text NOT NULL,
  PRIMARY KEY (tenant_id,version)
);
CREATE TABLE IF NOT EXISTS usage_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id), event_key text NOT NULL,
  camera_id uuid REFERENCES cameras(id), occurred_at timestamptz NOT NULL,
  hot_delta_bytes bigint NOT NULL DEFAULT 0, archive_delta_bytes bigint NOT NULL DEFAULT 0,
  egress_bytes bigint NOT NULL DEFAULT 0 CHECK (egress_bytes >= 0),
  policy_version integer NOT NULL,
  ingested_at timestamptz NOT NULL DEFAULT now(), UNIQUE (tenant_id,event_key),
  FOREIGN KEY (tenant_id,policy_version) REFERENCES tenant_policies(tenant_id,version)
);
CREATE INDEX IF NOT EXISTS usage_events_tenant_time_idx ON usage_events(tenant_id,occurred_at,id);
CREATE TABLE IF NOT EXISTS usage_balances (
  tenant_id uuid PRIMARY KEY REFERENCES tenants(id),
  hot_bytes bigint NOT NULL DEFAULT 0 CHECK (hot_bytes >= 0),
  archive_bytes bigint NOT NULL DEFAULT 0 CHECK (archive_bytes >= 0),
  last_storage_event_at timestamptz
);
CREATE TABLE IF NOT EXISTS recording_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  camera_id uuid NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL,
  kind text NOT NULL, created_by text NOT NULL,
  CHECK (ends_at > starts_at),
  FOREIGN KEY (tenant_id,camera_id) REFERENCES cameras(tenant_id,id)
);
CREATE INDEX IF NOT EXISTS recording_events_window_idx ON recording_events(tenant_id,camera_id,starts_at,ends_at);
CREATE TABLE IF NOT EXISTS recordings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  camera_id uuid NOT NULL, object_key text NOT NULL, sha256 text NOT NULL,
  size_bytes bigint NOT NULL CHECK (size_bytes > 0),
  starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL,
  policy_version integer NOT NULL, retention_until timestamptz NOT NULL,
  legal_hold boolean NOT NULL DEFAULT false,
  state text NOT NULL DEFAULT 'ready' CHECK (state IN ('ready','deleted')),
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_at > starts_at), UNIQUE(tenant_id,object_key),
  FOREIGN KEY (tenant_id,camera_id) REFERENCES cameras(tenant_id,id),
  FOREIGN KEY (tenant_id,policy_version) REFERENCES tenant_policies(tenant_id,version)
);
CREATE INDEX IF NOT EXISTS recordings_time_idx ON recordings(tenant_id,camera_id,starts_at DESC);
CREATE INDEX IF NOT EXISTS recordings_expiry_idx ON recordings(retention_until) WHERE state='ready' AND NOT legal_hold;
CREATE TABLE IF NOT EXISTS alerts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants(id),
  camera_id uuid, kind text NOT NULL, detail text NOT NULL,
  event_key text,
  occurred_at timestamptz NOT NULL DEFAULT now(), acknowledged_at timestamptz,
  FOREIGN KEY (tenant_id,camera_id) REFERENCES cameras(tenant_id,id)
);
CREATE INDEX IF NOT EXISTS alerts_tenant_idx ON alerts(tenant_id,occurred_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS alerts_dedupe_idx ON alerts(tenant_id,event_key) WHERE event_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS invoices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  month text NOT NULL, amount_usd numeric NOT NULL, snapshot jsonb NOT NULL,
  closed_at timestamptz NOT NULL DEFAULT now(), closed_by text NOT NULL,
  UNIQUE(tenant_id,month)
);
CREATE TABLE IF NOT EXISTS audit_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id), actor text NOT NULL,
  action text NOT NULL, target text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}'::jsonb,
  occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_events_tenant_time_idx ON audit_events(tenant_id,occurred_at DESC);
CREATE TABLE IF NOT EXISTS media_nodes (
  id text PRIMARY KEY, webrtc_base text NOT NULL, capacity integer NOT NULL CHECK(capacity>0),
  active boolean NOT NULL DEFAULT true, last_seen timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS camera_assignments (
  tenant_id uuid NOT NULL REFERENCES tenants(id), camera_id uuid PRIMARY KEY,
  node_id text NOT NULL REFERENCES media_nodes(id), epoch bigint NOT NULL DEFAULT 1,
  lease_until timestamptz NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id,camera_id) REFERENCES cameras(tenant_id,id)
);

-- Tenant context is SET LOCAL within each transaction after JWT + membership checks.
CREATE OR REPLACE FUNCTION tenant_can_access_site(check_tenant uuid,check_site uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT check_site IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.tenant_site_grants g
    JOIN public.tenant_memberships m ON (m.tenant_id,m.subject)=(g.tenant_id,g.subject)
    WHERE g.tenant_id=check_tenant AND g.site_id=check_site
      AND g.subject=current_setting('app.subject',true) AND m.role IN (1,2,3))
$$;
REVOKE ALL ON FUNCTION tenant_can_access_site(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_can_access_site(uuid,uuid) TO tenant_api,media_runtime;
CREATE OR REPLACE FUNCTION tenant_can_manage_member(check_tenant uuid,other_subject text)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT EXISTS(SELECT 1 FROM public.tenant_memberships m
      WHERE m.tenant_id=check_tenant AND m.subject=other_subject AND m.role IN (2,3,4))
    AND NOT EXISTS(SELECT 1 FROM public.tenant_site_grants target
      WHERE target.tenant_id=check_tenant AND target.subject=other_subject
        AND NOT EXISTS(SELECT 1 FROM public.tenant_site_grants own
          WHERE own.tenant_id=check_tenant
            AND own.subject=current_setting('app.subject',true)
            AND own.site_id=target.site_id))
$$;
REVOKE ALL ON FUNCTION tenant_can_manage_member(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_can_manage_member(uuid,text) TO tenant_api;
CREATE OR REPLACE FUNCTION tenant_member_role(check_tenant uuid,other_subject text)
RETURNS smallint LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF check_tenant IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid
     OR NOT EXISTS(SELECT 1 FROM public.tenant_memberships m
       WHERE m.tenant_id=check_tenant AND m.subject=current_setting('app.subject',true)
         AND m.role=1)
  THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  RETURN (SELECT role FROM public.tenant_memberships
          WHERE tenant_id=check_tenant AND subject=other_subject);
END $$;
REVOKE ALL ON FUNCTION tenant_member_role(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_member_role(uuid,text) TO tenant_api;
CREATE OR REPLACE FUNCTION tenant_camera_count(check_tenant uuid)
RETURNS bigint LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF check_tenant IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')::uuid
     OR NOT EXISTS(SELECT 1 FROM public.tenant_memberships m
        WHERE m.tenant_id=check_tenant AND m.subject=current_setting('app.subject',true))
  THEN RAISE EXCEPTION 'Tenant access denied' USING ERRCODE='42501'; END IF;
  RETURN (SELECT count(*) FROM public.cameras
          WHERE tenant_id=check_tenant AND deleted_at IS NULL);
END $$;
REVOKE ALL ON FUNCTION tenant_camera_count(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_camera_count(uuid) TO tenant_api;
CREATE OR REPLACE FUNCTION tenant_all_sites(check_tenant uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT check_tenant=NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND EXISTS(SELECT 1 FROM public.tenant_memberships m
      WHERE m.tenant_id=check_tenant AND m.subject=current_setting('app.subject',true)
        AND m.role IN (1,4))
    AND NOT EXISTS(SELECT 1 FROM public.sites s WHERE s.tenant_id=check_tenant
      AND NOT EXISTS(SELECT 1 FROM public.tenant_site_grants g WHERE g.tenant_id=check_tenant
        AND g.site_id=s.id AND g.subject=current_setting('app.subject',true)))
    AND NOT EXISTS(SELECT 1 FROM public.cameras c WHERE c.tenant_id=check_tenant
      AND c.site_id IS NULL AND c.deleted_at IS NULL)
$$;
REVOKE ALL ON FUNCTION tenant_all_sites(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_all_sites(uuid) TO tenant_api;
CREATE OR REPLACE FUNCTION tenant_can_read_usage(check_tenant uuid,check_camera uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT (check_camera IS NULL AND public.tenant_all_sites(check_tenant))
    OR EXISTS(SELECT 1 FROM public.cameras c
    JOIN public.tenant_site_grants g ON (g.tenant_id,g.site_id)=(c.tenant_id,c.site_id)
    JOIN public.tenant_memberships m ON (m.tenant_id,m.subject)=(g.tenant_id,g.subject)
    WHERE c.id=check_camera AND c.tenant_id=check_tenant
      AND g.subject=current_setting('app.subject',true) AND m.role IN (1,4))
$$;
REVOKE ALL ON FUNCTION tenant_can_read_usage(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_can_read_usage(uuid,uuid) TO tenant_api;
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON tenants;
CREATE POLICY tenant_isolation ON tenants USING
  (id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE tenant_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_memberships FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS subject_memberships ON tenant_memberships;
CREATE POLICY subject_memberships ON tenant_memberships FOR SELECT USING
  (subject = current_setting('app.subject',true) OR
   (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND tenant_is_admin(tenant_id) AND tenant_can_manage_member(tenant_id,subject)));
DROP POLICY IF EXISTS admin_memberships_insert ON tenant_memberships;
CREATE POLICY admin_memberships_insert ON tenant_memberships FOR INSERT WITH CHECK
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND tenant_is_admin(tenant_id) AND role IN (2,3,4));
DROP POLICY IF EXISTS admin_memberships_update ON tenant_memberships;
CREATE POLICY admin_memberships_update ON tenant_memberships FOR UPDATE USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND tenant_is_admin(tenant_id) AND role IN (2,3,4)
   AND tenant_can_manage_member(tenant_id,subject))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND tenant_is_admin(tenant_id) AND role IN (2,3,4));
DROP POLICY IF EXISTS admin_memberships_delete ON tenant_memberships;
CREATE POLICY admin_memberships_delete ON tenant_memberships FOR DELETE USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND tenant_is_admin(tenant_id) AND role IN (2,3,4)
   AND tenant_can_manage_member(tenant_id,subject));
ALTER TABLE tenant_site_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_site_grants FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS site_grant_read ON tenant_site_grants;
CREATE POLICY site_grant_read ON tenant_site_grants FOR SELECT USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (subject=current_setting('app.subject',true) OR
     (tenant_is_admin(tenant_id) AND tenant_can_access_site(tenant_id,site_id))));
DROP POLICY IF EXISTS site_grant_write ON tenant_site_grants;
CREATE POLICY site_grant_write ON tenant_site_grants FOR ALL USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND tenant_is_admin(tenant_id) AND tenant_can_access_site(tenant_id,site_id)
    AND subject<>current_setting('app.subject',true))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND tenant_is_admin(tenant_id) AND tenant_can_access_site(tenant_id,site_id)
    AND subject<>current_setting('app.subject',true)
    AND tenant_can_manage_member(tenant_id,subject));
ALTER TABLE cameras ENABLE ROW LEVEL SECURITY;
ALTER TABLE cameras FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS camera_isolation ON cameras;
CREATE POLICY camera_isolation ON cameras USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR tenant_can_access_site(tenant_id,site_id)))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR tenant_can_access_site(tenant_id,site_id)));
ALTER TABLE camera_health ENABLE ROW LEVEL SECURITY;
ALTER TABLE camera_health FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS health_isolation ON camera_health;
CREATE POLICY health_isolation ON camera_health USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)));
ALTER TABLE publisher_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE publisher_credentials FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS credential_isolation ON publisher_credentials;
CREATE POLICY credential_isolation ON publisher_credentials USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)));
ALTER TABLE camera_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE camera_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS event_isolation ON camera_events;
CREATE POLICY event_isolation ON camera_events USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
   AND (current_user='media_runtime' OR EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)));
ALTER TABLE tenant_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_policies FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS policy_isolation ON tenant_policies;
DROP POLICY IF EXISTS policy_read ON tenant_policies;
CREATE POLICY policy_read ON tenant_policies FOR SELECT USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);
DROP POLICY IF EXISTS policy_write ON tenant_policies;
CREATE POLICY policy_write ON tenant_policies FOR INSERT WITH CHECK
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (current_user='media_runtime' OR tenant_all_sites(tenant_id)));
ALTER TABLE usage_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS usage_isolation ON usage_events;
CREATE POLICY usage_isolation ON usage_events USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (current_user='media_runtime' OR tenant_can_read_usage(tenant_id,camera_id)))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (current_user='media_runtime' OR tenant_can_read_usage(tenant_id,camera_id)));
ALTER TABLE usage_balances ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_balances FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS balance_isolation ON usage_balances;
CREATE POLICY balance_isolation ON usage_balances USING
  (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (current_user='media_runtime' OR tenant_all_sites(tenant_id)))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (current_user='media_runtime' OR tenant_all_sites(tenant_id)));
-- The same fail-closed tenant predicate applies to every newly added tenant table.
DO $$
DECLARE table_name text;
BEGIN
  FOREACH table_name IN ARRAY ARRAY['invoices'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',table_name);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',table_name);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I',table_name);
    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')::uuid AND tenant_all_sites(tenant_id)) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')::uuid AND tenant_all_sites(tenant_id))',table_name);
  END LOOP;
END $$;
DO $$
DECLARE table_name text; site_expression text;
BEGIN
  FOREACH table_name IN ARRAY ARRAY['sites','gateway_agents'] LOOP
    site_expression := CASE WHEN table_name='sites' THEN 'id' ELSE 'site_id' END;
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',table_name);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',table_name);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I',table_name);
    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')::uuid AND (current_user=''media_runtime'' OR tenant_can_access_site(tenant_id,%s))) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')::uuid AND (current_user=''media_runtime'' OR tenant_can_access_site(tenant_id,%s)))',
      table_name,site_expression,site_expression);
  END LOOP;
  FOREACH table_name IN ARRAY ARRAY['recording_events','recordings','camera_assignments'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',table_name);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',table_name);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I',table_name);
    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')::uuid AND EXISTS (SELECT 1 FROM cameras c WHERE c.id=camera_id)) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')::uuid AND EXISTS (SELECT 1 FROM cameras c WHERE c.id=camera_id))',table_name);
  END LOOP;
END $$;
ALTER TABLE alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE alerts FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON alerts;
CREATE POLICY tenant_isolation ON alerts USING
  (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (camera_id IS NULL AND (current_user='media_runtime' OR tenant_all_sites(tenant_id))
      OR camera_id IS NOT NULL AND EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)))
  WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND (camera_id IS NULL AND (current_user='media_runtime' OR tenant_all_sites(tenant_id))
      OR camera_id IS NOT NULL AND EXISTS(SELECT 1 FROM cameras c WHERE c.id=camera_id)));
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON audit_events;
CREATE POLICY tenant_isolation ON audit_events USING
  (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND actor=current_setting('app.subject',true))
  WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid
    AND actor=current_setting('app.subject',true));

-- Front-facing runtimes do not use BYPASSRLS or read platform metadata directly.
GRANT CONNECT ON DATABASE orbro TO platform_api,tenant_api,media_runtime,platform_worker;
GRANT USAGE ON SCHEMA public TO platform_api,tenant_api,media_runtime,platform_worker;
GRANT SELECT ON plans,tenants,tenant_memberships,tenant_site_grants,tenant_policies TO tenant_api;
GRANT INSERT,UPDATE,DELETE ON tenant_memberships TO tenant_api;
GRANT INSERT,DELETE ON tenant_site_grants TO tenant_api;
GRANT SELECT,INSERT,UPDATE,DELETE ON cameras TO tenant_api;
GRANT SELECT ON camera_health TO tenant_api;
GRANT SELECT,INSERT,UPDATE ON publisher_credentials TO tenant_api;
GRANT SELECT,INSERT ON camera_events,tenant_policies TO tenant_api;
GRANT SELECT,INSERT,UPDATE ON usage_balances TO tenant_api;
GRANT SELECT,INSERT ON usage_events TO tenant_api;
GRANT SELECT ON sites,gateway_agents,recording_events,recordings,alerts,camera_assignments,media_nodes TO tenant_api;
GRANT INSERT,UPDATE ON gateway_agents,recording_events,alerts,invoices TO tenant_api;
GRANT SELECT ON invoices TO tenant_api;
GRANT SELECT,UPDATE ON recordings TO tenant_api;
GRANT SELECT,INSERT ON audit_events TO tenant_api;
GRANT SELECT ON tenants,tenant_memberships,cameras,gateway_agents,publisher_credentials,tenant_policies,sites,camera_health,recording_events,usage_events TO media_runtime;
GRANT SELECT,INSERT,UPDATE ON camera_health TO media_runtime;
GRANT SELECT,INSERT ON camera_events,recording_events,alerts,usage_events TO media_runtime;
GRANT SELECT,INSERT,UPDATE ON usage_balances TO media_runtime;
GRANT UPDATE ON gateway_agents TO media_runtime;
GRANT SELECT ON plans,tenants,cameras,tenant_policies,recording_events,camera_health TO platform_worker;
GRANT SELECT,INSERT,UPDATE ON media_nodes TO platform_worker;
GRANT SELECT,INSERT,UPDATE,DELETE ON camera_assignments TO platform_worker;
GRANT SELECT,INSERT,UPDATE ON recordings,usage_events,usage_balances,alerts TO platform_worker;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO tenant_api,media_runtime,platform_worker;
DO $$ BEGIN
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='platform_runtime') THEN
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM platform_runtime';
    EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM platform_runtime';
    EXECUTE 'REVOKE CONNECT ON DATABASE orbro FROM platform_runtime';
  END IF;
END $$;
