# OpenMRS module ERP
OpenMRS module to expose an API endpoint to access ERP data

### Supported ERPs and models:
- Odoo 14
  + Orders
  + Invoices
  + Maintenance Requests (Requires Maintenance app, tested with app version 14.0.1.0)
  + Stock Inventory Adjustments (Requires Inventory app, tested with app version 14.0.1.1)
- Odoo 10 (_deprectated since 2.x_)
  + Orders
  + Invoices

### Source and assembly identity

- Upstream base: `2.2.0-SNAPSHOT`
- Maven parent: `org.openmrs.module:erp:2.2.0.0.12-SNAPSHOT`
- OpenMRS Core compile contract: `2.8.8`, matching the assembled runtime
- Exact source-built clinical dependency:
  `org.openmrs.module:orderexpansion-api:1.0.1.0.12-SNAPSHOT`
- API artifact: `org.openmrs.module:erp-api`
- OMOD artifact: `org.openmrs.module:erp-omod`

The platform reactor, Ozone distro and generated component lock must carry
these exact downstream coordinates together. Do not resolve the published
upstream OrderExpansion artifact for the outpatient Consultation/payment path.

### Required setup

##### Properties file:

Create the `erp.properties` file in the application directory (usually `~/.OpenMRS/`) and add the ERP connection details into it, as per the example below:
```
erp.host=localhost
erp.port=8069
erp.user=admin
erp.password=password
erp.database=odoo
```
The contents may vary with the ERP you are connecting to.
You can find the properties details in the specific implementation file of [ErpConnection.java](./api/src/main/java/org/openmrs/module/erp/api/ErpConnection.java) for your ERP [here](./api/src/main/java/org/openmrs/module/erp/api/impl/).

The application data directory is the sole supported location for this file.
Container deployments must mount `erp.properties` directly at that native
path; the module does not search a second configuration directory.

##### OpenMRS privileges:

The imported generic ERP endpoints require the broad `Get ERP objects`
privilege. Clinical users must not receive that privilege merely to choose a
supplier. The bounded supplier directory below requires only `View ERP
Suppliers`. Partner operations are registered as a native OpenMRS module
service and pass through the platform `serviceInterceptors`; authorization is
enforced at the service boundary rather than only by an HTTP controller.

### Bounded supplier directory

**Method:** `GET`

**URL:** `/openmrs/ws/rest/v1/erp/partner?q={name}&limit={count}`

`q` is optional. `limit` defaults to 20 and must be between 1 and 50. The
server always queries active company partners with `supplier_rank > 0`, orders
them by `name,id`, and returns only `id`, `name` and `ref`. Clients cannot
submit an Odoo domain or request additional fields through this operation.

### Cash-only outpatient collection

`POST /openmrs/ws/rest/v1/erp/outpatient-payments/collect-cash` accepts exactly
`commandId` and `serviceRequestUuid`. The ServiceRequest must be the active
check-in-owned Consultation ReferralOrder. The server derives patient, visit,
orderable, quantity one and `base.main_company`; maps the authenticated
OpenMRS user's Keycloak-backed email to the unique active `sekmet-erp` Odoo
`oauth_uid`; and
calls D172 prepare, begin and finalize with cash tender. The client cannot send
price, company, Odoo actor or financial state. Repeating a command returns the
authoritative Odoo result. The browser never contacts Odoo directly.

### Read-only outpatient payment status

`GET /openmrs/ws/rest/v1/erp/outpatient-payments/status?patientUuid=<uuid>` requires the
`View Patient Financial Status` privilege and returns `{"statuses": [...]}`. The server derives
every open Consultation ServiceRequest of the patient, sends its identity to Odoo
`srx.outpatient.payment.attempt.srx_payment_status` and returns Odoo's rows unchanged (`resource_uuid`,
`status` of `unpaid`, `paid`, `in_progress`, `outcome_unknown`, `billed` or `not_ready`, `amount`,
`currency`, `charge_state`, `detail`). It never creates or changes a charge, and the client cannot send
a price, company or Odoo actor.

### O3 cashier desk

`/openmrs/ws/rest/v1/erp/cashier` lets the clerk and cashier do their Odoo work
from O3 (HIS-0020 D218). Every call conveys the signed-in person's Odoo user
(matched by email to the `sekmet-erp` OAuth user) to an `srx_cashier_*` method
of `srx_hospital_finance`, which runs the native Odoo action as that user.
Odoo's groups and workflow rules decide; Odoo remains the only financial
writer.

