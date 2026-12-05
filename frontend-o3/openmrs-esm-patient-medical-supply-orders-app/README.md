![Node.js CI](https://github.com/openmrs/openmrs-esm-patient-medical-supply-orders-app/workflows/Node.js%20CI/badge.svg)

# Patient Medical Supply Orders App

This repository adds the Patient Medical Supply order type to the Patient Chart
Order Basket. Users can place Medical Supply Orders and define their quantity
and quantity unit.

The same owning MFE records the order's clinical `MedicalSupplyDispense` facts
through the authenticated Order Expansion REST resource. Each fact is an
independently versioned cumulative partial. A correction updates that same
fact; reducing its quantity is the supported clinical return input. The MFE
never calls OpenMRS Stock Management or Odoo and never selects lots. The
existing `eip-odoo-openmrs` pair propagates the committed fact and Odoo owns
availability, FEFO selection, pickings, moves, valuation and linked returns.

## Running this code

```sh
yarn  # to install dependencies
yarn start  # to run the dev server
```

Once it is running, a browser window
should open with the OpenMRS 3 application.

## Integrating it into your application

Please see [Creating a Frontend Module](https://o3-docs.openmrs.org/docs/recipes/create-a-frontend-module).
