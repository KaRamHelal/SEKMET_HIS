import { test, expect, request as pwRequest, APIRequestContext } from '@playwright/test';
import { randomUUID } from 'crypto';
import { O3_URL, ODOO_URL } from '../utils/configs/globalSetup';

// API-level (no browser) proof of the outpatient cash chain:
//   OpenMRS queue entry -> Consultation ServiceRequest -> /erp/outpatient-payments/collect-cash
//   -> Odoo srx.outpatient.payment.attempt -> paid POS order.
//
// The authenticated OpenMRS user is the cashier: its email must map to exactly one
// Odoo user (sekmet-erp OAuth uid) holding Billing Cashier/Finance Officer, and Odoo
// needs an open POS session. Override the defaults with SRX_E2E_CASHIER_USERNAME /
// SRX_E2E_CASHIER_PASSWORD when OZONE_USERNAME is not such a user.

const OUTPATIENT_CONSULTATION_CONCEPT_UUID = 'e96e2ce6-e326-46f2-8015-17572689c401';
const REST = `${O3_URL}/openmrs/ws/rest/v1`;

const cashierUser = process.env.SRX_E2E_CASHIER_USERNAME ?? process.env.OZONE_USERNAME;
const cashierPassword = process.env.SRX_E2E_CASHIER_PASSWORD ?? process.env.OZONE_PASSWORD;
const authHeaders = { 'Content-Type': 'application/json' };

const state: {
  patientUuid?: string;
  visitUuid?: string;
  queueEntryUuid?: string;
  serviceRequestUuid?: string;
  commandId: string;
  firstResult?: any;
} = { commandId: randomUUID() };

test.describe.configure({ mode: 'serial' });

// OpenMRS only accepts an OIDC session (Basic auth and admin-cli bearers are rejected),
// so log in over plain HTTP through Keycloak's login form and keep the session cookie.
let api: APIRequestContext;

test.beforeAll(async () => {
  api = await pwRequest.newContext();
  const loginPage = await api.get(`${O3_URL}/openmrs/oauth2login`);
  const html = await loginPage.text();
  const action = /action="([^"]+)"/.exec(html)?.[1]?.replace(/&amp;/g, '&');
  expect(action, 'Keycloak login form not found').toBeTruthy();
  await api.post(action!, {
    form: { username: cashierUser!, password: cashierPassword!, credentialId: '' },
  });
});

test.afterAll(async () => {
  await api?.dispose();
});

async function json(response: any, what: string) {
  const body = await response.text();
  expect(response.ok(), `${what} -> ${response.status()} ${body.slice(0, 600)}`).toBeTruthy();
  return body ? JSON.parse(body) : {};
}

async function get(request: APIRequestContext, path: string, what: string) {
  return json(await request.get(`${REST}${path}`, { headers: authHeaders }), what);
}

async function post(request: APIRequestContext, path: string, data: unknown, what: string) {
  return json(await request.post(`${REST}${path}`, { headers: authHeaders, data }), what);
}

async function collectCash(request: APIRequestContext, commandId: string, serviceRequestUuid: string) {
  return post(api, '/erp/outpatient-payments/collect-cash', { commandId, serviceRequestUuid }, 'collect-cash');
}

test('1. disposable patient with an active visit', async () => {
  expect(cashierUser && cashierPassword, 'OZONE_USERNAME/OZONE_PASSWORD (or SRX_E2E_CASHIER_*) must be set').toBeTruthy();

  const session = await get(api, '/session', 'session');
  expect(session.authenticated, 'cashier credentials were rejected by OpenMRS').toBe(true);

  const types = await get(api, '/patientidentifiertype?v=custom:(uuid,name,required)', 'identifier types');
  const idType = types.results.find((t: any) => t.required) ?? types.results[0];
  const sources = await get(api, '/idgen/identifiersource?v=default', 'idgen sources');
  const source = sources.results.find((s: any) => s.identifierType?.uuid === idType.uuid) ?? sources.results[0];
  const identifier = await post(api, `/idgen/identifiersource/${source.uuid}/identifier`, {}, 'generate identifier');

  const locations = await get(api, '/location?tag=Login%20Location&v=custom:(uuid,name)', 'locations');
  const location = locations.results[0];
  expect(location, 'no Login Location exists').toBeTruthy();

  const suffix = randomUUID().slice(0, 6);
  const patient = await post(api, '/patient', {
    person: {
      names: [{ givenName: `e2e_cash_${suffix}`, familyName: `outpatient${suffix}` }],
      gender: 'M',
      birthdate: '2002-08-16',
    },
    identifiers: [{ identifier: identifier.identifier, identifierType: idType.uuid, location: location.uuid, preferred: true }],
  }, 'create patient');
  state.patientUuid = patient.uuid;

  const visitTypes = await get(api, '/visittype?v=custom:(uuid,name)', 'visit types');
  const visit = await post(api, '/visit', {
    patient: state.patientUuid,
    visitType: visitTypes.results[0].uuid,
    location: location.uuid,
  }, 'start visit');
  state.visitUuid = visit.uuid;
});

