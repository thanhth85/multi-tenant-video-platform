# Deployment model and backup

[Staging model](staging/README.md) describes independent site gateways, media ownership, three failure domains, secret sources and network tests. `staging/namespace-and-policy.yaml` is a partial deny-by-default example; it blocks the application until all allowed paths and DNS/IdP/ingress are configured. It is not a turnkey production deployment.

`backup.sh` exports PostgreSQL metadata to a separately configured object alias with SHA-256; `restore_verify.sh` verifies and restores into an isolated empty DB. Add WAL/PITR, object-byte replication, automated restore drills, TLS/mTLS, certificate rotation and measured RPO/RTO before promotion. The fresh Compose SQL bootstrap is not a production migration framework.
