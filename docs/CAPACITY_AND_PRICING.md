# Multi-Tenant Video Surveillance Platform v0.4 — capacity and pricing assumptions

These prices are illustrative prototype inputs in `backend/sql/common/schema.sql` and `backend/sql/tenant/schema.sql`, not a vendor quotation or a validated commercial offer. Decimal units: 1 TB = 10^12 bytes. The simulator assumes constant average bitrate, 24-hour days and a selected event duty cycle. Real invoices need contracts, region, redundancy, compliance, egress mix, compute cost and taxes.

| Plan v1 | Monthly base USD | Cameras | Max retention | Included hot TB |
| --- | ---: | ---: | ---: | ---: |
| Standard | 4,000 | 1,000 | 30 days | 10 |
| Business | 10,000 | 3,000 | 90 days | 25 |
| Enterprise | 16,000 | 5,000 | 365 days | 50 |

Prototype overage assumptions: $40/TB-month hot (above included), $15/TB-month archive, $120/TB egress. The replay algorithm integrates hot/archive bytes over UTC month time and adds event egress. The API provides a provisional replay and an immutable closed-month snapshot, but the snapshot lacks a late-event cutoff. Plan changes within a month, minimum commitments, taxes, discounts and archive lifecycle are unsupported.

At 2 Mbps, a continuous stream produces `2,000,000 / 8 × 86,400 = 21.6 GB/day`. 1,000 cameras produce 21.6 TB/day and 648 TB/30 days. The Standard plan thus exceeds its included 10 TB by 638 TB in a steady 30-day snapshot; the displayed plan base price alone is not a realistic 24/7 total. For 100 tenants of 1,000–5,000 cameras, aggregate ingest is 200–1,000 Gbps and 2.16–10.8 PB/day. At 15% event duty cycle it is 0.324–1.62 PB/day before pre/post-roll and overhead. Retention for a year at this scale requires separate hot/cold tier and site/network economics; no 3-node capacity claim follows from this arithmetic.

The Compose 10-second segment is deliberately short for integration feedback. At 500,000 continuously recorded cameras it would create about **50,000 segment PUTs/second**, or 4.32 billion objects/day before retries; this scanner/MinIO layout cannot handle that. Production segment duration, aggregation, object partitioning, queue fan-out and storage pricing must be selected from benchmarked request-rate and recovery-point tradeoffs.

Quota contract today: reject registration beyond camera count and policy retention beyond plan; recorder meters committed segments and operations alerts at 80/100/120% of included hot bytes. Storage overage is **soft**: it does not stop recording. Archive bytes are supported by the ledger API but no archive mover runs. Before billing, reconcile object inventory with the manifest and ledger, define late-event cutoffs and real plan-effective periods, and validate total cost against site/network/object/compute spending.
