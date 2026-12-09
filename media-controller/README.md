# Media controller

`worker.py` probes configured MediaMTX nodes, keeps a lease and epoch per camera in PostgreSQL, assigns cameras below node capacity and renews leases every ten seconds. `/api/v1/tenants/{tenant_id}/cameras/{id}/route` returns a short-lived camera/path-scoped WHEP grant only while an assignment lease is valid. A failed node eventually expires its routes.

The Compose configuration has one media origin. Multi-origin ingestion, reader replicas, gateway redirection acknowledgements, epoch fencing at publishers/recorder, ICE/TURN and double-writer prevention are **not implemented**. Do not scale `mediamtx` replicas without those controls.
