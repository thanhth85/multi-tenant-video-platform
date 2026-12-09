-- Local development credentials; deployment injects managed secrets.
SELECT format('CREATE ROLE platform_api LOGIN PASSWORD %L', :'platform_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='platform_api') \gexec
SELECT format('ALTER ROLE platform_api PASSWORD %L', :'platform_password') \gexec
SELECT format('CREATE ROLE common_dispatcher LOGIN PASSWORD %L', :'dispatcher_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='common_dispatcher') \gexec
SELECT format('ALTER ROLE common_dispatcher PASSWORD %L', :'dispatcher_password') \gexec