| Method and path | Privilege | Odoo method |
|---|---|---|
| `GET session` | Collect Outpatient Cash | `pos.session.srx_cashier_session_status` |
| `POST session/open` `{deskId, openingCash, note?}` | Collect Outpatient Cash | `pos.session.srx_cashier_session_open` |
| `POST session/close` `{countedCash, note?}` | Collect Outpatient Cash | `pos.session.srx_cashier_session_close` |
| `GET receipt?serviceRequestUuid=` | Collect Outpatient Cash | `srx.outpatient.payment.attempt.srx_payment_receipt` |
| `POST discount-requests` `{serviceRequestUuid, percent, reason}` | Collect Outpatient Cash | `srx.discount.request.srx_cashier_request_discount` |
| `GET discount-requests?patientUuid=&state=` | View Patient Financial Status | `srx.discount.request.srx_cashier_discount_requests` |
| `POST discount-requests/{id}/decision` `{decision}` | View Patient Financial Status | `srx.discount.request.srx_cashier_decide_discount` |
| `POST refund-requests` `{invoiceId, reason}` | Collect Outpatient Cash | `srx.refund.request.srx_cashier_request_refund` |
| `GET refund-requests?patientUuid=&state=` | View Patient Financial Status | `srx.refund.request.srx_cashier_refund_requests` |
| `POST refund-requests/{id}/decision` `{decision}` | View Patient Financial Status | `srx.refund.request.srx_cashier_decide_refund` |
| `POST deposits` `{patientUuid, amount, visitUuid?}` | Collect Outpatient Cash | `srx.patient.deposit.srx_cashier_record_deposit` |
| `GET deposits?patientUuid=` | View Patient Financial Status | `srx.patient.deposit.srx_cashier_deposits` |

A decision is `approve`, `reject` or `cancel`; Odoo allows approval and
rejection only to Finance Officer or General Manager, never to the requester.
Refund completion (the outbound payment) stays in Odoo.

### How To Query For Maintenance Requests And Stock Inventory Adjustments
Currently, the only supported operation for the maintenance requests and stock inventory adjustments resources is to 
fetch all active ones.

Note that only active maintenance requests are returned i.e. the ones in a stage that is not terminal, these are the 
stages that are not marked as done.

Also note that only in progress stock inventory adjustments are returned, drafts and completed ones are excluded.

For maintenance requests and stock inventory, by design the module currently does not include each and every odoo model 
field on its associated entity classes, the property names don't necessary match the model field names
in odoo, this is because odoo uses snakecase field naming while the OpenMRS module being a Java project uses camelcase,
therefore an odoo model field like **schedule_date** would be property **scheduleDate** in the returned payload.

Property mappings between `MaintenanceRequest` entity class in the module and odoo `maintenance.request` model

| Module Property | Odoo Field | Module Type |
| ----------- | ----------- | --------------- |
| id | id | Integer |
| name | name | String |
| requestDate | request_date | Date |
| scheduleDate | schedule_date | Date |
| duration | duration | Double |
| equipment | equipment_id | Equipment |


Property mappings between `Equipment` entity class in the module and odoo `maintenance.equipment` model

| Module Property | Odoo Field | Module Type |
| ----------- | ----------- | --------------- |
| id | id | Integer |
| name | name | String |
| serialNo | serial_no | String |
| location | location | String |
| categoryId | category_id | Integer |
| categoryName | equipment category name | String |


Property mappings between `InventoryAdjustment` entity class in the module and odoo `stock.inventory`

| Module Property | Odoo Field | Module Type |
| ----------- | ----------- | --------------- |
| id | id | Integer |
| name | name | String |
| date | date | Date |


Below are the http request details to fetch maintenance requests

**Method:** `GET`

**URL:** `/openmrs/ws/rest/v1/erp/maintenancerequest`

**URL Parameters:**

_Optional:_ `v`, the object representation, see below.

Below are the http request details to fetch stock inventory adjustments

**Method:** `GET`

**URL:** `/openmrs/ws/rest/v1/erp/inventoryadjustment`

**URL Parameters:**

_Optional:_ `v`, the object representation, see below.

The v parameter allows a client to specify how the returned object should be modeled/represented, there is 4 types of 
representations available:
- `default` Returns a subset of entity properties as they are defined on the mapped entity class in the module, usually 
  includes the **id**, **name**, **display** and some other extra useful properties.
