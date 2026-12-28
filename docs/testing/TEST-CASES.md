# Test cases

The cases below describe the expected result of the current build. Automated cases are named in the Script column. How to run them is in the [test guide](TEST-GUIDE.md).

Fixture passwords are in `infra/compose/keycloak/orbro-platform-realm.json`, one value per username. Do not write passwords to logs while running a case.

| ID | Role | Step | Expected result | Script |
| --- | --- | --- | --- | --- |
| TC-LOGIN-01 | Platform manager | At http://127.0.0.1:5174, sign in as `platform` or `platform@example.com` with the fixture password. | Platform Console opens. Token issuer is `http://127.0.0.1:8080/realms/orbro-platform`, audience `platform-api`. | Manual, after Compose |
| TC-LOGIN-02 | Tenant manager | At http://127.0.0.1:5173, sign in as `alice` or `alice@example.com`. | Tenant `demo-a` opens, and the URL becomes `/t/demo-a`. | Manual |
| TC-LOGIN-03 | Tenant viewer | Sign in as `viewer` on the Platform Console. | HTTP 401. Message: no platform account, sign in on the Tenant Console. Red banner. | `tests/unit/test_accounts.py` for the wording; manual for the color |
| TC-LOGIN-04 | Platform manager | Sign in as `platform` on the Tenant Console. | HTTP 401. Message: no tenant account, sign in on the Platform Console. Red banner. | `tests/unit/test_accounts.py` |
| TC-LOGIN-05 | Platform manager | Username `platform`, wrong password. | HTTP 401. "That password does not match this username." Red banner. The request id is on a secondary line. | `tests/unit/test_accounts.py` for the wording |
| TC-LOGIN-06 | Account that is not Active | Set status 2, 3, or −1, then sign in. | HTTP 403. No token is issued. | `tests/unit/test_accounts.py` |
| TC-URL-01 | Configuration | Base `http://127.0.0.1:5173`, slug `demo-a`. | `http://127.0.0.1:5173/t/demo-a` | `tests/unit/test_accounts.py` |
| TC-URL-02 | Configuration | Base `https://{slug}.example.com`, slug `demo-a`. | `https://demo-a.example.com` | `tests/unit/test_accounts.py` |
| TC-NOTICE-01 | UI | Login error sentences, "Tick at least one site…", "Saved.", "Copy the password". | Red, red, green, amber, in that order. | `tests/unit/test_accounts.py` |
| TC-ACCT-01 | Platform manager | Create a platform manager from a machine whose IP is on the allowlist. | A one-time password is shown. The CommonDB row is Active. The Keycloak user is enabled. | Manual |
| TC-ACCT-02 | Platform manager | Remove every network, then create a platform manager. | HTTP 403, and the message includes the IP that was seen. | Manual |
| TC-ACCT-03 | Platform operator | Open Accounts when assigned only to `demo-a`. | Tenant managers of `demo-a` are visible. Create and delete buttons are absent. Active, Inactive, and Blocked can be set. | Manual |
| TC-MEMBER-01 | Tenant manager `alice` | On Members, tick "Demo site" and create `billing-hanoi`. | Member role is billing, limited to the ticked site. The password is shown once. | Manual |
| TC-MEMBER-02 | Tenant manager | Create without ticking a site. | "Tick at least one site this person can open." Red banner. | `tests/unit/test_accounts.py` for the sentence color |
| TC-MEMBER-03 | Tenant manager | Change their own status. | HTTP 422. Status does not change. | Manual |
| TC-PROV-01 | Platform manager | Provision a tenant while the provisioner is stopped, then start it again. | The operation stays provisioning or failed, and there is no active membership yet. After the restart, the inbox is applied once and the tenant is active. | `tests/integration/provision_tenant.py` and the [two-database gates](../DEPLOYMENT_TEST_PLAN.md) |
| TC-SEC-01 | `tenant_api` | Run the RLS script inside the tenant-api container. | Another tenant cannot be read. After the transaction, `app.tenant_id` is gone. | `tests/security/check_rls.py` |
| TC-SEC-02 | `platform_api` | Run the privilege script inside the platform-api container. | Functions can be executed. The camera table cannot be selected. | `tests/security/check_platform_db.py` |

Gates A–E (cross-tenant security, billing, source loss, multiple nodes, high load) remain in the [acceptance plan](../DEPLOYMENT_TEST_PLAN.md). They need a larger environment than one-host Compose.