test('2. check the patient into the Outpatient Consultation queue and create the ServiceRequest', async () => {
  const queues = await get(
    api,
    '/queue?v=custom:(uuid,name,service:(uuid),allowedStatuses:(uuid,display),allowedPriorities:(uuid,display))',
    'queues',
  );
  const queue = queues.results.find((q: any) => q.service?.uuid === OUTPATIENT_CONSULTATION_CONCEPT_UUID);
  expect(queue, 'no queue is bound to the Outpatient Consultation concept').toBeTruthy();

  const entry = await post(api, '/queue-entry', {
    queue: { uuid: queue.uuid },
    patient: { uuid: state.patientUuid },
    visit: { uuid: state.visitUuid },
    status: { uuid: queue.allowedStatuses[0].uuid },
    priority: { uuid: queue.allowedPriorities[0].uuid },
    priorityComment: '',
    startedAt: new Date().toISOString(),
    sortWeight: 0,
  }, 'create queue entry');
  state.queueEntryUuid = entry.uuid;

  const ensured = await post(api, '/orderexpansion/consultations/ensure', { queueEntryUuid: state.queueEntryUuid }, 'ensure consultation');
  expect(ensured.patientUuid).toBe(state.patientUuid);
  expect(ensured.visitUuid).toBe(state.visitUuid);
  state.serviceRequestUuid = ensured.serviceRequestUuid;

  const active = await get(api, `/orderexpansion/consultations/active?patientUuid=${state.patientUuid}`, 'active consultation');
  expect(active.consultation?.serviceRequestUuid).toBe(state.serviceRequestUuid);
});

test('3. cash collection succeeds through OpenMRS -> Odoo', async () => {
  // The patient reaches Odoo through the async CDC route, so the first attempts may
  // legitimately be charge_not_ready (mapping_pending). That state is safe to retry.
  let result: any;
  await expect.poll(async () => {
    result = await collectCash(api, state.commandId, state.serviceRequestUuid!);
    return result.status;
  }, { timeout: 120_000, intervals: [3_000, 5_000, 10_000], message: 'charge never became ready' }).not.toBe('charge_not_ready');
  state.firstResult = result;
  expect(result.command_id).toBe(state.commandId);
  expect(result.resource_uuid).toBe(state.serviceRequestUuid);
  expect(result.status, `unexpected outcome: ${JSON.stringify(result)}`).toBe('succeeded');
});

test('4. replaying the same command is idempotent', async () => {
  const replay = await collectCash(api, state.commandId, state.serviceRequestUuid!);
  expect(['succeeded', 'reconciled_succeeded']).toContain(replay.status);
});

test('5. a fresh command cannot charge the same consultation twice', async () => {
  // Money safety is what matters: a second command must never create a second charge.
  // Step 6 asserts the single paid POS order; here we only record how the API answers.
  const response = await api.post(`${REST}/erp/outpatient-payments/collect-cash`, {
    headers: authHeaders,
    data: { commandId: randomUUID(), serviceRequestUuid: state.serviceRequestUuid },
  });
  const body = await response.text();
  test.info().annotations.push({ type: 'second-command-response', description: `${response.status()} ${body.slice(0, 200)}` });
  if (response.ok()) {
    expect(['succeeded', 'reconciled_succeeded']).toContain(JSON.parse(body).status);
  }
});

test('6. Odoo holds exactly one paid POS order for the consultation', async () => {
  const request = await pwRequest.newContext();
  // Odoo signs in through Keycloak as the same cashier, whose ERP account and
  // groups read its own payment attempt and POS order (HIS-0020 D225).
  const loginHtml = await (await request.get(`${ODOO_URL}/web/login`)).text();
  const providerLink = /href="([^"]*openid-connect\/auth[^"]*)"/.exec(loginHtml)?.[1]?.replace(/&amp;/g, '&');
  // Odoo may already have redirected straight to Keycloak's login form.
  const kcHtml = providerLink ? await (await request.get(providerLink)).text() : loginHtml;
  const kcAction = /action="([^"]+)"/.exec(kcHtml)?.[1]?.replace(/&amp;/g, '&');
  expect(kcAction, 'Keycloak login form not found for Odoo').toBeTruthy();
  await request.post(kcAction!, {
    form: { username: cashierUser!, password: cashierPassword!, credentialId: '' },
  });

  const callKw = async (model: string, method: string, args: unknown[], kwargs: Record<string, unknown> = {}) => {
    const response = await request.post(`${ODOO_URL}/web/dataset/call_kw/${model}/${method}`, {
      data: { jsonrpc: '2.0', method: 'call', params: { model, method, args, kwargs } },
    });
    const body = await response.json();
    expect(body.error, JSON.stringify(body.error)).toBeUndefined();
    return body.result;
  };

  const attempts = await callKw('srx.outpatient.payment.attempt', 'search_read',
    [[['resource_uuid', '=', state.serviceRequestUuid]]],
    { fields: ['state', 'pos_order_id', 'command_id'] });
  const succeeded = attempts.filter((a: any) => ['succeeded', 'reconciled_succeeded'].includes(a.state));
  expect(succeeded, `attempts: ${JSON.stringify(attempts)}`).toHaveLength(1);
  expect(succeeded[0].pos_order_id, 'succeeded attempt has no POS order').toBeTruthy();

  const orders = await callKw('pos.order', 'read', [[succeeded[0].pos_order_id[0]], ['state', 'amount_total', 'amount_paid']]);
  expect(['paid', 'done', 'invoiced']).toContain(orders[0].state);
  expect(orders[0].amount_total).toBeGreaterThan(0);
  expect(orders[0].amount_paid).toBeGreaterThanOrEqual(orders[0].amount_total);
});