- `full` Similar to the default representation but returns all the properties defined on the mapped entity class in this 
  module.
- `custom` Allows a client to pass the mapped entity property names you want to retrieve. E.g. for maintenance requests, 
  provide it with the following example syntax:
```
?v=custom:name,equipment,requestDate,scheduleDate
```
- `erp` Allows a client to request the entity in the same representation as the ERP web service would return, this can 
  be useful when a client needs to fetch specific custom fields that were added to a model, provide it with the 
  following example syntax:
```
?v=erp
```
If you wish to get specific fields as they represented by the ERP web service, E.g. for maintenance requests, provide it 
with the following example syntax:
```
?v=erp:name,equipment_id,request_date,schedule_date
```

**NOTE**: Datetime fields for `ref`, `default`, `full` and `custom` representations are formatted just like any other 
datetime field in the web service module i.e. including timezone information but for `erp` representation the datetime 
fields are represented exactly like the odoo web service API i.e. in UTC and with no extra timezone information. 


### How To Query For Orders And Invoices

_Example with ERP Orders_

Log in OpenMRS.

### Fetch a single order by ID:
**Method:** `GET`

**URL:** `/openmrs/ws/rest/v1/erp/order/{id}`
- `{id}`, a single order ID

**URL Parameters:**

_Optional:_
- `rep`, the object representation, see below.

**Success Response:**

_Code:_ 200
_Response:_ A single record in the type of `Map<String, Object>`. The exact fields returned depend on the ERP and representation used.
```
{
  "invoice_ids": null,
  "pricelist_id": 1,
  "origin": null,
  ...
}
```

### Fetch orders via filters:

**Method:** `POST`

**URL:** `/openmrs/ws/rest/v1/erp/order`

**URL Parameters:**

_Optional:_
- `rep`, the object representation, see below.

**Data Parameters:**

_Required:_
- filters: an array of maps with 3 keys: `field`, `comparison`, `value`
For instance:
```
{
  "filters": [
    {
      "field": "amount_total",
      "comparison": "<",
      "value": "1000"
    },
    {
      "field": "create_date",
      "comparison": ">",
      "value": "2019-05-19"
    }
  ]
}
```

**Success Response:**

_Code:_ 200

_Response:_ A list of records in the type of `List<Map<String, Object>>`. The exact fields returned depend on the ERP and representation used.
```
[
  {
    "invoice_ids": null,
    "pricelist_id": 1,
    "origin": null
  },
  {
    "invoice_ids": null,
    "pricelist_id": 1,
    "origin": null
  },
  {
    "invoice_ids": null,
    "pricelist_id": 1,
    "origin": null
  }
]
```

### More about the `rep` optional URL parameter:

**URL Parameter:**

_Optional:_ `rep`, the object representation

One can specify how the returned object should be modeled/represented.
There is 3 types of representations available:
- `default`
- `full`
- `custom`

The `default` object representation is documented in the specific implementation of [ErpOrderService.java](./api/src/main/java/org/openmrs/module/erp/api/ErpOrderService.java) for the ERP you are using.

The `full` representation simply returns all fields returned by the ERP.

The `custom` representation allows you to pass the fields you want to retrieve. Provide it with the following example syntax:
```
?rep=custom:amount_total,create_date,id
```

### Get in touch
Find us on [OpenMRS Talk](https://talk.openmrs.org/): sign up, start a conversation and ping us with the mentions starting with @mks... in your message.

-------

This module development has been sponsored by **Hôpital Sacré Coeur** in Haiti:

<img src="readme/crudem-hsc-logo.png" alt="HSC logo" width="300"/>

## SRX downstream revision 2.2.0.0.17-SNAPSHOT

Tests also add Queue (test scope): Order Expansion's consultation order service uses it.

Earlier SRX changes that remain in effect:

- Tests add FHIR2 (test scope): Order Expansion's Spring context registers FHIR2 ServiceRequest extension translators.
- Drop the unused Provider Management 2.2 test dependency, whose Spring 4 XML (`ref local`) does not parse under Spring 5.
- Drop the unused Electronic Medical Record API 1.19 dependencies; no ERP code uses them, and their two `emrOrderService` beans conflicted in the test context. A stale test that expected `sessionStatus` to refuse a person without an Odoo account is removed: HIS-0020 D222 reports `missing` instead, and the command test still requires the account.
