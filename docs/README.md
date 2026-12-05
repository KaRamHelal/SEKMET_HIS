# SEKMET HIS Documentation

- [Engineering Highlights & Developing-Country Hospital Design](ENGINEERING_HIGHLIGHTS.md) — full technical overview of capabilities, benchmarks, and developing-country hospital workflows
- [Repository Structure Map](REPOSITORY_MAP.md) — 3-tier breakdown separating original SEKMET engineering from modernized upstream foundations
- [Build & Deployment Flags Reference](BUILD_AND_DEPLOY_FLAGS.md) — source-verified CLI flags, environment variables, secrets lifecycle, GC thresholds, and build targets
- [`architecture/`](architecture/README.md) — durable system design
- [Searchable architecture explorer](architecture/system-graph.html) *(clone &amp; open locally in a browser)* — generated first-party source, assembly, build, service, and storage relationships
- [Architecture graph](architecture/system-overview.md#architecture-graph) — logical owners, public entry, EIP boundaries, and analytics flow
- [`decisions/`](decisions/README.md) — accepted architectural decisions
- [`knownbugs/`](knownbugs/README.md) — accepted, unresolved product and runtime defects
- [`operations/`](operations/README.md) — durable build, deployment, and operations runbooks
- [Patient creation and propagation](architecture/patient-creation.md) — native O3/OpenMRS patient creation and downstream propagation

Architecture and operations pages describe stable ownership and supported procedures. Exact topology, build, and release values remain owned by executable manifests and scripts linked from each document. Live runtime identity belongs in `/opt/srx-his-state/live-stack.json` on the deployment host.

Do not copy secrets, transient release IDs, browser profiles, or mutable runtime observations into durable documentation.
