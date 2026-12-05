# Third-Party Licenses and Component Provenance

SEKMET HIS incorporates **133 source-pinned upstream open-source components** tracked verbatim in [`import-manifest.csv`](import-manifest.csv).
Each upstream project retains its own copyright, authorship, and license terms as found in its component directory (`LICENSE`, `COPYING`, `__manifest__.py`, `package.json`, `setup.py`, or source headers).

## License Summary

| License | Components |
|---|---:|
| `MPL-2.0-with-HD` | 51 |
| `MPL-2.0` | 23 |
| `AGPL-3.0` | 20 |
| `GPL-2.0` | 10 |
| `Upstream-Unspecified` | 9 |
| `MIT` | 8 |
| `GPL-3.0-or-later` | 4 |
| `GPL-3.0` | 3 |
| `Apache-2.0` | 3 |
| `LGPL-3.0` | 1 |
| `ISC` | 1 |

### Transparency Notes

- **Original SEKMET Code**: Licensed under **GNU AGPL-3.0-or-later** (see [`LICENSE`](LICENSE)), except [`platform/openmrs-module-sekmet-authority/`](platform/openmrs-module-sekmet-authority/LICENSE) which is licensed under **MPL-2.0 with Healthcare Disclaimer** for direct compatibility with OpenMRS Core.
- **AGPL-3.0 Section 13 (Corresponding Source)**: Complete source code for this repository and all modified AGPL-3.0 components is publicly available at <https://github.com/karamhelal/SEKMET_HIS>.
- **`Upstream-Unspecified` components**: Nine upstream repositories in the table below do not include an in-tree `LICENSE` file or source license header at their pinned commit (`openmrs-content-referenceapplication`, `openmrs-content-referenceapplication-demo`, `openmrs-module-htmlwidgets`, `odoo-docker`, `odoo-initializer`, `odoo-fix-warehouse-creation`, `bulk-cancel-orders`, `openmrs-eip`, `env-substitution`). Rather than guessing or fabricating a license, they are listed honestly as `Upstream-Unspecified`; refer to each component's linked upstream repository for current upstream terms.
- **Upstream metadata discrepancies**: Some upstream packages carry mixed license markers in their own upstream source (for example, `lab/senaite.monkeypatches` and `lab/senaite.indexer` ship GPL-2.0 `LICENSE`/`COPYING` files alongside `setup.py` metadata, `lab/plone.initializer` mixes GPL-2.0/Apache-2.0 declarations upstream, and `frontend-o3/openmrs-esm-form-engine-lib` ships an MPL-2.0 HD `LICENSE.txt` alongside `package.json` metadata). SEKMET preserves all upstream license files untouched.

## Complete Pinned Component Inventory (133 Components)