// ---------------------------------------------------------------------------
// D191 multi-service: one visit, several billable services, each paid separately.
// Needs the Ophthalmology and Orthopedics Consultation clinic queues (HIS-0027) on the target environment.
// ---------------------------------------------------------------------------

const multi: {
  patientUuid?: string;
  visitUuid?: string;
  eye?: any;
  ortho?: any;
  eyeCommand: string;
  orthoCommand: string;
} = { eyeCommand: randomUUID(), orthoCommand: randomUUID() };

async function newPatientWithVisit() {
  const types = await get(api, '/patientidentifiertype?v=custom:(uuid,name,required)', 'identifier types');
  const idType = types.results.find((t: any) => t.required) ?? types.results[0];
  const sources = await get(api, '/idgen/identifiersource?v=default', 'idgen sources');
  const source = sources.results.find((s: any) => s.identifierType?.uuid === idType.uuid) ?? sources.results[0];
  const identifier = await post(api, `/idgen/identifiersource/${source.uuid}/identifier`, {}, 'generate identifier');
  const locations = await get(api, '/location?tag=Login%20Location&v=custom:(uuid,name)', 'locations');
  const location = locations.results[0];
  const suffix = randomUUID().slice(0, 6);
  const patient = await post(api, '/patient', {
    person: {
      names: [{ givenName: `e2e_multi_${suffix}`, familyName: `outpatient${suffix}` }],
      gender: 'M',
      birthdate: '2002-08-16',
    },
    identifiers: [{ identifier: identifier.identifier, identifierType: idType.uuid, location: location.uuid, preferred: true }],
  }, 'create patient');
  const visitTypes = await get(api, '/visittype?v=custom:(uuid,name)', 'visit types');
  const visit = await post(api, '/visit', {
    patient: patient.uuid,
    visitType: visitTypes.results[0].uuid,
    location: location.uuid,
  }, 'start visit');
  return { patientUuid: patient.uuid as string, visitUuid: visit.uuid as string };
}

async function checkInByQueueName(queueName: string, patientUuid: string, visitUuid: string) {
  const queues = await get(
    api,
    '/queue?v=custom:(uuid,name,allowedStatuses:(uuid,display),allowedPriorities:(uuid,display))',
    'queues',
  );
  const queue = queues.results.find((q: any) => q.name === queueName);
  expect(queue, `queue "${queueName}" does not exist (is the S4 seed loaded?)`).toBeTruthy();
  const entry = await post(api, '/queue-entry', {
    queue: { uuid: queue.uuid },
    patient: { uuid: patientUuid },
    visit: { uuid: visitUuid },
    status: { uuid: queue.allowedStatuses[0].uuid },
    priority: { uuid: queue.allowedPriorities[0].uuid },
    priorityComment: '',
    startedAt: new Date().toISOString(),
    sortWeight: 0,
  }, `check in to ${queueName}`);
  return post(api, '/orderexpansion/consultations/ensure', { queueEntryUuid: entry.uuid }, `ensure ${queueName}`);
}

