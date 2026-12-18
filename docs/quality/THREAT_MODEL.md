# Threat Model (lightweight, pre-implementation)

Context: offline, air-gapped laptop(s) at a rescue site; browser clients on a local network; **public GitHub repository**. Review at the start of every slice that adds an input or an interface.

| Surface | Threats | Required mitigations |
|---|---|---|
| Local file ingestion (waveforms, scans, images) | Malformed or huge files, decompression bombs, NaN/Inf, path traversal, parser bugs | Size/shape/dtype limits, schema validation, safe parsers only (no pickle, no `eval`), no path from user input, fail closed |
| User-controlled parameters | Out-of-range values leading to wrong or unsafe engineering output | Bounds + units validation; echo assumptions in results |
| REST / WebSocket API | Unauthenticated access from anyone on the LAN, cross-origin requests from a browser, oversized messages, error leakage | Bind to localhost by default; LAN exposure is explicit opt-in with a session token; Origin check; message size limit; generic errors |
| Local networking | Sniffing/spoofing on an open Wi-Fi | Treat LAN as hostile; no secrets in transit assumed safe without TLS; document the residual risk |
| Peer-to-peer sync (if built) | Tampered or replayed data from a peer | Not specified in requirements; do not build until scoped, then sign/validate payloads |
| Dependencies / supply chain | Malicious or vulnerable packages, unpinned versions | Lockfiles, pinned versions, audit scans, minimal dependencies, prefetched offline mirror verified by hash |
| Offline deployment | Hidden network calls, CDN assets, telemetry | Vendored assets, test with network blocked |
| Repository (public) | Leaked secrets, licensed or sensitive datasets, blind eval data | gitleaks, secret-scan hook, `.gitignore` data rules, dataset provenance file |
| Safety integrity | Hardcoded or overconfident results shown as safe | No fabricated results; show uncertainty and assumptions; "decision support, not certified" banner in the UI |

Residual risks are recorded in `SECURITY_AUDIT.md` as Informational or Accepted Risk, with a reason.
