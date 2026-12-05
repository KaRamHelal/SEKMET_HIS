# Bed Management module

## Overview

The Bed Management module brings in the data model, DAO entities, services and REST API layers for managing beds, admission locations and all other backend entities that relates to IPD Ward Management.
This module was originally built and bundled within the [Bahmni distribution](https://github.com/Bahmni/openmrs-distro-bahmni) of OpenMRS, though is not limited to use by Bahmni.

> Note that its _admin_ UI is shipped as an OWA, see [here](owa/README.md) for more details about it.
> The module provides the API and web services. Its administration UI is the O3 `esm-bed-management-app`.

## SRX occupancy interval boundary

The SRX downstream runtime version is `7.2.0.0.3`, based on the pinned upstream
`7.2.0` tag. Ordinary assignment, transfer and unassignment require `Assign Beds` alone.
Ending a bedless visit requires only bed-read authority; releasing an occupied
bed during visit end still requires `Assign Beds` before the bed changes. Admission-location configuration and
manual occupancy-interval correction retain their administrative privileges.

`BedPatientAssignment` is the sole clinical occupancy fact. New assignments,
transfers and releases use a server transition instant; transfers close the old
interval and open the new interval at that same instant. Each new assignment
retains its native bed, bed type, ward and optional room UUID context and uses
Hibernate optimistic revisioning.

The existing main-resource update
`POST /ws/rest/v1/bedPatientAssignment/{uuid}` is the only manual interval
correction ingress. It requires exactly `startDatetime`, `endDatetime` (which
may be null for an already-open interval) and a nonblank `correctionReason`.
The existing `Assign Beds` and `Edit Admission Locations` privileges are both
required. Corrections preserve assignment identity and snapshots, cannot reopen
a closed interval and reject negative or overlapping visit intervals. REST
create, delete and purge remain unsupported.

Historical rows receive revision zero during upgrade and no guessed context.
The release-owned forward cutover is responsible for the separately authorized
active-row snapshot convergence before downstream occupancy billing starts.
Removing or rolling back the module does not remove these persistent columns.

## Contributing

When sending a pull request to this repository, please ask someone working on the Bahmni product to help review and merge
the pull request. You can do this by posting to https://talk.openmrs.org/c/software/bahmni