test('7. one visit, checked into Eye and Orthopedic; Triage creates no charge', async () => {
  const created = await newPatientWithVisit();
  multi.patientUuid = created.patientUuid;
  multi.visitUuid = created.visitUuid;

  multi.eye = await checkInByQueueName('Ophthalmology Consultation', created.patientUuid, created.visitUuid);
  multi.ortho = await checkInByQueueName('Orthopedics Consultation', created.patientUuid, created.visitUuid);
  expect(multi.eye.serviceRequestUuid).toBeTruthy();
  expect(multi.ortho.serviceRequestUuid).toBeTruthy();
  expect(multi.eye.serviceRequestUuid).not.toBe(multi.ortho.serviceRequestUuid);
  expect(multi.eye.visitUuid).toBe(created.visitUuid);
  expect(multi.ortho.visitUuid).toBe(created.visitUuid);

  const triage = await checkInByQueueName('Outpatient Triage', created.patientUuid, created.visitUuid);
  expect(Object.keys(triage), 'a non-billable queue must not create a Consultation ServiceRequest').toHaveLength(0);

  const active = await get(api, `/orderexpansion/consultations/active?patientUuid=${created.patientUuid}`, 'active consultations');
  const uuids = (active.consultations as any[]).map((c) => c.serviceRequestUuid).sort();
  expect(uuids).toEqual([multi.eye.serviceRequestUuid, multi.ortho.serviceRequestUuid].sort());
});

test('8. each service is collected once with its own command', async () => {
  let eye: any;
  await expect.poll(async () => {
    eye = await collectCash(api, multi.eyeCommand, multi.eye.serviceRequestUuid);
    return eye.status;
  }, { timeout: 120_000, intervals: [3_000, 5_000, 10_000], message: 'eye charge never became ready' }).not.toBe('charge_not_ready');
  expect(eye.status).toBe('succeeded');

  let ortho: any;
  await expect.poll(async () => {
    ortho = await collectCash(api, multi.orthoCommand, multi.ortho.serviceRequestUuid);
    return ortho.status;
  }, { timeout: 120_000, intervals: [3_000, 5_000, 10_000], message: 'ortho charge never became ready' }).not.toBe('charge_not_ready');
  expect(ortho.status).toBe('succeeded');
  expect(ortho.pos_order_id).not.toBe(eye.pos_order_id);

  const replay = await collectCash(api, multi.eyeCommand, multi.eye.serviceRequestUuid);
  expect(['succeeded', 'reconciled_succeeded']).toContain(replay.status);
});

test('9. Odoo holds one paid POS order per service', async () => {
  const request = await pwRequest.newContext();
  const loginHtml = await (await request.get(`${ODOO_URL}/web/login`)).text();
  const providerLink = /href="([^"]*openid-connect\/auth[^"]*)"/.exec(loginHtml)?.[1]?.replace(/&amp;/g, '&');
  const kcHtml = providerLink ? await (await request.get(providerLink)).text() : loginHtml;
  const kcAction = /action="([^"]+)"/.exec(kcHtml)?.[1]?.replace(/&amp;/g, '&');
  expect(kcAction, 'Keycloak login form not found for Odoo').toBeTruthy();
  await request.post(kcAction!, {
    form: { username: cashierUser!, password: cashierPassword!, credentialId: '' },
  });
  const callKw = async (model: string, method: string, args: unknown[], kwargs: Record<string, unknown> = {}) => {
    const response = await request.post(`${ODOO_URL}/web/dataset/call_kw/${model}/${method}`, {
      data: { jsonrpc: '2.0', method: 'call', params: { model, method, args, kwargs } },
    });
    const body = await response.json();
    expect(body.error, JSON.stringify(body.error)).toBeUndefined();
    return body.result;
  };

  const posOrders: number[] = [];
  for (const consultation of [multi.eye, multi.ortho]) {
    const attempts = await callKw('srx.outpatient.payment.attempt', 'search_read',
      [[['resource_uuid', '=', consultation.serviceRequestUuid]]],
      { fields: ['state', 'pos_order_id'] });
    const succeeded = attempts.filter((a: any) => ['succeeded', 'reconciled_succeeded'].includes(a.state));
    expect(succeeded, `attempts: ${JSON.stringify(attempts)}`).toHaveLength(1);
    const order = (await callKw('pos.order', 'read', [[succeeded[0].pos_order_id[0]], ['state', 'amount_total', 'amount_paid']]))[0];
    expect(['paid', 'done', 'invoiced']).toContain(order.state);
    expect(order.amount_paid).toBeGreaterThanOrEqual(order.amount_total);
    posOrders.push(succeeded[0].pos_order_id[0]);
  }
  expect(new Set(posOrders).size, 'each service must have its own POS order').toBe(2);
  await request.dispose();
});

test('10. the cashier desk shows the own EGP session and every outpatient cash desk (HIS-0020 D222)', async () => {
  const status = await get(api, '/erp/cashier/session', 'cashier desk session');
  expect(status.erpAccount, 'the cashier has an ERP account').toBeUndefined();
  expect(['opening_control', 'opened']).toContain(status.session?.state);
  expect(status.session?.currency).toBe('EGP');
  const desks = (status.desks ?? []).map((desk: any) => desk.name);
  for (const name of ['Outpatient Cash Desk', 'Outpatient Cash Desk 2', 'Outpatient Cash Desk 3']) {
    expect(desks, JSON.stringify(desks)).toContain(name);
  }
});
