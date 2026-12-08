-- Platform authority is checked inside each privileged function. No direct table grants.
CREATE OR REPLACE FUNCTION platform_role() RETURNS smallint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT role FROM public.platform_users WHERE subject=current_setting('app.subject',true)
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
  offline bigint,reconnecting bigint,unknown bigint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE caller_role smallint;
BEGIN
  caller_role:=public.platform_role();
  IF caller_role IS NULL THEN
    RAISE EXCEPTION 'Platform access denied' USING ERRCODE='42501';
  END IF;
  RETURN QUERY SELECT t.id,t.slug,t.created_at,t.plan_code,t.plan_version,
    p.camera_limit,p.monthly_usd,count(c.id),
    count(c.id) FILTER (WHERE h.reported_at>=now()-interval '12 seconds' AND h.state='connected'),
    count(c.id) FILTER (WHERE h.reported_at>=now()-interval '12 seconds' AND h.state IN ('disconnected','decoder_stalled')),
    count(c.id) FILTER (WHERE h.reported_at>=now()-interval '12 seconds' AND h.state='reconnecting'),
    count(c.id) FILTER (WHERE h.reported_at IS NULL OR h.reported_at<now()-interval '12 seconds')
  FROM public.tenants t JOIN public.plans p ON (t.plan_code,t.plan_version)=(p.code,p.version)
  LEFT JOIN public.cameras c ON c.tenant_id=t.id AND c.deleted_at IS NULL
  LEFT JOIN public.camera_health h ON h.camera_id=c.id
  WHERE caller_role=1 OR EXISTS(SELECT 1 FROM public.platform_tenant_assignments a
    WHERE a.tenant_id=t.id AND a.subject=current_setting('app.subject',true))
  GROUP BY t.id,t.slug,t.created_at,t.plan_code,t.plan_version,p.camera_limit,p.monthly_usd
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

CREATE OR REPLACE FUNCTION platform_create_tenant(new_slug text,new_plan text,new_version integer,
  new_site text,new_manager text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor_role smallint; new_tenant uuid; new_site_id uuid;
BEGIN
  actor_role:=public.platform_role();
  IF actor_role IS NULL THEN RAISE EXCEPTION 'Platform role required' USING ERRCODE='42501'; END IF;
  IF new_slug !~ '^[a-z0-9][a-z0-9-]{2,62}$'
      OR nullif(btrim(new_site),'') IS NULL OR nullif(btrim(new_manager),'') IS NULL
      OR length(new_site)>100 OR length(new_manager)>200 THEN
    RAISE EXCEPTION 'Invalid tenant input' USING ERRCODE='22023';
  END IF;
  INSERT INTO public.tenants(slug,plan_code,plan_version)
    VALUES(new_slug,new_plan,new_version) RETURNING id INTO new_tenant;
  INSERT INTO public.sites(tenant_id,name)
    VALUES(new_tenant,new_site) RETURNING id INTO new_site_id;
  INSERT INTO public.tenant_memberships(tenant_id,subject,role)
    VALUES(new_tenant,new_manager,1);
  INSERT INTO public.tenant_site_grants(tenant_id,subject,site_id,granted_by)
    VALUES(new_tenant,new_manager,new_site_id,current_setting('app.subject',true));
  INSERT INTO public.tenant_policies(tenant_id,version,record_mode,retention_days,created_by)
    VALUES(new_tenant,1,'continuous',7,current_setting('app.subject',true));
  INSERT INTO public.usage_balances(tenant_id) VALUES(new_tenant);
  IF actor_role=2 THEN
    INSERT INTO public.platform_tenant_assignments(subject,tenant_id,granted_by)
      VALUES(current_setting('app.subject',true),new_tenant,current_setting('app.subject',true));
  END IF;
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.tenant.create:'||new_tenant);
  RETURN new_tenant;
END $$;
REVOKE ALL ON FUNCTION platform_create_tenant(text,text,integer,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_create_tenant(text,text,integer,text,text) TO platform_api;

CREATE OR REPLACE FUNCTION platform_add_site_manager(check_tenant uuid,new_site text,new_manager text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE actor_role smallint; site_id uuid; existing_role smallint;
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
  INSERT INTO public.sites(tenant_id,name) VALUES(check_tenant,new_site) RETURNING id INTO site_id;
  SELECT role INTO existing_role FROM public.tenant_memberships
    WHERE tenant_id=check_tenant AND subject=new_manager;
  IF existing_role IS NOT NULL AND existing_role<>1 THEN
    RAISE EXCEPTION 'Subject already has another tenant role' USING ERRCODE='23505';
  END IF;
  INSERT INTO public.tenant_memberships(tenant_id,subject,role)
    VALUES(check_tenant,new_manager,1) ON CONFLICT DO NOTHING;
  INSERT INTO public.tenant_site_grants(tenant_id,subject,site_id,granted_by)
    VALUES(check_tenant,new_manager,site_id,current_setting('app.subject',true));
  INSERT INTO public.platform_audit_events(subject,action)
    VALUES(current_setting('app.subject',true),'platform.site_manager.create:'||site_id);
  RETURN site_id;
END $$;
REVOKE ALL ON FUNCTION platform_add_site_manager(uuid,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_add_site_manager(uuid,text,text) TO platform_api;