| Component Path | Upstream Repository | Declared Version | Pinned Commit | License |
|---|---|---|---|---|
| `platform/openmrs-core` | [openmrs/openmrs-core](https://github.com/openmrs/openmrs-core) | `2.8.8` | `ec7f4d4a5965` | `MPL-2.0-with-HD` |
| `platform/openmrs-distro-referenceapplication` | [openmrs/openmrs-distro-referenceapplication](https://github.com/openmrs/openmrs-distro-referenceapplication) | `3.7.1` | `a476fd609612` | `MPL-2.0-with-HD` |
| `platform/openmrs-content-referenceapplication` | [openmrs/openmrs-content-referenceapplication](https://github.com/openmrs/openmrs-content-referenceapplication) | `1.4.0` | `555811676682` | `Upstream-Unspecified` |
| `platform/openmrs-content-referenceapplication-demo` | [openmrs/openmrs-content-referenceapplication-demo](https://github.com/openmrs/openmrs-content-referenceapplication-demo) | `1.9.2.0.1` | `199711118da1` | `Upstream-Unspecified` |
| `platform/openmrs-module-initializer` | [mekomsolutions/openmrs-module-initializer](https://github.com/mekomsolutions/openmrs-module-initializer) | `2.12.0.0.47-SNAPSHOT` | `3a970226eeb4` | `MIT` |
| `platform/openmrs-module-fhir2` | [openmrs/openmrs-module-fhir2](https://github.com/openmrs/openmrs-module-fhir2) | `4.2.0.0.3-SNAPSHOT` | `40e2918b5a09` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-webservices.rest` | [openmrs/openmrs-module-webservices.rest](https://github.com/openmrs/openmrs-module-webservices.rest) | `3.5.0` | `69fa31fc157b` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-idgen` | [openmrs/openmrs-module-idgen](https://github.com/openmrs/openmrs-module-idgen) | `5.0.4.0.9` | `0d4628049dcd` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-legacyui` | [openmrs/openmrs-module-legacyui](https://github.com/openmrs/openmrs-module-legacyui) | `2.1.0` | `bb1a441d4b28` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-addresshierarchy` | [openmrs/openmrs-module-addresshierarchy](https://github.com/openmrs/openmrs-module-addresshierarchy) | `2.21.0.0.8` | `ab344956635e` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-patientdocuments` | [openmrs/openmrs-module-patientdocuments](https://github.com/openmrs/openmrs-module-patientdocuments) | `1.1.0.0.42` | `def6ec4dbd3b` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-metadatamapping` | [openmrs/openmrs-module-metadatamapping](https://github.com/openmrs/openmrs-module-metadatamapping) | `2.0.0.0.1` | `1cb4172b04fc` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-openconceptlab` | [openmrs/openmrs-module-openconceptlab](https://github.com/openmrs/openmrs-module-openconceptlab) | `3.1.0.0.1` | `4d7cec5702f1` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-referencedemodata` | [openmrs/openmrs-module-referencedemodata](https://github.com/openmrs/openmrs-module-referencedemodata) | `2.6.1.0.49` | `b0faa0839295` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-attachments` | [openmrs/openmrs-module-attachments](https://github.com/openmrs/openmrs-module-attachments) | `4.0.0` | `3a710f6f71d8` | `MIT` |
| `platform/openmrs-module-queue` | [openmrs/openmrs-module-queue](https://github.com/openmrs/openmrs-module-queue) | `3.0.0` | `d9a07a13d7eb` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-appointments` | [Bahmni/openmrs-module-appointments](https://github.com/Bahmni/openmrs-module-appointments) | `2.1.0.0.13` | `f8ff203d6eb8` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-teleconsultation` | [Bahmni/openmrs-module-teleconsultation](https://github.com/Bahmni/openmrs-module-teleconsultation) | `2.0.0.0.2` | `71d74208e05a` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-cohort` | [openmrs/openmrs-module-cohort](https://github.com/openmrs/openmrs-module-cohort) | `3.7.3.0.9` | `df3190ab34ed` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-reporting` | [openmrs/openmrs-module-reporting](https://github.com/openmrs/openmrs-module-reporting) | `2.1.0` | `9ad110f97d2a` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-reportingrest` | [openmrs/openmrs-module-reportingrest](https://github.com/openmrs/openmrs-module-reportingrest) | `2.0.0.0.1` | `16bf6260c30c` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-calculation` | [openmrs/openmrs-module-calculation](https://github.com/openmrs/openmrs-module-calculation) | `2.0.0` | `8cf6cdd7cd4b` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-htmlwidgets` | [openmrs/openmrs-module-htmlwidgets](https://github.com/openmrs/openmrs-module-htmlwidgets) | `2.0.1` | `a1dd8dde94c5` | `Upstream-Unspecified` |
| `platform/openmrs-module-serialization.xstream` | [openmrs/openmrs-module-serialization.xstream](https://github.com/openmrs/openmrs-module-serialization.xstream) | `0.3.0.0.6` | `82540735b04e` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-ordertemplates` | [openmrs/openmrs-module-ordertemplates](https://github.com/openmrs/openmrs-module-ordertemplates) | `2.2.0` | `9814a000664f` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-patientflags` | [openmrs/openmrs-module-patientflags](https://github.com/openmrs/openmrs-module-patientflags) | `3.0.10.0.9` | `7de424c82ab6` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-o3forms` | [openmrs/openmrs-module-o3forms](https://github.com/openmrs/openmrs-module-o3forms) | `2.3.0.0.4` | `34733b3b909e` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-authentication` | [openmrs/openmrs-module-authentication](https://github.com/openmrs/openmrs-module-authentication) | `2.3.0.0.3` | `dc7829927c97` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-emrapi` | [openmrs/openmrs-module-emrapi](https://github.com/openmrs/openmrs-module-emrapi) | `3.4.0` | `5e7de05040cf` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-event` | [openmrs/openmrs-module-event](https://github.com/openmrs/openmrs-module-event) | `4.0.0` | `bb738490a23c` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-bedmanagement` | [openmrs/openmrs-module-bedmanagement](https://github.com/openmrs/openmrs-module-bedmanagement) | `7.2.0.0.3` | `c346b7b97a66` | `AGPL-3.0` |
| `platform/openmrs-module-stockmanagement` | [openmrs/openmrs-module-stockmanagement](https://github.com/openmrs/openmrs-module-stockmanagement) | `3.0.0` | `604e352489e5` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-billing` | [openmrs/openmrs-module-billing](https://github.com/openmrs/openmrs-module-billing) | `2.3.0` | `97ca4da364f9` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-tasks` | [openmrs/openmrs-module-tasks](https://github.com/openmrs/openmrs-module-tasks) | `2.1.0` | `322c4605e541` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-orderexpansion` | [mekomsolutions/openmrs-module-orderexpansion](https://github.com/mekomsolutions/openmrs-module-orderexpansion) | `1.0.1-SNAPSHOT` | `b28c9a2054b8` | `MPL-2.0` |
| `platform/openmrs-module-erp` | [mekomsolutions/openmrs-module-erp](https://github.com/mekomsolutions/openmrs-module-erp) | `2.2.0-SNAPSHOT` | `0aa5a1178b17` | `MPL-2.0` |
| `platform/openmrs-module-oauth2login` | [openmrs/openmrs-module-oauth2login](https://github.com/openmrs/openmrs-module-oauth2login) | `HEAD:master` | `fe01437c66aa` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-core` | [openmrs/openmrs-esm-core](https://github.com/openmrs/openmrs-esm-core) | `10.0.0` | `401e227eaf32` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-patient-chart` | [openmrs/openmrs-esm-patient-chart](https://github.com/openmrs/openmrs-esm-patient-chart) | `12.3.4` | `14c02bf7d7e6` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-patient-management` | [openmrs/openmrs-esm-patient-management](https://github.com/openmrs/openmrs-esm-patient-management) | `11.1.0` | `05d5c436c7ff` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-admin-tools` | [openmrs/openmrs-esm-admin-tools](https://github.com/openmrs/openmrs-esm-admin-tools) | `4.4.0` | `35ffc17cc724` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-form-builder` | [openmrs/openmrs-esm-form-builder](https://github.com/openmrs/openmrs-esm-form-builder) | `3.5.1` | `e27c4170553d` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-billing-app` | [openmrs/openmrs-esm-billing-app](https://github.com/openmrs/openmrs-esm-billing-app) | `1.3.1` | `f5f71c8aca7c` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-stock-management` | [openmrs/openmrs-esm-stock-management](https://github.com/openmrs/openmrs-esm-stock-management) | `3.2.1` | `8bc1736d17fc` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-dispensing-app` | [openmrs/openmrs-esm-dispensing-app](https://github.com/openmrs/openmrs-esm-dispensing-app) | `1.11.1` | `f60aa895d2ac` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-laboratory-app` | [openmrs/openmrs-esm-laboratory-app](https://github.com/openmrs/openmrs-esm-laboratory-app) | `1.5.1` | `286083134de9` | `MPL-2.0` |
| `frontend-o3/openmrs-esm-cohortbuilder-app` | [openmrs/openmrs-esm-cohortbuilder-app](https://github.com/openmrs/openmrs-esm-cohortbuilder-app) | `4.0.6` | `bd2eee7884b3` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-form-engine-lib` | [openmrs/openmrs-esm-form-engine-lib](https://github.com/openmrs/openmrs-esm-form-engine-lib) | `v4.2.1` | `85447eb837fc` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-chartsearchai` | [openmrs/openmrs-esm-chartsearchai](https://github.com/openmrs/openmrs-esm-chartsearchai) | `HEAD:main` | `424d611eee7e` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-patient-billing-status-app` | [mekomsolutions/openmrs-esm-patient-billing-status-app](https://github.com/mekomsolutions/openmrs-esm-patient-billing-status-app) | `HEAD:main` | `8e4646951e1b` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-patient-medical-supply-orders-app` | [mekomsolutions/openmrs-esm-patient-medical-supply-orders-app](https://github.com/mekomsolutions/openmrs-esm-patient-medical-supply-orders-app) | `HEAD:main` | `5fb7be35e9ba` | `MPL-2.0-with-HD` |
| `lab/senaite-docker` | [mekomsolutions/senaite-docker](https://github.com/mekomsolutions/senaite-docker) | `2.5.0-1.0.0` | `0c9046914e92` | `GPL-2.0` |
| `lab/senaite.core` | [senaite/senaite.core](https://github.com/senaite/senaite.core) | `2.5.0` | `7c83e5b1f70b` | `GPL-2.0` |
| `lab/senaite.lims` | [senaite/senaite.lims](https://github.com/senaite/senaite.lims) | `2.5.0` | `830b3e8697a6` | `GPL-2.0` |
| `lab/senaite.app.listing` | [senaite/senaite.app.listing](https://github.com/senaite/senaite.app.listing) | `2.5.0` | `fa0330e9581e` | `GPL-2.0` |
| `lab/senaite.app.spotlight` | [senaite/senaite.app.spotlight](https://github.com/senaite/senaite.app.spotlight) | `2.5.0` | `1c95c7b6e8de` | `GPL-2.0` |
| `lab/senaite.app.supermodel` | [senaite/senaite.app.supermodel](https://github.com/senaite/senaite.app.supermodel) | `2.5.0` | `a20b293b6aae` | `GPL-2.0` |
| `lab/senaite.impress` | [senaite/senaite.impress](https://github.com/senaite/senaite.impress) | `2.5.0` | `0b70b19b9470` | `GPL-2.0` |
| `lab/senaite.jsonapi` | [senaite/senaite.jsonapi](https://github.com/senaite/senaite.jsonapi) | `2.5.0` | `dbc957dcde24` | `GPL-2.0` |
| `lab/senaite.monkeypatches` | [mekomsolutions/senaite.monkeypatches](https://github.com/mekomsolutions/senaite.monkeypatches) | `HEAD:main` | `66fe98ed19d2` | `MPL-2.0` |
| `lab/senaite.indexer` | [mekomsolutions/senaite.indexer](https://github.com/mekomsolutions/senaite.indexer) | `HEAD:main` | `384d334088a9` | `MPL-2.0` |
| `lab/plone.initializer` | [mekomsolutions/plone.initializer](https://github.com/mekomsolutions/plone.initializer) | `HEAD:main` | `7e3906e62bb6` | `MIT` |
| `imaging/orthanc-builder` | [orthanc-server/orthanc-builder](https://github.com/orthanc-server/orthanc-builder) | `26.9.1` | `ad1605f40f30` | `AGPL-3.0` |
| `imaging/orthanc-wasm-builder` | [jodogne/OrthancDocker](https://github.com/jodogne/OrthancDocker) | `3.1.49` | `f55c8f8cf51b` | `AGPL-3.0` |
| `imaging/orthanc-core` | [orthanc-mirrors/orthanc](https://github.com/orthanc-mirrors/orthanc) | `1.13.0` | `b36046cb4d3e` | `GPL-3.0` |
| `imaging/orthanc-authorization` | [orthanc-mirrors/orthanc-authorization](https://github.com/orthanc-mirrors/orthanc-authorization) | `0.12.0` | `121d89eec591` | `AGPL-3.0` |
| `imaging/orthanc-dicomweb` | [orthanc-mirrors/orthanc-dicomweb](https://github.com/orthanc-mirrors/orthanc-dicomweb) | `1.24` | `224313c6c5da` | `AGPL-3.0` |
| `imaging/orthanc-gdcm` | [orthanc-mirrors/orthanc-gdcm](https://github.com/orthanc-mirrors/orthanc-gdcm) | `1.8` | `b15ff195a779` | `GPL-3.0` |
| `imaging/orthanc-neuro` | [orthanc-mirrors/orthanc-neuro](https://github.com/orthanc-mirrors/orthanc-neuro) | `1.1` | `10dd63ac633f` | `GPL-3.0` |
| `imaging/orthanc-explorer-2` | [orthanc-server/orthanc-explorer-2](https://github.com/orthanc-server/orthanc-explorer-2) | `1.15.0` | `48c5be52eed6` | `AGPL-3.0` |
| `imaging/orthanc-ohif` | [orthanc-mirrors/orthanc-ohif](https://github.com/orthanc-mirrors/orthanc-ohif) | `1.8` | `94f24c3ceec8` | `GPL-3.0-or-later` |
| `imaging/orthanc-stl` | [orthanc-mirrors/orthanc-stl](https://github.com/orthanc-mirrors/orthanc-stl) | `1.4` | `2fa2c04ce1ac` | `GPL-3.0-or-later` |
| `imaging/orthanc-stone-web-viewer` | [orthanc-mirrors/orthanc-stone](https://github.com/orthanc-mirrors/orthanc-stone) | `3.0+e27c6103f9c0` | `e27c6103f9c0` | `AGPL-3.0` |
| `imaging/orthanc-volview` | [orthanc-mirrors/orthanc-volview](https://github.com/orthanc-mirrors/orthanc-volview) | `1.3` | `4a952f17f601` | `GPL-3.0-or-later` |
| `imaging/orthanc-wsi` | [orthanc-mirrors/orthanc-wsi](https://github.com/orthanc-mirrors/orthanc-wsi) | `4.0` | `0f6e1a37cf87` | `AGPL-3.0` |
| `imaging/orthanc-worklists` | [orthanc-server/orthanc-worklists](https://github.com/orthanc-server/orthanc-worklists) | `0.9.2` | `631eba1590e2` | `AGPL-3.0` |
| `imaging/orthanc-auth-service` | [orthanc-team/orthanc-auth-service](https://github.com/orthanc-team/orthanc-auth-service) | `26.8.1` | `cb1368fc8f5f` | `GPL-3.0-or-later` |
| `erp/odoo-docker` | [mekomsolutions/odoo-docker](https://github.com/mekomsolutions/odoo-docker) | `17-1.0.0` | `126da6819f37` | `Upstream-Unspecified` |
| `erp/odoo-initializer` | [mekomsolutions/odoo-initializer](https://github.com/mekomsolutions/odoo-initializer) | `HEAD:master` | `5e8210530594` | `Upstream-Unspecified` |
| `erp/odoo-sso-user-roles` | [ozone-his/odoo-sso-user-roles](https://github.com/ozone-his/odoo-sso-user-roles) | `HEAD:main` | `e6da97ab4b54` | `AGPL-3.0` |
| `erp/odoo-auto-rounding` | [mekomsolutions/odoo-auto-rounding](https://github.com/mekomsolutions/odoo-auto-rounding) | `1.0.0` | `229b2d03990e` | `AGPL-3.0` |
| `erp/odoo-fix-warehouse-creation` | [mekomsolutions/odoo-fix-warehouse-creation](https://github.com/mekomsolutions/odoo-fix-warehouse-creation) | `1.0.0` | `9244c9bec5b9` | `Upstream-Unspecified` |
| `erp/odoo-sale_order_price_recalculation` | [mekomsolutions/odoo-sale_order_price_recalculation](https://github.com/mekomsolutions/odoo-sale_order_price_recalculation) | `HEAD:master` | `d9658efddf02` | `AGPL-3.0` |
| `erp/odoo-archive-lot-numbers` | [mekomsolutions/odoo-archive-lot-numbers](https://github.com/mekomsolutions/odoo-archive-lot-numbers) | `HEAD:main` | `361ba3bd7691` | `AGPL-3.0` |
| `erp/bulk-cancel-orders` | [mekomsolutions/bulk-cancel-orders](https://github.com/mekomsolutions/bulk-cancel-orders) | `HEAD:main` | `b8afffed821c` | `Upstream-Unspecified` |
| `erp/odoo-core` | [odoo/odoo](https://github.com/odoo/odoo) | `17.0` | `b57873f13ec4` | `LGPL-3.0` |
| `erp/oca/account-financial-reporting` | [OCA/account-financial-reporting](https://github.com/OCA/account-financial-reporting) | `17.0` | `d79f42b251a7` | `AGPL-3.0` |
| `erp/oca/account-financial-tools` | [OCA/account-financial-tools](https://github.com/OCA/account-financial-tools) | `17.0` | `cf2dc6b6eb2d` | `AGPL-3.0` |
| `erp/oca/mis-builder` | [OCA/mis-builder](https://github.com/OCA/mis-builder) | `17.0` | `f988ae69e0f6` | `AGPL-3.0` |
| `erp/oca/account-payment` | [OCA/account-payment](https://github.com/OCA/account-payment) | `17.0` | `90d6887b5d61` | `AGPL-3.0` |
| `erp/oca/credit-control` | [OCA/credit-control](https://github.com/OCA/credit-control) | `17.0` | `d9748a0bccda` | `AGPL-3.0` |
| `erp/oca/server-ux` | [OCA/server-ux](https://github.com/OCA/server-ux) | `17.0` | `a2157c48f6e6` | `AGPL-3.0` |
| `erp/oca/reporting-engine` | [OCA/reporting-engine](https://github.com/OCA/reporting-engine) | `17.0` | `4bf45b2a2f4b` | `AGPL-3.0` |
| `integration/eip-client` | [ozone-his/eip-client](https://github.com/ozone-his/eip-client) | `HEAD:main` | `e836c60b3c1a` | `MPL-2.0` |
| `integration/openmrs-eip` | [openmrs/openmrs-eip](https://github.com/openmrs/openmrs-eip) | `4.3.0-SNAPSHOT` | `403fd1baa301` | `Upstream-Unspecified` |
| `integration/eip-odoo-openmrs` | [ozone-his/eip-odoo-openmrs](https://github.com/ozone-his/eip-odoo-openmrs) | `HEAD:main` | `61e9f820de38` | `MPL-2.0` |
| `integration/eip-openmrs-senaite` | [ozone-his/eip-openmrs-senaite](https://github.com/ozone-his/eip-openmrs-senaite) | `HEAD:main` | `52a701c2cbc5` | `MPL-2.0` |
| `integration/eip-openmrs-orthanc` | [ozone-his/eip-openmrs-orthanc](https://github.com/ozone-his/eip-openmrs-orthanc) | `HEAD:main` | `77665a445e02` | `MPL-2.0` |
| `integration/eip-hcwathome-openmrs` | [ozone-his/eip-hcwathome-openmrs](https://github.com/ozone-his/eip-hcwathome-openmrs) | `HEAD:main` | `5a857ce16a6e` | `MPL-2.0` |
| `integration/eip-analytics-dhis2` | [ozone-his/eip-analytics-dhis2](https://github.com/ozone-his/eip-analytics-dhis2) | `HEAD:main` | `4792f9820e9f` | `MPL-2.0` |
| `integration/odoo-java-client` | [odoo-java/odoo-java-api](https://github.com/odoo-java/odoo-java-api) | `3.3.5` | `a99e107602f9` | `Apache-2.0` |
| `integration/openmrs-dbsync` | [mekomsolutions/openmrs-dbsync](https://github.com/mekomsolutions/openmrs-dbsync) | `4.0.0` | `57f1dbd95aed` | `MPL-2.0-with-HD` |
| `integration/fhir-odoo` | [ozone-his/fhir-odoo](https://github.com/ozone-his/fhir-odoo) | `1.0.0` | `7d9d6122eeda` | `MPL-2.0` |
| `analytics/ozone-analytics-queries` | [ozone-his/ozone-analytics-queries](https://github.com/ozone-his/ozone-analytics-queries) | `HEAD:main` | `6373c1211953` | `MPL-2.0` |
| `analytics/ozone-analytics` | [ozone-his/ozone-analytics](https://github.com/ozone-his/ozone-analytics) | `2.6.2` | `3f20d24e4a88` | `MPL-2.0` |
| `analytics/ozone-flink-jobs` | [ozone-his/ozone-flink-jobs](https://github.com/ozone-his/ozone-flink-jobs) | `2.6.1` | `9449b291ae11` | `MPL-2.0` |
| `analytics/apache-superset` | [apache/superset](https://github.com/apache/superset) | `4.0.1` | `3b8bc9b2bd9e` | `Apache-2.0` |
| `analytics/debezium-timestamp-converter` | [oryanmoshe/debezium-timestamp-converter](https://github.com/oryanmoshe/debezium-timestamp-converter) | `v1.2.4` | `9f1739c410c2` | `GPL-2.0` |
| `reporting/openmrs-module-reportingui` | [openmrs/openmrs-module-reportingui](https://github.com/openmrs/openmrs-module-reportingui) | `1.14.0.0.5` | `e6ac0e5d2809` | `MPL-2.0-with-HD` |
| `reporting/openmrs-module-reportingcompatibility` | [openmrs/openmrs-module-reportingcompatibility](https://github.com/openmrs/openmrs-module-reportingcompatibility) | `2.11.0.0.4` | `f350e18e45c9` | `MPL-2.0-with-HD` |
| `reporting/openmrs-module-patientsummary` | [openmrs/openmrs-module-patientsummary](https://github.com/openmrs/openmrs-module-patientsummary) | `2.2.0.0.8` | `b9dca3400286` | `MPL-2.0-with-HD` |
| `mobile/openmrs-contrib-android-client` | [openmrs/openmrs-contrib-android-client](https://github.com/openmrs/openmrs-contrib-android-client) | `v3.1.1` | `3c5b7f7c9023` | `MPL-2.0-with-HD` |
| `ozone/ozone` | [ozone-his/ozone](https://github.com/ozone-his/ozone) | `HEAD:main` | `9fb4791e9647` | `MPL-2.0` |
| `ozone/ozone-docker-compose` | [ozone-his/ozone-docker-compose](https://github.com/ozone-his/ozone-docker-compose) | `HEAD:main` | `960e06b362d6` | `MPL-2.0` |
| `ozone/ozone-docker-embedded` | [ozone-his/ozone-docker-embedded](https://github.com/ozone-his/ozone-docker-embedded) | `HEAD:main` | `60b326bf3e8c` | `MPL-2.0` |
| `ozone/keycloak-user-migration-helper` | [mekomsolutions/keycloak-user-migration-helper](https://github.com/mekomsolutions/keycloak-user-migration-helper) | `HEAD:main` | `f574910ccc87` | `ISC` |
| `ozone/ozone-docs` | [ozone-his/ozone-docs](https://github.com/ozone-his/ozone-docs) | `HEAD:main` | `caa82af249b0` | `MPL-2.0` |
| `ozone/ozone-demo-data` | [ozone-his/ozone-demo-data](https://github.com/ozone-his/ozone-demo-data) | `1.1.0` | `82d00b029e74` | `MPL-2.0` |
| `testing/ozone-e2e` | [ozone-his/ozone-e2e](https://github.com/ozone-his/ozone-e2e) | `HEAD:main` | `523a38ebc82a` | `MPL-2.0` |
| `testing/ozone-it` | [ozone-his/ozone-it](https://github.com/ozone-his/ozone-it) | `HEAD:main` | `7cde17ca7443` | `MPL-2.0` |
| `deploy/env-substitution` | [mekomsolutions/env-substitution](https://github.com/mekomsolutions/env-substitution) | `main` | `0df956abe37f` | `Upstream-Unspecified` |
| `deploy/restic-compose-backup` | [mekomsolutions/restic-compose-backup](https://github.com/mekomsolutions/restic-compose-backup) | `0.17.1-1.0.0` | `294d1298c828` | `MIT` |
| `reporting/openmrs-module-commonreports` | [mekomsolutions/openmrs-module-commonreports](https://github.com/mekomsolutions/openmrs-module-commonreports) | `1.6.0.0.6-SNAPSHOT` | `86072d673654` | `MPL-2.0-with-HD` |
| `platform/openmrs-module-fhirproxy` | [mekomsolutions/openmrs-module-fhirproxy](https://github.com/mekomsolutions/openmrs-module-fhirproxy) | `1.1.0-SNAPSHOT` | `7bfbbfbae178` | `MPL-2.0-with-HD` |
| `lab/ftw.oidcauth` | [mekomsolutions/ftw.oidcauth](https://github.com/mekomsolutions/ftw.oidcauth) | `HEAD:custom` | `e7e695067349` | `GPL-2.0` |
| `frontend-o3/openmrs-esm-user-onboarding` | [openmrs/openmrs-esm-user-onboarding](https://github.com/openmrs/openmrs-esm-user-onboarding) | `4.1.0` | `a533a1730f21` | `MPL-2.0-with-HD` |
| `frontend-o3/openmrs-esm-fast-data-entry-app` | [openmrs/openmrs-esm-fast-data-entry-app](https://github.com/openmrs/openmrs-esm-fast-data-entry-app) | `1.5.0` | `7a1e996f0908` | `MPL-2.0-with-HD` |
| `imaging/ohif-viewers` | [OHIF/Viewers](https://github.com/OHIF/Viewers) | `3.13.10` | `f6367c03c59c` | `MIT` |
| `imaging/volview` | [Kitware/VolView](https://github.com/Kitware/VolView) | `4.5.1` | `6c6cead61efe` | `Apache-2.0` |
| `imaging/online3dviewer` | [kovacsv/Online3DViewer](https://github.com/kovacsv/Online3DViewer) | `0.18.0` | `0473d9befb60` | `MIT` |
| `imaging/threejs` | [mrdoob/three.js](https://github.com/mrdoob/three.js) | `r186` | `148ef33ecb6d` | `MIT` |
| `imaging/emsdk` | [emscripten-core/emsdk](https://github.com/emscripten-core/emsdk) | `6.0.10` | `a2b92777574c` | `MIT` |
| `security/openbao` | [openbao/openbao](https://github.com/openbao/openbao) | `2.6.1` | `ba7ad8861d05` | `MPL-2.0` |
