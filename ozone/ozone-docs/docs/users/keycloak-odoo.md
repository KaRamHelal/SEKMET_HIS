# Keycloak-Odoo Flows

!!! note "Current SEKMET release"
    SEKMET reconciles reviewed Odoo roles from `contracts/sekmet-iam/` to Keycloak during the release lifecycle and projects user assignments on next login. The Ozone Pro dynamic Odoo-to-Keycloak role synchronization documented below is not assembled in the current release and is deferred to HIS-0025.

## Flows Overview

``` mermaid
    sequenceDiagram
        participant Odoo
        participant Ozone
        participant Keycloak
        Odoo->>Ozone: Roles
        Ozone->>Keycloak: Roles
```

## Flows List

|Source|Element| |Target|Element|
|:---:|:---:|:---:|:---:|:---:|
|Odoo|Role|→|Keycloak|Role|
|Odoo|Roles|⊝|Keycloak|{--Role--}|


## Flows Details

### **1** &nbsp; Odoo Role → Keycloak Role

A role in Odoo is synchronized as a role in Keycloak under the 'odoo' client.

``` mermaid
flowchart LR
    a["Odoo role"]-- 1-to-1 -->b["Keycloak role"]
```

### **2** &nbsp; Odoo Roles ⊝ Keycloak Role

Keycloak roles under the 'odoo' client that do not exist in Odoo are periodically deleted.

``` mermaid
flowchart LR
    a["Odoo roles"]-- delete -->b["Keycloak role"]
```
