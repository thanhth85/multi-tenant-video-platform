# Recorder

MediaMTX writes fMP4 segments to a shared volume. `worker.py` waits for a quiet file, reads its duration, selects the policy effective at segment start, filters event windows, computes SHA-256, uploads to MinIO, commits a manifest plus usage delta, and removes the local segment. It retries deterministic object keys after a crash. Expired objects are removed unless a legal hold is active; deletion produces a negative storage delta.

A quiet file is not a strict completed-segment signal if a source stalls. Use MediaMTX completion hooks or an atomic finalized queue before production. The scanner is single-host and scans the full spool tree; at fleet scale use partitioned durable queues, object/manifest inventory reconciliation, bounded site video spool, retention compliance controls and replica/failure tests. Playback uses an authorized backend byte-range endpoint; the React pilot downloads one segment into memory.
