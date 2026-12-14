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
CREATE TABLE IF NOT EXISTS tenant_memberships (
  tenant_id uuid NOT NULL REFERENCES tenants(id), subject text NOT NULL,
  role smallint NOT NULL CHECK (role IN (1,2,3,4)),
  PRIMARY KEY (tenant_id,subject)
);
ALTER TABLE tenant_memberships ADD COLUMN IF NOT EXISTS username text;
ALTER TABLE tenant_memberships ADD COLUMN IF NOT EXISTS email text;
ALTER TABLE tenant_memberships ADD COLUMN IF NOT EXISTS status smallint NOT NULL DEFAULT 1;
ALTER TABLE tenant_memberships DROP CONSTRAINT IF EXISTS tenant_memberships_status_check;
ALTER TABLE tenant_memberships ADD CONSTRAINT tenant_memberships_status_check CHECK (status IN (1,2,3,-1));
DROP INDEX IF EXISTS tenant_memberships_username_uidx;
CREATE UNIQUE INDEX tenant_memberships_username_uidx
  ON tenant_memberships (tenant_id, lower(username)) WHERE username IS NOT NULL AND status <> -1;
-- Tenant roles: 1 Manager, 2 Operator, 3 Viewer, 4 Billing.
CREATE INDEX IF NOT EXISTS tenant_memberships_subject_idx ON tenant_memberships(subject);
CREATE OR REPLACE FUNCTION tenant_is_admin(check_tenant uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT EXISTS(SELECT 1 FROM public.tenant_memberships
    WHERE tenant_id=check_tenant AND subject=current_setting('app.subject',true) AND role=1 AND status=1)
$$;
REVOKE ALL ON FUNCTION tenant_is_admin(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_is_admin(uuid) TO tenant_api;
CREATE OR REPLACE FUNCTION tenant_account_for_login(login text)
RETURNS TABLE(subject text, username text, email text, status smallint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT m.subject, min(m.username), min(m.email),
    CASE WHEN bool_or(m.status=1) THEN 1::smallint ELSE min(m.status) END
  FROM public.tenant_memberships m
  WHERE m.status<>-1 AND (lower(m.username)=lower(btrim(login))
    OR (m.email IS NOT NULL AND lower(m.email)=lower(btrim(login))))
  GROUP BY m.subject
$$;
REVOKE ALL ON FUNCTION tenant_account_for_login(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_account_for_login(text) TO tenant_api;
CREATE TABLE IF NOT EXISTS sites (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  status text NOT NULL DEFAULT 'provisioning' CHECK (status IN ('provisioning','active','suspended')),
  source_version bigint NOT NULL DEFAULT 0,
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
      AND EXISTS (SELECT 1 FROM public.sites s WHERE s.id=g.site_id AND s.status='active')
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
  (id = NULLIF(current_setting('app.tenant_id',true),'')::uuid AND status='active');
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


-- Consumer is the only writer of authority projections. Inbox rejects duplicate events.
CREATE TABLE IF NOT EXISTS provision_inbox (
  event_id uuid PRIMARY KEY, kind text NOT NULL, payload_hash bytea NOT NULL, applied_at timestamptz NOT NULL DEFAULT now()
);
GRANT CONNECT ON DATABASE tenant TO tenant_api,media_runtime,tenant_worker;
GRANT USAGE ON SCHEMA public TO tenant_api,media_runtime,tenant_worker;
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
GRANT SELECT ON plans,tenants,cameras,tenant_policies,recording_events,camera_health TO tenant_worker;
GRANT SELECT,INSERT,UPDATE ON media_nodes TO tenant_worker;
GRANT SELECT,INSERT,UPDATE,DELETE ON camera_assignments TO tenant_worker;
GRANT SELECT,INSERT,UPDATE ON recordings,usage_events,usage_balances,alerts TO tenant_worker;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO tenant_api,media_runtime,tenant_worker;
GRANT CONNECT ON DATABASE tenant TO tenant_provisioner;
GRANT USAGE ON SCHEMA public TO tenant_provisioner;

-- Private, idempotent projection consumer; caller has no direct table grants.
CREATE OR REPLACE FUNCTION tenant_apply_provision(p_event_id uuid, p_kind text, p_payload jsonb)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE tid uuid; sid uuid; source_rev bigint; member_role smallint;
BEGIN
  IF p_kind NOT IN ('site.provision','site.activate','subscription.change','account.status') THEN
    RAISE EXCEPTION 'Invalid event' USING ERRCODE='22023';
  END IF;
  tid:=(p_payload->>'tenant_id')::uuid;
  IF tid IS NULL THEN RAISE EXCEPTION 'Missing identity' USING ERRCODE='22023'; END IF;
  IF p_kind='account.status' THEN
    INSERT INTO public.provision_inbox(event_id,kind,payload_hash)
      VALUES(p_event_id,p_kind,digest(p_payload::text,'sha256')) ON CONFLICT DO NOTHING;
    IF NOT FOUND THEN RETURN false; END IF;
    SELECT m.role INTO member_role FROM public.tenant_memberships m
      WHERE m.tenant_id=tid AND m.subject=p_payload->>'manager_subject';
    IF member_role IS NOT NULL AND member_role<>1 THEN
      RAISE EXCEPTION 'Subject has another role' USING ERRCODE='23505';
    END IF;
    INSERT INTO public.tenant_memberships(tenant_id,subject,role,username,email,status)
      VALUES(tid,p_payload->>'manager_subject',1,NULLIF(p_payload->>'username',''),
        NULLIF(p_payload->>'email',''),COALESCE((p_payload->>'status')::smallint,1))
      ON CONFLICT (tenant_id,subject) DO UPDATE SET
        username=COALESCE(EXCLUDED.username,public.tenant_memberships.username),
        email=COALESCE(EXCLUDED.email,public.tenant_memberships.email),
        status=EXCLUDED.status;
    RETURN true;
  END IF;
  IF p_kind='subscription.change' THEN
    source_rev:=(p_payload->>'source_version')::bigint;
    IF source_rev IS NULL OR source_rev<1 THEN
      RAISE EXCEPTION 'Missing identity' USING ERRCODE='22023';
    END IF;
    INSERT INTO public.provision_inbox(event_id,kind,payload_hash)
      VALUES(p_event_id,p_kind,digest(p_payload::text,'sha256')) ON CONFLICT DO NOTHING;
    IF NOT FOUND THEN
      IF NOT EXISTS(SELECT 1 FROM public.provision_inbox i WHERE i.event_id=p_event_id
        AND i.kind=p_kind AND i.payload_hash=digest(p_payload::text,'sha256')) THEN
        RAISE EXCEPTION 'Event ID reused' USING ERRCODE='22023';
      END IF;
      RETURN false;
    END IF;
    INSERT INTO public.plans(code,version,camera_limit,max_retention_days,hot_included_tb,monthly_usd)
      VALUES(p_payload->>'plan_code',(p_payload->>'plan_version')::integer,
        (p_payload->>'camera_limit')::integer,(p_payload->>'max_retention_days')::integer,
        (p_payload->>'hot_included_tb')::numeric,(p_payload->>'monthly_usd')::numeric)
      ON CONFLICT DO NOTHING;
    UPDATE public.tenants SET plan_code=p_payload->>'plan_code',
      plan_version=(p_payload->>'plan_version')::integer, source_version=source_rev
      WHERE id=tid AND source_version<source_rev;
    IF NOT EXISTS(SELECT 1 FROM public.tenants WHERE id=tid
      AND plan_code=p_payload->>'plan_code' AND plan_version=(p_payload->>'plan_version')::integer) THEN
      RAISE EXCEPTION 'Subscription was not applied' USING ERRCODE='22023';
    END IF;
    RETURN true;
  END IF;
  sid:=(p_payload->>'site_id')::uuid;
  source_rev:=(p_payload->>'source_version')::bigint;
  IF tid IS NULL OR sid IS NULL OR source_rev IS NULL OR source_rev<1 THEN
    RAISE EXCEPTION 'Missing identity' USING ERRCODE='22023';
  END IF;
  INSERT INTO public.provision_inbox(event_id,kind,payload_hash)
    VALUES(p_event_id,p_kind,digest(p_payload::text,'sha256')) ON CONFLICT DO NOTHING;
  IF NOT FOUND THEN
    IF NOT EXISTS(SELECT 1 FROM public.provision_inbox i WHERE i.event_id=p_event_id
      AND i.kind=p_kind AND i.payload_hash=digest(p_payload::text,'sha256')) THEN
      RAISE EXCEPTION 'Event ID reused' USING ERRCODE='22023';
    END IF;
    RETURN false;
  END IF;
  IF p_kind='site.provision' THEN
    IF nullif(btrim(p_payload->>'slug'),'') IS NULL OR nullif(btrim(p_payload->>'site_name'),'') IS NULL
       OR nullif(btrim(p_payload->>'manager_subject'),'') IS NULL THEN
      RAISE EXCEPTION 'Incomplete event' USING ERRCODE='22023';
    END IF;
    INSERT INTO public.plans(code,version,camera_limit,max_retention_days,hot_included_tb,monthly_usd)
      VALUES(p_payload->>'plan_code',(p_payload->>'plan_version')::integer,
        (p_payload->>'camera_limit')::integer,(p_payload->>'max_retention_days')::integer,
        (p_payload->>'hot_included_tb')::numeric,(p_payload->>'monthly_usd')::numeric)
      ON CONFLICT DO NOTHING;
    IF NOT EXISTS(SELECT 1 FROM public.plans WHERE code=p_payload->>'plan_code'
      AND version=(p_payload->>'plan_version')::integer
      AND camera_limit=(p_payload->>'camera_limit')::integer
      AND max_retention_days=(p_payload->>'max_retention_days')::integer
      AND hot_included_tb=(p_payload->>'hot_included_tb')::numeric
      AND monthly_usd=(p_payload->>'monthly_usd')::numeric) THEN
      RAISE EXCEPTION 'Plan version conflict' USING ERRCODE='23505';
    END IF;
    INSERT INTO public.tenants(id,slug,plan_code,plan_version,source_version)
      VALUES(tid,p_payload->>'slug',p_payload->>'plan_code',(p_payload->>'plan_version')::integer,source_rev)
      ON CONFLICT (id) DO UPDATE SET source_version=greatest(tenants.source_version,EXCLUDED.source_version)
        WHERE tenants.slug=EXCLUDED.slug AND tenants.plan_code=EXCLUDED.plan_code
          AND tenants.plan_version=EXCLUDED.plan_version;
    IF NOT EXISTS(SELECT 1 FROM public.tenants WHERE id=tid AND slug=p_payload->>'slug') THEN
      RAISE EXCEPTION 'Tenant identity conflict' USING ERRCODE='23505';
    END IF;
    INSERT INTO public.sites(id,tenant_id,name,source_version)
      VALUES(sid,tid,p_payload->>'site_name',source_rev)
      ON CONFLICT (id) DO UPDATE SET source_version=greatest(sites.source_version,EXCLUDED.source_version)
        WHERE sites.tenant_id=EXCLUDED.tenant_id AND sites.name=EXCLUDED.name;
    IF NOT EXISTS(SELECT 1 FROM public.sites WHERE id=sid AND tenant_id=tid AND name=p_payload->>'site_name') THEN
      RAISE EXCEPTION 'Site identity conflict' USING ERRCODE='23505';
    END IF;
    SELECT m.role INTO member_role FROM public.tenant_memberships m
      WHERE m.tenant_id=tid AND m.subject=p_payload->>'manager_subject';
    IF member_role IS NOT NULL AND member_role<>1 THEN
      RAISE EXCEPTION 'Subject has another role' USING ERRCODE='23505';
    END IF;
    INSERT INTO public.tenant_memberships(tenant_id,subject,role,username,email,status)
      VALUES(tid,p_payload->>'manager_subject',1,NULLIF(p_payload->>'manager_username',''),
        NULLIF(p_payload->>'manager_email',''),1)
      ON CONFLICT (tenant_id,subject) DO UPDATE SET
        username=COALESCE(EXCLUDED.username,public.tenant_memberships.username),
        email=COALESCE(EXCLUDED.email,public.tenant_memberships.email);
    INSERT INTO public.tenant_site_grants(tenant_id,subject,site_id,granted_by)
      VALUES(tid,p_payload->>'manager_subject',sid,'platform-provisioner') ON CONFLICT DO NOTHING;
    INSERT INTO public.tenant_policies(tenant_id,version,record_mode,retention_days,created_by)
      VALUES(tid,1,'continuous',7,'platform-provisioner') ON CONFLICT DO NOTHING;
    INSERT INTO public.usage_balances(tenant_id) VALUES(tid) ON CONFLICT DO NOTHING;
  ELSE
    UPDATE public.sites SET status='active' WHERE id=sid AND tenant_id=tid
      AND source_version=source_rev AND status='provisioning';
    IF NOT FOUND AND NOT EXISTS(SELECT 1 FROM public.sites
      WHERE id=sid AND tenant_id=tid AND status='active' AND source_version=source_rev) THEN
      RAISE EXCEPTION 'Site not provisioned' USING ERRCODE='22023';
    END IF;
    UPDATE public.tenants SET status='active' WHERE id=tid AND status='provisioning';
  END IF;
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION tenant_apply_provision(uuid,text,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_apply_provision(uuid,text,jsonb) TO tenant_provisioner;

CREATE OR REPLACE FUNCTION tenant_report_rollups()
RETURNS TABLE(tenant_id uuid,registered bigint,online bigint,offline bigint,
  reconnecting bigint,unknown bigint,measured_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT t.id,count(c.id),
    count(c.id) FILTER (WHERE h.reported_at>=now()-interval '12 seconds' AND h.state='connected'),
    count(c.id) FILTER (WHERE h.reported_at>=now()-interval '12 seconds' AND h.state IN ('disconnected','decoder_stalled')),
    count(c.id) FILTER (WHERE h.reported_at>=now()-interval '12 seconds' AND h.state='reconnecting'),
    count(c.id) FILTER (WHERE h.reported_at IS NULL OR h.reported_at<now()-interval '12 seconds'
      OR h.state NOT IN ('connected','disconnected','decoder_stalled','reconnecting')),now()
  FROM public.tenants t LEFT JOIN public.cameras c ON c.tenant_id=t.id AND c.deleted_at IS NULL
  LEFT JOIN public.camera_health h ON h.camera_id=c.id
  WHERE t.status='active' GROUP BY t.id
$$;
REVOKE ALL ON FUNCTION tenant_report_rollups() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant_report_rollups() TO tenant_provisioner;

CREATE TABLE IF NOT EXISTS route_cutoffs (
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  camera_id uuid NOT NULL,
  revoked_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, camera_id),
  FOREIGN KEY (tenant_id, camera_id) REFERENCES cameras(tenant_id, id)
);
CREATE TABLE IF NOT EXISTS invoice_payments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  invoice_id uuid NOT NULL REFERENCES invoices(id),
  idempotency_key text NOT NULL,
  amount_usd numeric NOT NULL CHECK (amount_usd >= 0),
  method text NOT NULL CHECK (method IN ('ledger', 'external')),
  external_reference text NOT NULL DEFAULT '',
  status text NOT NULL CHECK (status IN ('recorded')),
  recorded_by text NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS reconciliation_findings (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  kind text NOT NULL,
  expected_bytes bigint NOT NULL,
  actual_bytes bigint NOT NULL,
  detail text NOT NULL,
  found_on date NOT NULL,
  found_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, kind, found_on)
);
ALTER TABLE route_cutoffs ENABLE ROW LEVEL SECURITY;
ALTER TABLE route_cutoffs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON route_cutoffs;
CREATE POLICY tenant_isolation ON route_cutoffs USING (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  AND (current_user = 'media_runtime' OR EXISTS (SELECT 1 FROM cameras c WHERE c.id = camera_id)))
  WITH CHECK (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  AND EXISTS (SELECT 1 FROM cameras c WHERE c.id = camera_id));
ALTER TABLE invoice_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_payments FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON invoice_payments;
CREATE POLICY tenant_isolation ON invoice_payments USING (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND tenant_all_sites(tenant_id))
  WITH CHECK (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND tenant_all_sites(tenant_id));
ALTER TABLE reconciliation_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE reconciliation_findings FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON reconciliation_findings;
CREATE POLICY tenant_isolation ON reconciliation_findings USING (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND tenant_all_sites(tenant_id))
  WITH CHECK (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND tenant_all_sites(tenant_id));
GRANT SELECT, INSERT, UPDATE ON route_cutoffs TO tenant_api;
GRANT SELECT ON route_cutoffs TO media_runtime;
GRANT SELECT, INSERT ON invoice_payments TO tenant_api;
GRANT SELECT ON reconciliation_findings TO tenant_api;
GRANT SELECT, INSERT ON reconciliation_findings TO tenant_worker;
GRANT SELECT ON usage_events, usage_balances, recordings TO tenant_worker;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO tenant_api, media_runtime, tenant_worker;
