SELECT format('CREATE ROLE tenant_api LOGIN PASSWORD %L', :'tenant_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tenant_api') \gexec
SELECT format('ALTER ROLE tenant_api PASSWORD %L', :'tenant_password') \gexec
SELECT format('CREATE ROLE media_runtime LOGIN PASSWORD %L', :'media_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='media_runtime') \gexec
SELECT format('ALTER ROLE media_runtime PASSWORD %L', :'media_password') \gexec
SELECT format('CREATE ROLE tenant_worker LOGIN BYPASSRLS PASSWORD %L', :'worker_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tenant_worker') \gexec
SELECT format('ALTER ROLE tenant_worker PASSWORD %L', :'worker_password') \gexec
SELECT format('CREATE ROLE tenant_provisioner LOGIN PASSWORD %L', :'provisioner_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tenant_provisioner') \gexec
SELECT format('ALTER ROLE tenant_provisioner PASSWORD %L', :'provisioner_password') \gexec
