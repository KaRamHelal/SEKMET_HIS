# System overview

## Supported product

SEKMET HIS is an integrated Ozone/OpenMRS hospital information system. OpenMRS
owns the clinical record and O3 presents it. Odoo owns finance, inventory, and
human resources. SENAITE owns central laboratory execution and results, while
OpenMRS retains point-of-care entry and emergency downtime fallback. Orthanc
owns DICOM/PACS state and worklists, while OpenMRS retains the signed Imaging
Order and clinical report. Ozone Analytics produces projections read by
Superset.

## Architecture graph

Open the [searchable architecture explorer](system-graph.html) from your local
checkout in a browser. It is a generated, self-contained HTML document: no
server, installation, external assets or account is required. GitHub shows its
source; open the checked-out file to use the explorer. The Mermaid views below
provide the application overview. Both are explanatory projections of existing
source owners, not a second inventory or evidence of live acceptance.

The explorer covers declared first-party relationships across imported owners,
OpenMRS OMODs, Maven modules, O3 and other JavaScript packages, Odoo addons,
Python distributions, Go modules, retained Android projects, build units,
Bake targets, Docker stages, Compose services, database identity variables,
mounts, volumes and networks. Third-party libraries stay in their linked native
dependency records. Source presence, build selection and deployment are separate
facts. A retained package is never labelled as a running feature.

### Read and navigate

1. Choose a **View**, then search by name, source path or provenance. The
   default view lists services; choose **All kinds** for a repository-wide
   search. **Source status** distinguishes assembled, reactor, retained and
   declared entries.
2. Select a component. Its source links identify the owning manifests or
   declarations. The diagram places consumers on the left and dependencies or
   contained components on the right. Select a neighbour to continue tracing;
   each node also has a shareable URL fragment.
3. Diagram pages show a bounded neighbourhood. **Relationship evidence** lists
   every edge across its pages, with its own label and source link. Select
   **Transitive dependencies** or **Transitive consumers** for change-impact
   navigation. These walks skip provenance and aggregate edges (`contains`,
   `source owner` and the whole-reactor `reactor input`) because ownership is
   not a dependency, and per-image build impact belongs to the stack
   contract's `@maven-production:` selectors, which the graph draws as `build
   input` and `includes`. Direct relationships still list those edges. Test,
   optional and declaration edges stay in the walks with their labels:
   reachability is conservative, not a rebuild schedule.
4. **Save SVG** exports the currently displayed neighbourhood, not the complete
   repository. Coverage counts, generation inputs and interpretation limits
   remain available below the graph. Keyboard navigation and a narrow-screen
   layout are supported.

An OMOD is **packaged from** the one child Maven module that its distro
consumes, so a walk from `openmrs` reaches the module's api and its producers.
An EIP routes mount such as `${EIP_OPENMRS_SENAITE_ROUTES_PATH}` has a
**distro binary** edge to its route JAR. That edge joins the Ozone utils
export `$DISTRO_PATH/binaries/<dir>` to the Ozone distro POM item copied
there. Both resolutions fail closed rather than draw a guess.

In the explorer, an arrow runs **consumer → dependency or contained component**.
It does not mean that patient data flows in that direction. In the Mermaid
views, arrows follow their labels: public requests, business propagation,
secret materialization, storage use or release progression. Dashed arrows mark
a separately authorized path or an explicit reference relationship, never
an unimplemented path silently promoted to live status.

### Application ownership and business propagation

```mermaid
flowchart LR
  O3["O3 clinical UI"] -->|"clinical APIs"| OpenMRS["OpenMRS clinical record"]
  Legacy["LegacyUI administration"] -->|"native administration"| OpenMRS
  OpenMRS <-->|"clinical and financial propagation"| EIPOdoo["eip-odoo-openmrs"]
  EIPOdoo <-->|"native Odoo and FHIR calls"| Odoo["Odoo finance, inventory and HR"]
  OpenMRS <-->|"orders and results"| EIPLab["eip-openmrs-senaite"]
  EIPLab <-->|"laboratory calls"| SENAITE["SENAITE central laboratory"]
  OpenMRS <-->|"orders and clinical attachments"| EIPPacs["eip-openmrs-orthanc"]
  EIPPacs <-->|"worklists and DICOM changes"| Orthanc["Orthanc PACS"]
  OpenMRS -->|"FHIR Proxy reads"| FHIROdoo["fhir-odoo"]
  FHIROdoo -->|"bounded native reads"| Odoo
  OpenMRS -.->|"authorized ERP facade commands"| Odoo
  POCT["Bedside and downtime result entry"] -->|"native clinical observations"| OpenMRS
