-- Local-only fixture identities match the Keycloak import. Never seed real customers this way.
INSERT INTO tenants(id,slug,plan_code,plan_version,status,source_version) VALUES
 ('11111111-1111-4111-8111-111111111111','demo-a','standard',1,'active',1),
 ('22222222-2222-4222-8222-222222222222','demo-b','business',1,'active',1)
ON CONFLICT DO NOTHING;
-- Dedicated platform operator; never grants tenant/media access implicitly.
INSERT INTO platform_users(subject,role) VALUES ('cccccccc-cccc-4ccc-8ccc-cccccccccccc',1),
 ('99999999-9999-4999-8999-999999999999',2)
ON CONFLICT DO NOTHING;
INSERT INTO sites(id,tenant_id,name,status,source_version) VALUES
 ('20000000-0000-4000-8000-000000000001','11111111-1111-4111-8111-111111111111','Demo site','active',1),
 ('20000000-0000-4000-8000-000000000002','22222222-2222-4222-8222-222222222222','Demo site B','active',1),
 ('20000000-0000-4000-8000-000000000003','11111111-1111-4111-8111-111111111111','Restricted demo site','active',1),
 ('20000000-0000-4000-8000-000000000004','11111111-1111-4111-8111-111111111111','File publisher fixtures','active',1)
ON CONFLICT DO NOTHING;
INSERT INTO platform_tenant_assignments(subject,tenant_id,granted_by) VALUES
 ('99999999-9999-4999-8999-999999999999','11111111-1111-4111-8111-111111111111',
  'cccccccc-cccc-4ccc-8ccc-cccccccccccc')
ON CONFLICT DO NOTHING;
