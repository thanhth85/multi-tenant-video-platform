-- Local-only fixture identities match the Keycloak import. Never seed real customers this way.
INSERT INTO tenants(id,slug,plan_code,plan_version,status,source_version) VALUES
 ('11111111-1111-4111-8111-111111111111','demo-a','standard',1,'active',1),
 ('22222222-2222-4222-8222-222222222222','demo-b','business',1,'active',1)
ON CONFLICT DO NOTHING;
INSERT INTO sites(id,tenant_id,name,status,source_version) VALUES
 ('20000000-0000-4000-8000-000000000001','11111111-1111-4111-8111-111111111111','Demo site','active',1),
 ('20000000-0000-4000-8000-000000000002','22222222-2222-4222-8222-222222222222','Demo site B','active',1),
 ('20000000-0000-4000-8000-000000000003','11111111-1111-4111-8111-111111111111','Restricted demo site','active',1),
 ('20000000-0000-4000-8000-000000000004','11111111-1111-4111-8111-111111111111','File publisher fixtures','active',1)
ON CONFLICT DO NOTHING;
INSERT INTO gateway_agents(id,tenant_id,site_id,secret_hash) VALUES
 ('30000000-0000-4000-8000-000000000001','11111111-1111-4111-8111-111111111111',
  '20000000-0000-4000-8000-000000000001',digest(:'gateway_secret','sha256'))
ON CONFLICT (id) DO UPDATE SET secret_hash=EXCLUDED.secret_hash;
INSERT INTO media_nodes(id,webrtc_base,capacity) VALUES ('local-origin','http://127.0.0.1:8889',1000)
ON CONFLICT (id) DO UPDATE SET webrtc_base=EXCLUDED.webrtc_base;
INSERT INTO tenant_memberships(tenant_id,subject,role) VALUES
 ('11111111-1111-4111-8111-111111111111','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',1),
 ('22222222-2222-4222-8222-222222222222','bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',1),
 ('11111111-1111-4111-8111-111111111111','dddddddd-dddd-4ddd-8ddd-dddddddddddd',2),
 ('11111111-1111-4111-8111-111111111111','eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',3),
 ('11111111-1111-4111-8111-111111111111','ffffffff-ffff-4fff-8fff-ffffffffffff',4),
 ('11111111-1111-4111-8111-111111111111','77777777-7777-4777-8777-777777777777',1)
ON CONFLICT DO NOTHING;
UPDATE tenant_memberships SET username='alice', email='alice@example.com', status=1
  WHERE tenant_id='11111111-1111-4111-8111-111111111111' AND subject='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
UPDATE tenant_memberships SET username='bob', email='bob@example.com', status=1
  WHERE tenant_id='22222222-2222-4222-8222-222222222222' AND subject='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
UPDATE tenant_memberships SET username='operator', email='operator@example.com', status=1
  WHERE tenant_id='11111111-1111-4111-8111-111111111111' AND subject='dddddddd-dddd-4ddd-8ddd-dddddddddddd';
UPDATE tenant_memberships SET username='viewer', email='viewer@example.com', status=1
  WHERE tenant_id='11111111-1111-4111-8111-111111111111' AND subject='eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee';
UPDATE tenant_memberships SET username='billing', email='billing@example.com', status=1
  WHERE tenant_id='11111111-1111-4111-8111-111111111111' AND subject='ffffffff-ffff-4fff-8fff-ffffffffffff';
UPDATE tenant_memberships SET username='site-manager', email='site-manager@example.com', status=1
  WHERE tenant_id='11111111-1111-4111-8111-111111111111' AND subject='77777777-7777-4777-8777-777777777777';
