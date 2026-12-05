# `.mvn/` — the reactor's root anchor

This directory exists for two reasons.

## 1. It defines `${maven.multiModuleProjectDirectory}`

Maven computes that property by walking **up from the directory `mvn` was invoked
in** until it finds a `.mvn/` directory. Before this directory existed there was no
`.mvn/` at the repo root, so the property silently degraded to whatever the current
working directory happened to be.

That is not a theoretical problem here. Commit `418dbc70` used
`${maven.multiModuleProjectDirectory}` in `openmrs-module-fhir2` to locate a
per-module license header, and it resolved to the wrong place precisely because no
root anchor existed. With this directory in place the property is stable and means
one thing: the repo root.

There are also **12 nested `.mvn/` directories** left over from imported repos
(all wrapper-only), any of which will hijack the property if `mvn` is invoked from
inside that subtree:

```
bahmni/openmrs-module-cdss              bahmni/openmrs-module-episodes
bahmni/openmrs-module-ipd               bahmni/openmrs-module-bahmnicommons
reporting/bahmni-reports                lab/elis-fhir-result-support
analytics/ozone-analytics/scripts       imaging/pacs-integration
platform/openmrs-module-appointments    platform/openmrs-module-teleconsultation
ozone/ozone-docker-compose/scripts      ozone/ozone/scripts
```

Invoke the reactor from the repo root. `tools/check-reactor-path-assumptions.py`
reports these so they cannot be forgotten.

## 2. It carries the repository configuration every build needs

`maven.config` adds `-s .mvn/settings.xml` to every `mvn` invocation
automatically, so no caller has to remember it.

`settings.xml` declares the OpenMRS Nexus repository. This has to live at the
settings layer, not in a pom: Maven resolves a module's **parent** before it can
read that module's own `<repositories>`, so a pom can never supply the repository
needed to find its own parent. `openmrs-module-clientregistry` is the module that
proves it — see the comment at the top of `settings.xml`.