```

Each EIP pair runs the shared source-built `eip-client` host with independently
packaged route JARs. Its transport state, retries, correlation and idempotency
remain with that pair. An EIP arrow is an application boundary, not permission
for one application to write another application's database. See
[application boundaries and data flow](application-boundaries-and-data-flow.md).

The dashed ERP edge represents the OpenMRS ERP facade extension used by the O3
outpatient cashier desk. It invokes Odoo native methods as the signed-in actor;
Odoo remains the sole financial writer (see
[finance architecture](hospital-finance-interoperability.md)). OpenMRS retains
point-of-care and clinical downtime observations without acting as a reverse
result writer into SENAITE. LegacyUI is packaged for administration and
compatibility functionality, not as a second clinical frontend.

### Public edge, identity and access

```mermaid
flowchart LR
  Browser["Staff browser"] -->|"HTTPS"| Edge["Reverse Proxy / TLS Edge"]
  Verifier["Authorized external FHIR partner"] -->|"bounded FHIR requests"| Edge
  Edge --> Portal["Portal and launcher"]
  Edge --> Authority["SEKMET Authority"]
  Edge --> Keycloak["Keycloak realm sekmet"]
  Edge --> Clinical["O3 and OpenMRS APIs"]
  Edge --> ERP["Odoo UI"]
  Edge --> Lab["SENAITE UI"]
  Edge --> PACS["Radiology and viewer paths"]
  Edge --> Analytics["Superset UI"]
  Portal -->|"portal OIDC session"| Keycloak
  Authority -->|"delegated managed collections"| Keycloak
  Clinical -->|"authentication adapter"| Keycloak
  ERP -->|"OIDC"| Keycloak
  Lab -->|"OIDC"| Keycloak
  Analytics -->|"OIDC"| Keycloak
  PACS -->|"internal authorization companion"| PACSAuth["orthanc-auth-service"]
  PACSAuth -->|"identity and permissions"| Keycloak
```

The [edge contract](../../deploy/EDGE_CONTRACT.md) owns exact public host and
upstream mappings. nginx publishes the application surfaces behind the TLS
edge; internal database, EIP, FHIR facade, Kafka, Connect, Flink, Redis, and
operational endpoints are not independent public services. Radiology viewer
paths remain inside the Orthanc boundary (see
[radiology architecture](radiology-pacs.md)).

Keycloak owns authentication and credentials; each application enforces its
native authorization. The launcher reflects grants and does not grant them.
SEKMET Authority is the managed-access owner. The two managed identities serve
distinct purposes: `golden-test` (`sekmettest`) for technical diagnostics and
`hospital-admin` (`sekmet-50`) for hospital operations. See
[managed profiles](sekmet-managed-access-profiles.md) and
[identity and session](identity-edge-and-session.md).

External FHIR partner access uses the dedicated read-only `sekmet-partner`
client without establishing a new system of record. Follow the
[FHIR boundary documentation](fhir/README.md) and
[partner access runbook](../operations/fhir-partner-access.md).

### Analytics and operational support

```mermaid
flowchart LR
  OpenMRS["OpenMRS MariaDB changes"] -->|"CDC"| Connect["Kafka Connect and Debezium"]
  Odoo["Odoo PostgreSQL changes"] -->|"CDC"| Connect
  Connect -->|"events"| Kafka["Kafka"]
  Kafka -->|"streams"| Flink["Flink projections"]
  Flink -->|"projection writes"| AnalyticsDB["Analytics PostgreSQL"]
  Superset["Superset web"] -->|"dataset reads"| AnalyticsDB
  Superset -->|"jobs and cache"| Redis["Redis"]
  Worker["Superset worker"] -->|"Celery broker and results"| Redis
  Worker -->|"queries"| AnalyticsDB
  Superset -->|"native metadata"| SupersetDB["Superset PostgreSQL"]
  Kafka -->|"broker coordination"| Zookeeper["ZooKeeper"]
  Services["Application containers"] -->|"logs"| Agent["Grafana agent"]
  Agent -->|"log transport"| Loki["Loki"]
  Backup["Existing backup owner"] -.->|"declared state mounts"| State["Persistent application state"]
```

Analytics is a projection, never an operational writer. The explorer includes
terminating setup/migration jobs and database reconcilers as service declarations;
they are not additional long-running applications. Native lifecycle commands own
their ordering and readbacks. [Analytics architecture](analytics.md) explains
connector, job, and dataset verification. The backup node denotes the Restic
backup service; disaster-recovery verification procedures are documented in
[Persistent state, seeding and recovery](../operations/persistent-state-seeding-and-recovery.md).

### Stores and secret authority

```mermaid
flowchart LR
  OpenMRS["OpenMRS"] -->|"clinical database"| MariaDB["MariaDB service"]
  EIP["Existing EIP pairs"] -->|"management transport databases"| MariaDB
  EIP -->|"offsets, history and pair cursors"| Homes["Persistent EIP homes"]
  Odoo["Odoo"] -->|"ERP database"| PostgreSQL["PostgreSQL service"]
  Keycloak["Keycloak"] -->|"identity database and schema"| PostgreSQL
  SENAITE["SENAITE"] -->|"RelStorage"| PostgreSQL
  Superset["Superset"] -->|"metadata and analytics datasets"| PostgreSQL
  Orthanc["Orthanc"] -->|"index and storage configuration"| PACSState["Native PACS persistent state"]
  Apps["Application services"] -->|"native files and volumes"| AppState["Application persistent state"]
  OpenBao["OpenBao: separate secrets project"] -->|"retained secret state"| Raft["Protected Raft and audit volumes"]
  OpenBao -->|"boot-owned materialization"| Secrets["Transient application.env"]
  Secrets -->|"declared consumers"| Lifecycle["Release wrapper and native reconcilers"]
  Lifecycle -->|"complete paired reconciliation"| Profiles["golden-test and hospital-admin"]
