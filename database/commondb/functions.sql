-- Platform authority is checked inside each privileged function. No direct table grants.
CREATE OR REPLACE FUNCTION platform_role() RETURNS smallint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT role FROM public.platform_users
  WHERE subject=current_setting('app.subject',true) AND status=1
$$;
REVOKE ALL ON FUNCTION platform_role() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_role() TO platform_api;

CREATE OR REPLACE FUNCTION record_platform_access(requested_action text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role() IS NULL THEN
    RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501';
  END IF;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),left(requested_action,100));
END $$;
REVOKE ALL ON FUNCTION record_platform_access(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION record_platform_access(text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_tenant_stats()
RETURNS TABLE(id uuid,slug text,created_at timestamptz,plan_code text,plan_version integer,
  camera_limit integer,monthly_usd numeric,registered bigint,online bigint,
  offline bigint,reconnecting bigint,unknown bigint,status text,measured_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE caller_role smallint;
BEGIN
  caller_role:=public.platform_role();
  IF caller_role IS NULL THEN RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501'; END IF;
  RETURN QUERY SELECT t.id,t.slug,t.created_at,t.plan_code,t.plan_version,
    p.camera_limit,p.monthly_usd,coalesce(r.registered,0),
    CASE WHEN r.measured_at>now()-interval '90 seconds' THEN coalesce(r.online,0) ELSE 0 END,
    CASE WHEN r.measured_at>now()-interval '90 seconds' THEN coalesce(r.offline,0) ELSE 0 END,
    CASE WHEN r.measured_at>now()-interval '90 seconds' THEN coalesce(r.reconnecting,0) ELSE 0 END,
    CASE WHEN r.measured_at>now()-interval '90 seconds' THEN coalesce(r.unknown,0) ELSE coalesce(r.registered,0) END,
    t.status,r.measured_at
  FROM public.tenants t JOIN public.plans p ON (t.plan_code,t.plan_version)=(p.code,p.version)
  LEFT JOIN public.tenant_report_rollups r ON r.tenant_id=t.id
  WHERE caller_role=1 OR EXISTS(SELECT 1 FROM public.platform_tenant_assignments a
    WHERE a.tenant_id=t.id AND a.subject=current_setting('app.subject',true))
  ORDER BY t.created_at DESC,t.id;
END $$;
REVOKE ALL ON FUNCTION platform_tenant_stats() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_tenant_stats() TO platform_api;

CREATE OR REPLACE FUNCTION platform_create_operator(new_subject text)
RETURNS TABLE(subject text,role smallint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 OR public.platform_role() IS NULL THEN
    RAISE EXCEPTION 'Manager required' USING ERRCODE='42501';
  END IF;
  IF nullif(btrim(new_subject),'') IS NULL OR length(new_subject)>200 THEN
    RAISE EXCEPTION 'Invalid subject' USING ERRCODE='22023';
  END IF;
  INSERT INTO public.platform_users(subject,role,created_by)
    VALUES(new_subject,2,current_setting('app.subject',true));
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.operator.create:'||new_subject);
  RETURN QUERY SELECT new_subject,2::smallint;
END $$;
REVOKE ALL ON FUNCTION platform_create_operator(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_operator(text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_list_operators()
RETURNS TABLE(subject text,tenant_ids uuid[])
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 OR public.platform_role() IS NULL THEN
    RAISE EXCEPTION 'Manager required' USING ERRCODE='42501';
  END IF;
  RETURN QUERY SELECT u.subject,coalesce(array_agg(a.tenant_id ORDER BY a.tenant_id)
    FILTER (WHERE a.tenant_id IS NOT NULL),ARRAY[]::uuid[])
    FROM public.platform_users u LEFT JOIN public.platform_tenant_assignments a ON a.subject=u.subject
    WHERE u.role=2 GROUP BY u.subject ORDER BY u.subject;
END $$;
REVOKE ALL ON FUNCTION platform_list_operators() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_list_operators() TO platform_api;

CREATE OR REPLACE FUNCTION platform_assign_tenant(operator_subject text, assigned_tenant uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 OR public.platform_role() IS NULL THEN
    RAISE EXCEPTION 'Manager required' USING ERRCODE='42501';
  END IF;
  IF NOT EXISTS(SELECT 1 FROM public.platform_users WHERE subject=operator_subject AND role=2)
    OR NOT EXISTS(SELECT 1 FROM public.tenants WHERE id=assigned_tenant) THEN
    RAISE EXCEPTION 'Operator or tenant not found' USING ERRCODE='22023';
  END IF;
  INSERT INTO public.platform_tenant_assignments(subject,tenant_id,granted_by)
    VALUES(operator_subject,assigned_tenant,current_setting('app.subject',true))
    ON CONFLICT DO NOTHING;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.tenant.assign:'||assigned_tenant);
END $$;
REVOKE ALL ON FUNCTION platform_assign_tenant(text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_assign_tenant(text,uuid) TO platform_api;

CREATE OR REPLACE FUNCTION platform_unassign_tenant(operator_subject text, assigned_tenant uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 OR public.platform_role() IS NULL THEN
    RAISE EXCEPTION 'Manager required' USING ERRCODE='42501';
  END IF;
  DELETE FROM public.platform_tenant_assignments
    WHERE subject=operator_subject AND tenant_id=assigned_tenant;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.tenant.unassign:'||assigned_tenant);
END $$;
REVOKE ALL ON FUNCTION platform_unassign_tenant(text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_unassign_tenant(text,uuid) TO platform_api;

-- Platform creates authority rows and durable work, never writes TenantDB directly.
CREATE OR REPLACE FUNCTION platform_create_tenant(new_slug text,new_plan text,new_version integer,
  new_site text,new_manager text) RETURNS TABLE(id uuid,operation_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor_role smallint; created_site_id uuid; new_tenant_id uuid; created_operation_id uuid; plan_row public.plans%ROWTYPE;
BEGIN
  actor_role:=public.platform_role();
  IF actor_role IS NULL THEN RAISE EXCEPTION 'Platform role required' USING ERRCODE='42501'; END IF;
  IF new_slug !~ '^[a-z0-9][a-z0-9-]{2,62}$' OR nullif(btrim(new_site),'') IS NULL
     OR nullif(btrim(new_manager),'') IS NULL OR length(new_site)>100 OR length(new_manager)>200 THEN
    RAISE EXCEPTION 'Invalid tenant input' USING ERRCODE='22023';
  END IF;
  SELECT * INTO plan_row FROM public.plans WHERE code=new_plan AND version=new_version;
  IF NOT FOUND THEN RAISE EXCEPTION 'Plan not found' USING ERRCODE='23503'; END IF;
  INSERT INTO public.tenants(slug,plan_code,plan_version,source_version)
    VALUES(new_slug,new_plan,new_version,1) RETURNING tenants.id INTO new_tenant_id;
  INSERT INTO public.sites(tenant_id,name,source_version)
    VALUES(new_tenant_id,new_site,1) RETURNING sites.id INTO created_site_id;
  INSERT INTO public.platform_operations(tenant_id,site_id,kind)
    VALUES(new_tenant_id,created_site_id,'tenant.create') RETURNING platform_operations.id INTO created_operation_id;
  INSERT INTO public.platform_outbox(operation_id,kind,payload) VALUES(created_operation_id,'site.provision',
    jsonb_build_object('tenant_id',new_tenant_id,'slug',new_slug,'plan_code',new_plan,
      'plan_version',new_version,'site_id',created_site_id,'site_name',new_site,
      'manager_subject',new_manager,'source_version',1,
      'camera_limit',plan_row.camera_limit,'max_retention_days',plan_row.max_retention_days,
      'hot_included_tb',plan_row.hot_included_tb,'monthly_usd',plan_row.monthly_usd));
  IF actor_role=2 THEN
    INSERT INTO public.platform_tenant_assignments(subject,tenant_id,granted_by)
      VALUES(current_setting('app.subject',true),new_tenant_id,current_setting('app.subject',true));
  END IF;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.tenant.create:'||new_tenant_id);
  id:=new_tenant_id; operation_id:=created_operation_id;
  RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION platform_create_tenant(text,text,integer,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_tenant(text,text,integer,text,text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_add_site_manager(check_tenant uuid,new_site text,new_manager text)
RETURNS TABLE(site_id uuid,operation_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor_role smallint; new_version bigint; created_site_id uuid; created_operation_id uuid; tenant_slug text; plan text; selected_version integer; plan_row public.plans%ROWTYPE;
BEGIN
  actor_role:=public.platform_role();
  IF actor_role IS NULL OR (actor_role=2 AND NOT EXISTS(
      SELECT 1 FROM public.platform_tenant_assignments
      WHERE subject=current_setting('app.subject',true) AND tenant_id=check_tenant)) THEN
    RAISE EXCEPTION 'Tenant not assigned' USING ERRCODE='42501';
  END IF;
  IF nullif(btrim(new_site),'') IS NULL OR length(new_site)>100
     OR nullif(btrim(new_manager),'') IS NULL OR length(new_manager)>200 THEN
    RAISE EXCEPTION 'Invalid site or manager' USING ERRCODE='22023';
  END IF;
  SELECT slug,plan_code,plan_version INTO tenant_slug,plan,selected_version
    FROM public.tenants WHERE tenants.id=check_tenant AND status='active';
  IF NOT FOUND THEN RAISE EXCEPTION 'Active tenant not found' USING ERRCODE='23503'; END IF;
  SELECT * INTO plan_row FROM public.plans WHERE code=plan AND plans.version=selected_version;
  IF NOT FOUND THEN RAISE EXCEPTION 'Plan not found' USING ERRCODE='23503'; END IF;
  UPDATE public.tenants SET source_version=source_version+1 WHERE tenants.id=check_tenant
    RETURNING source_version INTO new_version;
  INSERT INTO public.sites(tenant_id,name,source_version) VALUES(check_tenant,new_site,new_version)
    RETURNING sites.id INTO created_site_id;
  INSERT INTO public.platform_operations(tenant_id,site_id,kind)
    VALUES(check_tenant,created_site_id,'site.create') RETURNING platform_operations.id INTO created_operation_id;
  INSERT INTO public.platform_outbox(operation_id,kind,payload) VALUES(created_operation_id,'site.provision',
    jsonb_build_object('tenant_id',check_tenant,'slug',tenant_slug,'plan_code',plan,
      'plan_version',selected_version,'site_id',created_site_id,'site_name',new_site,
      'manager_subject',new_manager,'source_version',new_version,
      'camera_limit',plan_row.camera_limit,'max_retention_days',plan_row.max_retention_days,
      'hot_included_tb',plan_row.hot_included_tb,'monthly_usd',plan_row.monthly_usd));
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.site_manager.create:'||created_site_id);
  site_id:=created_site_id; operation_id:=created_operation_id;
  RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION platform_add_site_manager(uuid,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_add_site_manager(uuid,text,text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_operation(check_operation uuid)
RETURNS TABLE(id uuid,tenant_id uuid,site_id uuid,kind text,status text,attempts integer,last_error text,updated_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor_role smallint;
BEGIN
  actor_role:=public.platform_role();
  IF actor_role IS NULL THEN RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501'; END IF;
  RETURN QUERY SELECT o.id,o.tenant_id,o.site_id,o.kind,o.status,o.attempts,o.last_error,o.updated_at
    FROM public.platform_operations o WHERE o.id=check_operation
    AND (actor_role=1 OR EXISTS(SELECT 1 FROM public.platform_tenant_assignments a
      WHERE a.tenant_id=o.tenant_id AND a.subject=current_setting('app.subject',true)));
END $$;
REVOKE ALL ON FUNCTION platform_operation(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_operation(uuid) TO platform_api;

CREATE OR REPLACE FUNCTION platform_list_plans()
RETURNS TABLE(code text, version integer, camera_limit integer, max_retention_days integer,
  hot_included_tb numeric, monthly_usd numeric)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role() IS NULL THEN
    RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501';
  END IF;
  RETURN QUERY SELECT p.code,p.version,p.camera_limit,p.max_retention_days,p.hot_included_tb,p.monthly_usd
    FROM public.plans p ORDER BY p.code,p.version;
END $$;
REVOKE ALL ON FUNCTION platform_list_plans() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_list_plans() TO platform_api;

CREATE OR REPLACE FUNCTION platform_set_subscription(check_tenant uuid, new_plan text, new_version integer)
RETURNS TABLE(tenant_id uuid, operation_id uuid, plan_code text, plan_version integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor_role smallint; plan_row public.plans%ROWTYPE; created_operation uuid; new_source bigint;
BEGIN
  actor_role:=public.platform_role();
  IF actor_role IS NULL OR (actor_role=2 AND NOT EXISTS(
      SELECT 1 FROM public.platform_tenant_assignments
      WHERE subject=current_setting('app.subject',true) AND tenant_id=check_tenant)) THEN
    RAISE EXCEPTION 'Tenant not assigned' USING ERRCODE='42501';
  END IF;
  IF NOT EXISTS(SELECT 1 FROM public.tenants WHERE id=check_tenant AND status='active') THEN
    RAISE EXCEPTION 'Active tenant not found' USING ERRCODE='23503';
  END IF;
  SELECT * INTO plan_row FROM public.plans WHERE plans.code=new_plan AND plans.version=new_version;
  IF NOT FOUND THEN RAISE EXCEPTION 'Plan not found' USING ERRCODE='23503'; END IF;
  UPDATE public.tenants SET plan_code=new_plan, plan_version=new_version, source_version=source_version+1
    WHERE id=check_tenant RETURNING source_version INTO new_source;
  INSERT INTO public.platform_operations(tenant_id,kind)
    VALUES(check_tenant,'subscription.change') RETURNING id INTO created_operation;
  INSERT INTO public.platform_outbox(operation_id,kind,payload) VALUES(created_operation,'subscription.change',
    jsonb_build_object('tenant_id',check_tenant,'plan_code',new_plan,'plan_version',new_version,
      'source_version',new_source,'camera_limit',plan_row.camera_limit,
      'max_retention_days',plan_row.max_retention_days,'hot_included_tb',plan_row.hot_included_tb,
      'monthly_usd',plan_row.monthly_usd));
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.subscription.change:'||check_tenant);
  tenant_id:=check_tenant; operation_id:=created_operation; plan_code:=new_plan; plan_version:=new_version;
  RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION platform_set_subscription(uuid,text,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_set_subscription(uuid,text,integer) TO platform_api;

CREATE OR REPLACE FUNCTION platform_account_for_login(login text)
RETURNS TABLE(subject text, username text, email text, role smallint, status smallint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT u.subject,u.username,u.email,u.role,u.status FROM public.platform_users u
  WHERE u.status<>-1 AND (lower(u.username)=lower(btrim(login))
    OR (u.email IS NOT NULL AND lower(u.email)=lower(btrim(login))))
$$;
REVOKE ALL ON FUNCTION platform_account_for_login(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_account_for_login(text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_ip_allowed(caller text) RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  RETURN EXISTS(SELECT 1 FROM public.platform_ip_allowlist WHERE btrim(caller)::inet <<= cidr);
EXCEPTION WHEN invalid_text_representation THEN
  RETURN false;
END $$;
REVOKE ALL ON FUNCTION platform_ip_allowed(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_ip_allowed(text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_list_allowlist()
RETURNS TABLE(cidr text, note text) LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  RETURN QUERY SELECT a.cidr::text,a.note FROM public.platform_ip_allowlist a ORDER BY a.cidr;
END $$;
REVOKE ALL ON FUNCTION platform_list_allowlist() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_list_allowlist() TO platform_api;

CREATE OR REPLACE FUNCTION platform_add_allowlist(new_cidr text, new_note text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  INSERT INTO public.platform_ip_allowlist(cidr,note,created_by)
    VALUES(btrim(new_cidr)::cidr,left(coalesce(new_note,''),200),current_setting('app.subject',true));
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.allowlist.add:'||btrim(new_cidr));
END $$;
REVOKE ALL ON FUNCTION platform_add_allowlist(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_add_allowlist(text,text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_remove_allowlist(old_cidr text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  DELETE FROM public.platform_ip_allowlist WHERE cidr=btrim(old_cidr)::cidr;
  IF NOT FOUND THEN RAISE EXCEPTION 'Address not listed' USING ERRCODE='22023'; END IF;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.allowlist.remove:'||btrim(old_cidr));
END $$;
REVOKE ALL ON FUNCTION platform_remove_allowlist(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_remove_allowlist(text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_list_accounts(account_role smallint)
RETURNS TABLE(subject text, username text, email text, role smallint, status smallint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  RETURN QUERY SELECT u.subject,u.username,u.email,u.role,u.status FROM public.platform_users u
    WHERE u.role=account_role AND u.status<>-1 ORDER BY u.username NULLS LAST,u.subject;
END $$;
REVOKE ALL ON FUNCTION platform_list_accounts(smallint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_list_accounts(smallint) TO platform_api;

CREATE OR REPLACE FUNCTION platform_save_account(new_subject text, new_username text, new_email text, new_role smallint)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  IF new_role NOT IN (1,2) OR new_username !~ '^[a-z][a-z0-9._-]{1,62}$' THEN
    RAISE EXCEPTION 'Invalid account' USING ERRCODE='22023';
  END IF;
  INSERT INTO public.platform_users(subject,role,username,email,status,created_by)
    VALUES(new_subject,new_role,new_username,NULLIF(btrim(new_email),''),1,current_setting('app.subject',true));
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.account.create:'||new_username);
END $$;
REVOKE ALL ON FUNCTION platform_save_account(text,text,text,smallint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_save_account(text,text,text,smallint) TO platform_api;

CREATE OR REPLACE FUNCTION platform_set_account_status(account_subject text, new_status smallint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  IF new_status NOT IN (1,2,3,-1) OR account_subject=current_setting('app.subject',true) THEN
    RAISE EXCEPTION 'Invalid status' USING ERRCODE='22023';
  END IF;
  UPDATE public.platform_users SET status=new_status
    WHERE subject=account_subject AND role IN (1,2);
  IF NOT FOUND THEN RAISE EXCEPTION 'Account not found' USING ERRCODE='22023'; END IF;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.account.status:'||account_subject||':'||new_status);
END $$;
REVOKE ALL ON FUNCTION platform_set_account_status(text,smallint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_set_account_status(text,smallint) TO platform_api;

CREATE OR REPLACE FUNCTION platform_get_setting(setting_key text) RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role() IS NULL THEN RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501'; END IF;
  RETURN (SELECT value FROM public.platform_settings WHERE key=setting_key);
END $$;
REVOKE ALL ON FUNCTION platform_get_setting(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_get_setting(text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_set_setting(setting_key text, setting_value text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  IF setting_key<>'tenant_console_base' OR length(btrim(setting_value))<8 OR length(setting_value)>300 THEN
    RAISE EXCEPTION 'Invalid setting' USING ERRCODE='22023';
  END IF;
  INSERT INTO public.platform_settings(key,value) VALUES(setting_key,btrim(setting_value))
    ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value;
END $$;
REVOKE ALL ON FUNCTION platform_set_setting(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_set_setting(text,text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_list_tenant_managers()
RETURNS TABLE(subject text, username text, email text, status smallint, tenant_id uuid, slug text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE caller smallint;
BEGIN
  caller:=public.platform_role();
  IF caller IS NULL THEN RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501'; END IF;
  RETURN QUERY SELECT p.subject,p.username,p.email,p.status,p.tenant_id,t.slug
    FROM public.tenant_manager_profiles p JOIN public.tenants t ON t.id=p.tenant_id
    WHERE p.status<>-1 AND (caller=1 OR EXISTS(SELECT 1 FROM public.platform_tenant_assignments a
      WHERE a.subject=current_setting('app.subject',true) AND a.tenant_id=p.tenant_id))
    ORDER BY t.slug,p.username;
END $$;
REVOKE ALL ON FUNCTION platform_list_tenant_managers() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_list_tenant_managers() TO platform_api;

CREATE OR REPLACE FUNCTION platform_queue_manager(new_tenant uuid, new_subject text, new_username text,
  new_email text, new_status smallint) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE caller smallint; created_operation uuid;
BEGIN
  caller:=public.platform_role();
  IF caller IS NULL THEN RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501'; END IF;
  IF new_status=-1 AND caller<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  IF caller=2 AND (new_status NOT IN (1,2,3) OR NOT EXISTS(SELECT 1 FROM public.platform_tenant_assignments
      WHERE subject=current_setting('app.subject',true) AND tenant_id=new_tenant)) THEN
    RAISE EXCEPTION 'Tenant not assigned' USING ERRCODE='42501';
  END IF;
  IF new_status NOT IN (1,2,3,-1) THEN RAISE EXCEPTION 'Invalid status' USING ERRCODE='22023'; END IF;
  IF NOT EXISTS(SELECT 1 FROM public.tenant_manager_profiles
      WHERE subject=new_subject AND tenant_id=new_tenant AND status<>-1) THEN
    RAISE EXCEPTION 'Account not found' USING ERRCODE='22023';
  END IF;
  IF new_username IS NULL OR new_email IS NULL THEN
    SELECT COALESCE(new_username, p.username), COALESCE(new_email, p.email, '')
      INTO new_username, new_email
    FROM public.tenant_manager_profiles p
    WHERE p.subject=new_subject AND p.tenant_id=new_tenant;
  END IF;
  INSERT INTO public.platform_operations(tenant_id,kind) VALUES(new_tenant,'account.status')
    RETURNING id INTO created_operation;
  INSERT INTO public.platform_outbox(operation_id,kind,payload) VALUES(created_operation,'account.status',
    jsonb_build_object('tenant_id',new_tenant,'manager_subject',new_subject,'username',new_username,
      'email',new_email,'status',new_status));
  UPDATE public.tenant_manager_profiles SET status=new_status, username=COALESCE(new_username,username),
    email=COALESCE(NULLIF(new_email,''),email) WHERE subject=new_subject AND tenant_id=new_tenant;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.tenant_manager.status:'||new_subject||':'||new_status);
  RETURN created_operation;
END $$;
REVOKE ALL ON FUNCTION platform_queue_manager(uuid,text,text,text,smallint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_queue_manager(uuid,text,text,text,smallint) TO platform_api;

CREATE OR REPLACE FUNCTION platform_save_tenant_manager(new_tenant uuid, new_subject text, new_username text, new_email text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
  IF public.platform_role()<>1 THEN RAISE EXCEPTION 'Manager required' USING ERRCODE='42501'; END IF;
  IF new_username !~ '^[a-z][a-z0-9._-]{1,62}$' THEN RAISE EXCEPTION 'Invalid account' USING ERRCODE='22023'; END IF;
  INSERT INTO public.tenant_manager_profiles(subject,tenant_id,username,email,status,created_by)
    VALUES(new_subject,new_tenant,new_username,NULLIF(btrim(new_email),''),1,current_setting('app.subject',true));
  PERFORM public.platform_queue_manager(new_tenant,new_subject,new_username,NULLIF(btrim(new_email),''),1);
END $$;
REVOKE ALL ON FUNCTION platform_save_tenant_manager(uuid,text,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_save_tenant_manager(uuid,text,text,text) TO platform_api;