INSERT INTO tenant_site_grants(tenant_id,subject,site_id,granted_by) VALUES
 ('11111111-1111-4111-8111-111111111111','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
  '20000000-0000-4000-8000-000000000001','bootstrap'),
 ('22222222-2222-4222-8222-222222222222','bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
  '20000000-0000-4000-8000-000000000002','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','dddddddd-dddd-4ddd-8ddd-dddddddddddd',
  '20000000-0000-4000-8000-000000000001','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',
  '20000000-0000-4000-8000-000000000001','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','ffffffff-ffff-4fff-8fff-ffffffffffff',
  '20000000-0000-4000-8000-000000000001','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
  '20000000-0000-4000-8000-000000000003','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
  '20000000-0000-4000-8000-000000000004','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','dddddddd-dddd-4ddd-8ddd-dddddddddddd',
  '20000000-0000-4000-8000-000000000004','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',
  '20000000-0000-4000-8000-000000000004','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','ffffffff-ffff-4fff-8fff-ffffffffffff',
  '20000000-0000-4000-8000-000000000003','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','ffffffff-ffff-4fff-8fff-ffffffffffff',
  '20000000-0000-4000-8000-000000000004','bootstrap'),
 ('11111111-1111-4111-8111-111111111111','77777777-7777-4777-8777-777777777777',
  '20000000-0000-4000-8000-000000000003','bootstrap')
ON CONFLICT DO NOTHING;
INSERT INTO tenant_policies(tenant_id,version,record_mode,retention_days,created_by) VALUES
 ('11111111-1111-4111-8111-111111111111',1,'continuous',7,'bootstrap'),
 ('22222222-2222-4222-8222-222222222222',1,'event',30,'bootstrap')
ON CONFLICT DO NOTHING;
INSERT INTO cameras(id,tenant_id,name,source_url,stream_path,site_id) VALUES
 ('10000000-0000-4000-8000-000000000001','11111111-1111-4111-8111-111111111111','Demo 1','rtsp://mediamtx:8554/t/11111111-1111-4111-8111-111111111111/demo1','t/11111111-1111-4111-8111-111111111111/demo1','20000000-0000-4000-8000-000000000004'),
 ('10000000-0000-4000-8000-000000000002','11111111-1111-4111-8111-111111111111','Demo 2','rtsp://mediamtx:8554/t/11111111-1111-4111-8111-111111111111/demo2','t/11111111-1111-4111-8111-111111111111/demo2','20000000-0000-4000-8000-000000000004'),
 ('10000000-0000-4000-8000-000000000003','11111111-1111-4111-8111-111111111111','Demo 3','rtsp://mediamtx:8554/t/11111111-1111-4111-8111-111111111111/demo3','t/11111111-1111-4111-8111-111111111111/demo3','20000000-0000-4000-8000-000000000004'),
 ('10000000-0000-4000-8000-000000000004','11111111-1111-4111-8111-111111111111','Demo 4','rtsp://mediamtx:8554/t/11111111-1111-4111-8111-111111111111/demo4','t/11111111-1111-4111-8111-111111111111/demo4','20000000-0000-4000-8000-000000000004')
ON CONFLICT (id) DO UPDATE SET site_id=EXCLUDED.site_id;
-- Grant demo publishers only these four paths; never share the fixture secret with real sites.
INSERT INTO cameras(id,tenant_id,name,source_url,stream_path,site_id) VALUES
 ('10000000-0000-4000-8000-000000000005','11111111-1111-4111-8111-111111111111',
  'Site gateway demo','rtsp://source-mediamtx:8554/edge1',
  't/11111111-1111-4111-8111-111111111111/edge1',
  '20000000-0000-4000-8000-000000000001')
ON CONFLICT DO NOTHING;
-- Intentional offline camera to prove site-level denial inside the same tenant.
INSERT INTO cameras(id,tenant_id,name,source_url,stream_path,site_id) VALUES
 ('10000000-0000-4000-8000-000000000006','11111111-1111-4111-8111-111111111111',
  'Restricted site test (offline)','rtsp://source-mediamtx:8554/restricted',
  't/11111111-1111-4111-8111-111111111111/restricted',
  '20000000-0000-4000-8000-000000000003')
ON CONFLICT DO NOTHING;
INSERT INTO publisher_credentials(camera_id,tenant_id,secret_hash)
SELECT id,tenant_id,digest(:'publisher_secret','sha256') FROM cameras
WHERE id IN ('10000000-0000-4000-8000-000000000001',
 '10000000-0000-4000-8000-000000000002',
 '10000000-0000-4000-8000-000000000003',
 '10000000-0000-4000-8000-000000000004')
ON CONFLICT (camera_id) DO UPDATE SET secret_hash=excluded.secret_hash;
