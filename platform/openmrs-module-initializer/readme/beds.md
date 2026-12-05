## Domain 'bedtypes'
The **bedtypes** subfolder contains CSV import files for saving Bed Management bed types. This is a possible example of its content:

```bash
bedtypes/
  ├──bedtypes.csv
  └── ...
```
Below are the possible headers with a sample data set:

| <sub>Uuid</sub> | <sub>Void/Retire</sub> | <sub>Name</sub> | <sub>Display name</sub> | <sub>Description</sub> |
|---|---|---|---|---|
| <sub>27cf3d2a-7b39-49f6-9bdb-b346f3b84c9f</sub> | | <sub>Inpatient Bed</sub> | <sub>INPATIENT</sub> | <sub>Physical inpatient bed</sub> |

###### Header `Name` *(required)*
The bed type name.

###### Header `Display name` *(required)*
The short label shown on a bed, at most 10 characters.

###### Header `Description` *(optional)*

## Domain 'beds'
The **beds** subfolder contains CSV import files for saving Bed Management beds and their place in a ward. It loads after **locations** and **bedtypes**.

| <sub>Uuid</sub> | <sub>Void/Retire</sub> | <sub>Bed number</sub> | <sub>Bed type</sub> | <sub>Location</sub> | <sub>Room</sub> | <sub>Row</sub> | <sub>Column</sub> |
|---|---|---|---|---|---|---|---|
| <sub>9d3b2206-6c26-4b8e-b9b4-29344af0a248</sub> | | <sub>MED-001</sub> | <sub>27cf3d2a-7b39-49f6-9bdb-b346f3b84c9f</sub> | <sub>bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac</sub> | <sub>235306bf-d956-44e6-846b-0eb6a5752b96</sub> | <sub>1</sub> | <sub>1</sub> |

###### Header `Bed number` *(required)*

###### Header `Bed type` *(required)*
The UUID or name of a bed type.

###### Header `Location` *(required)*
The UUID or name of the ward that holds the bed.

###### Header `Room` *(optional)*
The UUID or name of the room inside that ward.

###### Header `Row` and `Column` *(required)*
The bed's cell in the ward layout.

#### Behavior
* A new bed starts `AVAILABLE`. The status of an existing bed is its occupancy, so a load never changes it.
* The ward, room and cell are written only when they differ from the bed's current place.
* `Void/Retire` removes a bed through Bed Management, which refuses an occupied bed.

#### Requirements
* The [Bed Management module](https://github.com/openmrs/openmrs-module-bedmanagement) must be installed.
* The OpenMRS version must be 2.7.0 or higher.
