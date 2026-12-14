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
UPDATE platform_users SET username='platform', email='platform@example.com', status=1
  WHERE subject='cccccccc-cccc-4ccc-8ccc-cccccccccccc';
UPDATE platform_users SET username='platform-operator', email='platform-operator@example.com', status=1
  WHERE subject='99999999-9999-4999-8999-999999999999';
INSERT INTO platform_ip_allowlist(cidr, note, created_by) VALUES
 ('127.0.0.1/32','loopback','bootstrap'),
 ('::1/128','loopback','bootstrap'),
 ('10.0.0.0/8','private','bootstrap'),
 ('172.16.0.0/12','private','bootstrap'),
 ('192.168.0.0/16','private','bootstrap')
ON CONFLICT DO NOTHING;
INSERT INTO platform_settings(key, value) VALUES ('tenant_console_base','http://127.0.0.1:5173')
ON CONFLICT DO NOTHING;
INSERT INTO tenant_manager_profiles(subject, tenant_id, username, email, status, created_by) VALUES
 ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa','11111111-1111-4111-8111-111111111111','alice','alice@example.com',1,'bootstrap'),
 ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb','22222222-2222-4222-8222-222222222222','bob','bob@example.com',1,'bootstrap'),
 ('77777777-7777-4777-8777-777777777777','11111111-1111-4111-8111-111111111111','site-manager','site-manager@example.com',1,'bootstrap')
ON CONFLICT (subject) DO UPDATE SET username=EXCLUDED.username, email=EXCLUDED.email, status=EXCLUDED.status,
  tenant_id=EXCLUDED.tenant_id;