```

The explorer preserves symbolic database identities and exact mount declarations
without reading secret values. A physical PostgreSQL service hosts several
separately owned databases; shared infrastructure does not collapse their
application ownership. Files, binary data, retry state and broker state need
both their native owners and appropriate recovery evidence.

OpenBao's separate `srx-his-secrets` project is the accepted independent secret
owner, not a second hospital stack. Its build stages and Go source modules are
included. The [deployment-secret architecture](deployment-secret-authority.md)
and [OpenBao runbook](../operations/openbao-deployment-secrets.md) own boot,
custody, materialization and rotation. The complete generated secret document
is never an input to this graph.

### Source to release lifecycle

```mermaid
flowchart TB
  Sources["Pinned imports and SEKMET source"] -->|"native manifests"| Assemblies["OMOD, O3, addon and other assemblies"]
  Assemblies -->|"source and dependency closure"| Build["Stack contract and source build graph"]
  Main["Exact source revision"] -->|"immutable source selection"| Build
  Build -->|"image IDs, input digests and distro"| Candidate["Exact release manifest"]
  Candidate -->|"build or deploy-release lifecycle"| Converge["Activation and native convergence"]
  Converge -->|"paired identity and native readbacks"| Ready["Ready exact release"]
  Ready -->|"live verification and pinning"| Pinned["Verified release receipt"]
  Converge -->|"active receipt"| Live["Canonical live-stack.json"]
```

[Build and provenance](build-release-and-provenance.md) and the
[release runbook](../operations/vps-build-release-deploy.md) own this lifecycle.
`build --build-only` is the inert diagnostic boundary; `deploy-release` owns
existing-release selection and complete convergence. All releases converge into
the single canonical Compose project (`ozone-docker-compose`) with state at
`/opt/srx-his-state`.

## Coverage and maintenance ownership

| View | Existing executable or native owner | Interpretation |
|---|---|---|
| Source provenance and selected assemblies | [Component lock](../../deploy/application-component-lock.json), [import manifest](../../import-manifest.csv), [component graph tool](../../tools/application-component-graph.py) | Imported, assembled and retained are different statuses |
| Maven local producers and inheritance | [Maven lineage owner](../../tools/maven-cache-lineage.py), reactor POMs | Same local dependency interpretation as release fingerprints; `distro`, `frontend`, `orthanc` profiles are shown |
| O3 and other JS packages | [Root workspace](../../package.json), each package manifest and native lockfile | Local edges stay within their workspace/source family; third-party trees are not expanded |
| Odoo | Lock `assemblies.odoo`, native addon manifests | Resolved selection and retained candidates preserve native dependency labels |
| Python, Go and retained Android | Native setup, Go and Gradle manifests | Static declared dependencies; no package installer or source evaluation |
| Builds | [Stack contract](../../deploy/stack-contract.json), [Bake file](../../deploy/build/docker-bake.hcl), native Dockerfiles | Source inputs, target contexts, stages and local stage dependencies |
| Runtime and stores | [Ordered Compose list](../../deploy/compose/docker-compose-files.txt) and separate secrets Compose | Every declared service, dependency, mount, network and referenced database identity; not an effective Compose render |
| Live deployment | `/opt/srx-his-state/live-stack.json`, exact manifest and native readbacks | Read through the deployment lifecycle; never inferred by the documentation generator |

Compose declarations include optional profiles, setup jobs, and deployment
overlays; `!reset` and `!override` can replace earlier entries. Use
`bash deploy/srx-compose.sh config` on the deployment host for the effective
rendered topology. The explorer deliberately labels these edges **declares**
and cites each file. Database names are represented by their configuration
variables, not values.

The generator reports unsupported dynamic metadata rather than fabricating a
resolved edge. It does not parse every function call, JavaScript import or
shell command, execute CMake, resolve external libraries, or infer network
traffic. Bake contexts selected dynamically by the release lifecycle remain
symbolic; retained imported modules remain visible with their declared status.

Regenerate and review the view whenever its represented inputs change:

```bash
python3 tools/architecture-explorer.py render
python3 tools/architecture-explorer.py check
python3 tools/check-docs.py
```

These are local static documentation operations. They do not build or contact
an application. The explorer tool is a diagnostic projection. It reuses the
component-graph owner's constants and native readers, but it is not part of
the component-lock guard that the release build runs. `render`
reads the current component lock; an assembly change must first use the
existing `update-lock` owner of `tools/application-component-graph.py`, then
regenerate. The explorer's `check`, bound as the static `architecture-explorer`
guard, compares the generated HTML byte for byte. It rejects stale output,
dangling graph endpoints and unresolved OMOD or EIP route edges. Source edits which leave
all represented relationships unchanged may produce no HTML diff.

Keep this overview's logical flow labels and linked architecture
pages current whenever assemblies change; never edit generated HTML by hand.
