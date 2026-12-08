-- Local dev runtime role. Provision secrets outside SQL in production.
SELECT format('CREATE ROLE platform_api LOGIN PASSWORD %L', :'platform_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='platform_api') \gexec
SELECT format('ALTER ROLE platform_api PASSWORD %L', :'platform_password') \gexec
SELECT format('CREATE ROLE tenant_api LOGIN PASSWORD %L', :'tenant_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tenant_api') \gexec
SELECT format('ALTER ROLE tenant_api PASSWORD %L', :'tenant_password') \gexec
SELECT format('CREATE ROLE media_runtime LOGIN PASSWORD %L', :'media_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='media_runtime') \gexec
SELECT format('ALTER ROLE media_runtime PASSWORD %L', :'media_password') \gexec
SELECT format('CREATE ROLE platform_worker LOGIN BYPASSRLS PASSWORD %L', :'worker_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='platform_worker') \gexec
SELECT format('ALTER ROLE platform_worker PASSWORD %L', :'worker_password') \gexec
-- Previous dev role must not retain broad access after the service split.
SELECT 'ALTER ROLE platform_runtime NOLOGIN'
 WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname='platform_runtime') \gexec
