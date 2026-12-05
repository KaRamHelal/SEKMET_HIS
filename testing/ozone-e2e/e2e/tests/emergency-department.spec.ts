import { test, expect, request as pwRequest, APIRequestContext } from '@playwright/test';
import { randomUUID } from 'crypto';
import { O3_URL } from '../utils/configs/globalSetup';

// API-level diagnostic of the native emergency department (matrix rows
// CER-ED-01 and CER-ED-02). Direct Chrome DevTools verification remains the browser
// authority; this owner protects the configuration facts the rows depend on:
//   - the Emergency Department is a queue location that is not a Visit Location;
//   - emergency check-in never creates a pre-paid Consultation ServiceRequest;
//   - the queue priority set stores Not Urgent, Urgent, Emergency in order, so
//     the basic sort-weight generator ranks Emergency above Urgent above Not Urgent.
// Untyped emergency dispositions have no REST read; tools/check-seed-data.py owns them.

const REST = `${O3_URL}/openmrs/ws/rest/v1`;
const ED_LOCATION_UUID = '777f4cee-5f9f-4c03-be6a-024cfb62c716';
const ED_TRIAGE_QUEUE_UUID = '20a52d21-1e9e-480e-bf37-3c005cb40df0';
const ED_TREATMENT_QUEUE_UUID = '9dbfe216-eb62-43dd-9e1f-03f5add97016';
const PRIORITY_ORDER_SET_UUID = 'e6a6ca09-e43a-416e-80f9-a7c254b81aa1';
const NOT_URGENT = 'f4620bfa-3625-4883-bd3f-84c2cce14470';
const URGENT = 'dc3492ef-24a5-4fd9-b58d-4fd2acf7071f';
const EMERGENCY = '04f6f7e0-e3cb-4e13-a133-4479f759574e';

const user = process.env.OZONE_USERNAME;
const password = process.env.OZONE_PASSWORD;
const headers = { 'Content-Type': 'application/json' };
const created: { patientUuid?: string; visitUuid?: string } = {};

test.describe.configure({ mode: 'serial' });

// OpenMRS only accepts an OIDC session, so sign in through Keycloak's form.
let api: APIRequestContext;

test.beforeAll(async () => {
  api = await pwRequest.newContext();
  const loginPage = await api.get(`${O3_URL}/openmrs/oauth2login`);
  const action = /action="([^"]+)"/.exec(await loginPage.text())?.[1]?.replace(/&amp;/g, '&');
  expect(action, 'Keycloak login form not found').toBeTruthy();
  await api.post(action!, { form: { username: user!, password: password!, credentialId: '' } });
});

test.afterAll(async () => {
  // Ending the visit closes its queue entries natively; the patient remains as residue.
  if (created.visitUuid) {
    await api.post(`${REST}/visit/${created.visitUuid}`, { headers, data: { stopDatetime: new Date().toISOString() } });
  }
  await api?.dispose();
});

async function json(response: any, what: string) {
  const body = await response.text();
  expect(response.ok(), `${what} -> ${response.status()} ${body.slice(0, 600)}`).toBeTruthy();
  return body ? JSON.parse(body) : {};
}

const get = async (path: string, what: string) => json(await api.get(`${REST}${path}`, { headers }), what);
const post = async (path: string, data: unknown, what: string) =>
  json(await api.post(`${REST}${path}`, { headers, data }), what);

test('1. the Emergency Department owns both queues and is not a Visit Location', async () => {
  expect(user && password, 'OZONE_USERNAME/OZONE_PASSWORD must be set').toBeTruthy();
  const location = await get(`/location/${ED_LOCATION_UUID}?v=custom:(name,tags:(display))`, 'ED location');
  const tags = (location.tags as any[]).map((tag) => tag.display);
  expect(tags).toContain('Queue Location');
  expect(tags).not.toContain('Visit Location');
  for (const queueUuid of [ED_TRIAGE_QUEUE_UUID, ED_TREATMENT_QUEUE_UUID]) {
    const queue = await get(`/queue/${queueUuid}?v=custom:(location:(uuid))`, 'ED queue');
    expect(queue.location.uuid).toBe(ED_LOCATION_UUID);
  }
});

test('2. the queue priority set is stored least urgent first', async () => {
  const setting = await get('/systemsetting?q=queue.priorityConceptSetName&v=custom:(value)', 'priority GP');
  expect(setting.results[0]?.value).toBe(PRIORITY_ORDER_SET_UUID);
  const set = await get(`/concept/${PRIORITY_ORDER_SET_UUID}?v=custom:(setMembers:(uuid))`, 'priority set');
  expect((set.setMembers as any[]).map((member) => member.uuid)).toEqual([NOT_URGENT, URGENT, EMERGENCY]);
});

test('3. emergency check-in ranks by acuity and creates no pre-paid consultation', async () => {
  const types = await get('/patientidentifiertype?v=custom:(uuid,required)', 'identifier types');
  const idType = types.results.find((type: any) => type.required) ?? types.results[0];
  const sources = await get('/idgen/identifiersource?v=default', 'idgen sources');
  const source = sources.results.find((s: any) => s.identifierType?.uuid === idType.uuid) ?? sources.results[0];
  const identifier = await post(`/idgen/identifiersource/${source.uuid}/identifier`, {}, 'generate identifier');
  const suffix = randomUUID().slice(0, 6);
  const patient = await post(
    '/patient',
    {
      person: { names: [{ givenName: `e2e_ed_${suffix}`, familyName: `emergency${suffix}` }], gender: 'F', birthdate: '1990-01-01' },
      identifiers: [{ identifier: identifier.identifier, identifierType: idType.uuid, location: ED_LOCATION_UUID, preferred: true }],
    },
    'create patient',
  );
  created.patientUuid = patient.uuid;
  const visitTypes = await get('/visittype?v=custom:(uuid,name)', 'visit types');
  const facility = visitTypes.results.find((type: any) => type.name === 'Facility Visit') ?? visitTypes.results[0];
  const visit = await post('/visit', { patient: patient.uuid, visitType: facility.uuid, location: ED_LOCATION_UUID }, 'start visit');
  created.visitUuid = visit.uuid;
  const triage = await get(`/queue/${ED_TRIAGE_QUEUE_UUID}?v=custom:(allowedStatuses:(uuid))`, 'triage queue');

  const weights: Record<string, number> = {};
  for (const priority of [NOT_URGENT, URGENT, EMERGENCY]) {
    const entry = await post(
      '/queue-entry',
      {
        queue: { uuid: ED_TRIAGE_QUEUE_UUID },
        patient: { uuid: patient.uuid },
        visit: { uuid: visit.uuid },
        status: { uuid: triage.allowedStatuses[0].uuid },
        priority: { uuid: priority },
        startedAt: new Date().toISOString(),
        sortWeight: 0,
      },
      'create queue entry',
    );
    const read = await get(`/queue-entry/${entry.uuid}?v=custom:(sortWeight)`, 'queue entry');
    weights[priority] = read.sortWeight;
    const ensured = await post('/orderexpansion/consultations/ensure', { queueEntryUuid: entry.uuid }, 'ensure consultation');
    expect(Object.keys(ensured), 'an emergency queue must not create a Consultation ServiceRequest').toHaveLength(0);
    await post(`/queue-entry/${entry.uuid}`, { endedAt: new Date().toISOString() }, 'end queue entry');
  }
  expect(weights[EMERGENCY]).toBeGreaterThan(weights[URGENT]);
  expect(weights[URGENT]).toBeGreaterThan(weights[NOT_URGENT]);
});
