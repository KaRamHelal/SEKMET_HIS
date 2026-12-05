import { Page, expect } from '@playwright/test';
import { O3_URL } from '../configs/globalSetup';
import { Keycloak, user } from './keycloak';

export var patientName = {
  firstName : '',
  givenName : '',
  updatedFirstName : ''
}

var patientFullName = '';

export var openmrsRoleName = {
  roleName : `${Array.from({ length: 8 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`
}

export const delay = (mills) => {
  const endTime = Date.now() + mills;
  while (Date.now() < endTime) {
    // Do nothing, just wait
  }
};

type ExactImagingOrder = {
  uuid: string;
  orderNumber: string;
  patientUuid: string;
  encounterUuid: string;
  conceptUuid: string;
};

export class OpenMRS {
  private patientUuid: string | null = null;

  private static readonly imagingOrderTypeUuid = '80a9242f-bf45-4f7d-9654-8b7fd7412532';

  constructor(readonly page: Page) {}

  readonly patientSearchIcon = () => this.page.locator('[data-testid="searchPatientIcon"]');
  readonly patientSearchBar = () => this.page.locator('[data-testid="patientSearchBar"]');
  readonly createPatientButton = () => this.page.locator('button[type=submit]');

  private async enterClinicalHome() {
    await expect.poll(() => new URL(this.page.url()).pathname).toMatch(/^\/(?:login\/location|home)(?:\/.*)?$/);

    if (new URL(this.page.url()).pathname === '/login/location') {
      const locationOption = this.page.getByRole('radio').first();
      await expect(locationOption).toBeVisible();
      const locationId = await locationOption.getAttribute('id');
      if (!locationId) {
        throw new Error('visible login location does not have a label target');
      }
      await this.page.locator(`label[for="${locationId}"]`).click();
      await this.page.getByRole('button', { name: /confirm/i }).click();
    }

    await expect.poll(() => new URL(this.page.url()).pathname).toMatch(/^\/home(?:\/.*)?$/);
  }

  async login() {
    const facadeUrl = process.env.O3_FACADE_URL;
    await this.page.goto(facadeUrl || `${O3_URL}`);
    if (facadeUrl) {
      await expect(this.page.getByRole('heading', { name: 'Welcome to SEKMET' })).toBeVisible();
      await this.page.getByRole('link', { name: 'Sign in securely' }).click();
    }
    const keycloak = new Keycloak(this.page);
    await keycloak.enterCredentials();
    if (facadeUrl) {
      await expect(this.page).toHaveURL(`${facadeUrl}/apps`);
      await this.page.getByRole('link', { name: /^SEKMET Clinical/ }).click();
      await expect.poll(() => new URL(this.page.url()).hostname).toBe(new URL(O3_URL).hostname);
    }
    await this.enterClinicalHome();
    await expect(this.page.getByRole('button', { name: /search patient/i })).toBeEnabled();
    await expect(this.page.getByRole('button', { name: 'Add patient', exact: true })).toBeEnabled();
    await expect(this.page.getByRole('button', { name: /my account/i })).toBeEnabled();
    await expect(this.page.getByRole('button', { name: /app Menu/i })).toBeEnabled();
  }

  async open() {
    await this.page.goto(`${O3_URL}`), delay(4000);
    await expect(this.page.locator('#username')).toBeVisible();
    const keycloak = new Keycloak(this.page);
    await keycloak.enterUserCredentials();
    await this.enterClinicalHome();
  }

  async createPatient() {
    patientName = {
      firstName : `e2e_test_${Array.from({ length: 4 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`,
      givenName : `${Array.from({ length: 8 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`, 
      updatedFirstName: `${Array.from({ length: 8 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`
    }
    patientFullName = patientName.firstName + ' ' + patientName.givenName;
    await this.page.getByRole('button', { name: 'Add patient', exact: true }).click();
    await expect(this.createPatientButton()).toBeEnabled();
    await this.page.locator('#givenName').fill(`${patientName.firstName}`);
    await this.page.locator('#familyName').fill(`${patientName.givenName}`);
    await this.page.locator('label').filter({ hasText: /^Male$/ }).locator('span').first().click();
    await this.page.getByRole('spinbutton', { name: 'day, Date of birth' }).fill('16');
    await this.page.getByRole('spinbutton', { name: 'month, Date of birth' }).fill('08');
    await this.page.getByRole('spinbutton', { name: 'year, Date of birth' }).fill('2002');
    await this.createPatientButton().click();
    await expect(this.page.getByText(/new patient created/i)).toBeVisible(), delay(3000);;
  }

  async goToHomePage() {
    await this.page.goto(`${O3_URL}/home`);
    await expect(this.page).toHaveURL(/.*home/);
  }

  async searchPatient(searchText: string) {
    await this.goToHomePage();
    await this.patientSearchIcon().click();
    await this.patientSearchBar().fill(searchText);
    await this.page.getByRole('link', { name: `${patientFullName}` }).first().click();
    await expect(this.page).toHaveURL(/\/patient\/[0-9a-f-]+\//i);
    this.patientUuid = await this.getPatientUuid();
  }

  async searchPatientId() {
    await this.searchPatient(`${patientName.firstName + ' ' + patientName.givenName}`);
    await expect(this.page.getByText(/actions/i, {exact: true})).toBeVisible();
    await this.page.getByRole('button', { name: /actions/i, exact: true }).click();
    await expect(this.page.getByText(/edit patient details/i)).toBeVisible();
    await this.page.getByRole('menuitem', { name: /edit patient details/i }).click(), delay(4000);
    await expect(this.page.getByText('Identifiers', {exact: true})).toBeVisible();
    await expect(this.page.getByText('OpenMRS ID', {exact: true})).toBeVisible();
  }

  async getOpenMrsIdentifier() {
    await this.searchPatient(`${patientName.firstName} ${patientName.givenName}`);
    if (!this.patientUuid) {
      throw new Error('Cannot read the OpenMRS identifier before capturing the patient UUID');
    }

    const endpoint = new URL(`/openmrs/ws/rest/v1/patient/${this.patientUuid}`, O3_URL);
    endpoint.searchParams.set('v', 'custom:(identifiers:(identifier,identifierType:(name)))');
    const response = await this.page.request.get(endpoint.toString());
    expect(response.ok(), `patient identifier read failed with HTTP ${response.status()}`).toBeTruthy();
    const patient = await response.json();
    const identifier = patient.identifiers?.find(
      (candidate: { identifier?: string; identifierType?: { name?: string } }) =>
        candidate.identifierType?.name === 'OpenMRS ID'
    )?.identifier;
    expect(identifier, 'the synthetic patient has no OpenMRS ID identifier').toBeTruthy();
    return identifier as string;
  }

  async createInternalImagingOrder() {
    if (!this.patientUuid) {
      throw new Error('Cannot place an imaging order before capturing the patient UUID');
    }
    await this.page.getByLabel(/order basket/i).click();
    const imagingPanel = this.page.getByText(/imaging orders/i).locator('xpath=../..');
    await expect(imagingPanel.getByRole('button', { name: /^add$/i })).toBeVisible();
    await imagingPanel.getByRole('button', { name: /^add$/i }).click();
    await this.page.getByRole('searchbox').fill('X-ray imaging');
    const result = this.page.getByRole('listitem').filter({ hasText: 'X-ray imaging' }).first();
    await expect(result).toBeVisible();
    await result.getByRole('button', { name: /order form/i }).click();

    const destination = this.page.getByLabel(/fulfillment destination/i);
    if (await destination.isEnabled()) {
      await destination.selectOption('internal');
    }
    const serviceLocation = this.page.getByRole('combobox', { name: /service location/i });
    await expect(serviceLocation).toBeVisible();
    await serviceLocation.click();
    await this.page.getByRole('option').first().click();
    await this.page.getByRole('button', { name: /^save order$/i }).click();
    await this.page.getByRole('button', { name: /sign and close/i }).click();
    await expect(this.page.getByText(/^order placed$/i)).toBeVisible();

    const endpoint = new URL('/openmrs/ws/rest/v1/order', O3_URL);
    endpoint.searchParams.set('patient', this.patientUuid);
    endpoint.searchParams.set('orderTypes', OpenMRS.imagingOrderTypeUuid);
    endpoint.searchParams.set('excludeDiscontinueOrders', 'true');
    endpoint.searchParams.set(
      'v',
      'custom:(uuid,orderNumber,orderType:(uuid),patient:(uuid),encounter:(uuid),concept:(uuid,display),action)',
    );
    const response = await this.page.request.get(endpoint.toString());
    expect(response.ok(), `imaging order read failed with HTTP ${response.status()}`).toBeTruthy();
    const body = await response.json();
    const orders = (body.results ?? []).filter(
      (order: { orderType?: { uuid?: string }; concept?: { display?: string }; action?: string }) =>
        order.orderType?.uuid === OpenMRS.imagingOrderTypeUuid &&
        order.concept?.display === 'X-ray imaging' &&
        order.action !== 'DISCONTINUE',
    );
    expect(orders.length, 'the signed imaging order is not uniquely readable').toBe(1);
    expect(orders[0].uuid, 'the signed imaging order has no UUID').toBeTruthy();
    expect(orders[0].orderNumber, 'the signed imaging order has no native order number').toBeTruthy();
    expect(orders[0].patient?.uuid, 'the signed imaging order has no patient UUID').toBe(this.patientUuid);
    expect(orders[0].encounter?.uuid, 'the signed imaging order has no encounter UUID').toBeTruthy();
    expect(orders[0].concept?.uuid, 'the signed imaging order has no concept UUID').toBeTruthy();
    return {
      uuid: orders[0].uuid as string,
      orderNumber: orders[0].orderNumber as string,
      patientUuid: orders[0].patient.uuid as string,
      encounterUuid: orders[0].encounter.uuid as string,
      conceptUuid: orders[0].concept.uuid as string,
    } satisfies ExactImagingOrder;
  }

  async readExactImagingAttachment(orderUuid: string, studyUid: string) {
    if (!this.patientUuid) {
      throw new Error('Cannot read imaging attachments before capturing the patient UUID');
    }
    const endpoint = new URL('/openmrs/ws/rest/v1/attachment', O3_URL);
    endpoint.searchParams.set('patient', this.patientUuid);
    endpoint.searchParams.set('v', 'full');
    endpoint.searchParams.set('limit', '100');
    const response = await this.page.request.get(endpoint.toString());
    expect(response.ok(), `attachment read failed with HTTP ${response.status()}`).toBeTruthy();
    const body = await response.json();
    const expectedSuffix = `/stone-webviewer/index.html?study=${studyUid}`;
    return (body.results ?? []).filter(
      (attachment: { comment?: string; order?: { uuid?: string } }) =>
        attachment.order?.uuid === orderUuid && attachment.comment?.endsWith(expectedSuffix),
    );
  }

  async expectExactImagingClinicalState(
    order: ExactImagingOrder,
    attachmentUuid: string,
    narrative: string,
  ) {
    const fhirRead = async (resourceType: 'Observation' | 'DiagnosticReport') => {
      const endpoint = new URL(`/openmrs/ws/fhir2/R4/${resourceType}/${order.uuid}`, O3_URL);
      const response = await this.page.request.get(endpoint.toString());
      expect(response.ok(), `${resourceType} read failed with HTTP ${response.status()}`).toBeTruthy();
      return response.json();
    };

    const observation = await fhirRead('Observation');
    expect(observation.id).toBe(order.uuid);
    expect(observation.status).toBe('final');
    expect(observation.subject?.reference).toBe(`Patient/${order.patientUuid}`);
    expect(observation.encounter?.reference).toBe(`Encounter/${order.encounterUuid}`);
    expect(observation.basedOn).toEqual([{ reference: `ServiceRequest/${order.uuid}` }]);
    expect(observation.code?.coding?.some(
      (coding: { code?: string }) => coding.code === '1392AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
    )).toBeTruthy();
    expect(observation.valueString).toBe(narrative);

    const report = await fhirRead('DiagnosticReport');
    expect(report.id).toBe(order.uuid);
    expect(report.status).toBe('final');
    expect(report.subject?.reference).toBe(`Patient/${order.patientUuid}`);
    expect(report.encounter?.reference).toBe(`Encounter/${order.encounterUuid}`);
    expect(report.basedOn).toEqual([{ reference: `ServiceRequest/${order.uuid}` }]);
    expect(report.code?.coding?.some((coding: { code?: string }) => coding.code === order.conceptUuid)).toBeTruthy();
    expect(report.issued).toBeTruthy();
    expect(report.meta?.lastUpdated).toBeTruthy();
    expect(report.performer).toHaveLength(1);
    expect(report.performer[0]?.reference).toMatch(/^Practitioner\/[0-9a-f-]{36}$/i);
    expect(report.result?.map((result: { reference?: string }) => result.reference).sort()).toEqual(
      [`Observation/${attachmentUuid}`, `Observation/${order.uuid}`].sort(),
    );

    const procedureEndpoint = new URL(`/openmrs/ws/rest/v1/procedure/${order.uuid}`, O3_URL);
    procedureEndpoint.searchParams.set('v', 'full');
    const procedureResponse = await this.page.request.get(procedureEndpoint.toString());
    expect(procedureResponse.ok(), `procedure read failed with HTTP ${procedureResponse.status()}`).toBeTruthy();
    const procedure = await procedureResponse.json();
    expect(procedure.uuid).toBe(order.uuid);
    expect(procedure.requestedOrder?.uuid).toBe(order.uuid);
    expect(procedure.patient?.uuid).toBe(order.patientUuid);
    expect(procedure.encounter?.uuid).toBe(order.encounterUuid);
    expect(procedure.procedureCoded?.uuid).toBe(order.conceptUuid);
    expect(procedure.procedureType?.uuid).toBe('b8bd2919-21c2-4f44-b5ea-8b40a124e33f');
    expect(procedure.status?.uuid).toBe('1267AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA');
    expect(procedure.bodySite?.uuid).toBeTruthy();
    expect(procedure.performer?.uuid).toBeTruthy();
    expect(Number.isFinite(Date.parse(procedure.startDateTime))).toBeTruthy();
    expect(Number.isFinite(Date.parse(procedure.endDateTime))).toBeTruthy();
    expect(Date.parse(procedure.endDateTime)).toBeGreaterThanOrEqual(Date.parse(procedure.startDateTime));
    expect(procedure.estimatedStartDate).toBeFalsy();
    expect(procedure.voided).toBeFalsy();

    const acknowledgementEndpoint = new URL('/openmrs/ws/rest/v1/encounter', O3_URL);
    acknowledgementEndpoint.searchParams.set('patient', order.patientUuid);
    acknowledgementEndpoint.searchParams.set('encounterType', 'b7571b40-4f7b-5226-bfb2-e3008b2f29d9');
    acknowledgementEndpoint.searchParams.set(
      'v',
      'custom:(uuid,voided,encounterType:(uuid),encounterProviders:(provider:(uuid)),obs:(uuid,voided,order:(uuid),concept:(uuid),value))',
    );
    const acknowledgementResponse = await this.page.request.get(acknowledgementEndpoint.toString());
    expect(
      acknowledgementResponse.ok(),
      `acknowledgement read failed with HTTP ${acknowledgementResponse.status()}`,
    ).toBeTruthy();
    const acknowledgementBody = await acknowledgementResponse.json();
    const acknowledgements = (acknowledgementBody.results ?? []).filter(
      (encounter: {
        voided?: boolean;
        encounterType?: { uuid?: string };
        encounterProviders?: Array<{ provider?: { uuid?: string } }>;
        obs?: Array<{
          voided?: boolean;
          order?: { uuid?: string };
          concept?: { uuid?: string };
          value?: boolean;
        }>;
      }) =>
        !encounter.voided &&
        encounter.encounterType?.uuid === 'b7571b40-4f7b-5226-bfb2-e3008b2f29d9' &&
        encounter.encounterProviders?.some((provider) => provider.provider?.uuid) &&
        encounter.obs?.some(
          (obs) =>
            !obs.voided &&
            obs.order?.uuid === order.uuid &&
            obs.concept?.uuid === '8cde306c-9df3-5a90-85f2-e2d03d5d2565' &&
            obs.value === true,
        ),
    );
    expect(acknowledgements, 'the exact final imaging result was not acknowledged once').toHaveLength(1);
  }

  async extractUuidFromURL(url) {
    // Regular expression to match UUID in URL
    var regex = /\/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\//;

    var match = regex.exec(url);

    // If a match is found, return the UUID, else return null
    if (match && match.length > 1) {
        return match[1].toString();
    } else {
        return null;
    }
  }

  async getPatientUuid() {
    let url = await this.page.url();
    return this.extractUuidFromURL(url);
  }

  async startPatientVisit() {
    await this.searchPatient(`${patientName.firstName + ' ' + patientName.givenName}`);
    const actions = this.page.getByRole('button', { name: /actions/i, exact: true });
    await actions.evaluate((element) => element.scrollIntoView({ block: 'center' }));
    await actions.click();
    await this.page.getByRole('menuitem', { name: /add visit/i }).click();

    const visitLocation = this.page.getByRole('combobox', { name: /select a location/i });
    await expect(visitLocation).toBeVisible();
    await expect.poll(async () => (await visitLocation.inputValue()).trim()).not.toBe('');

    const visitForm = this.page.locator('form');
    await expect(visitForm.getByRole('heading', { name: /visit type/i })).toBeHidden();
    await visitForm.getByRole('button', { name: /start visit/i }).click();
    await expect(this.page.getByText(/facility visit started successfully/i)).toBeVisible(), delay(6000);
  }

  async endPatientVisit() {
    await this.searchPatient(`${patientName.givenName}`);
    await this.page.getByRole('button', { name: /actions/i, exact: true }).click(), delay(3000);
    await expect(this.page.getByRole('menuitem', { name: /end visit/i })).toBeVisible();
    await this.page.getByRole('menuitem', { name: /end visit/i }).click(), delay(2000);
    await this.page.getByRole('button', { name: /danger end Visit/i }).click();
    await expect(this.page.getByText(/visit ended/i)).toBeVisible(), delay(6000);
  }

  async deletePatient() {
    if (!this.patientUuid) {
      throw new Error('Cannot delete the test patient before its O3 patient UUID has been captured');
    }

    // Match the official O3 E2E cleanup contract. O3 does not expose patient
    // record deletion as a browser action; its own suites use authenticated
    // OpenMRS REST deletion and verify the result from the O3 patient search.
    const endpoint = new URL(`/openmrs/ws/rest/v1/patient/${this.patientUuid}`, O3_URL);
    const response = await this.page.request.delete(endpoint.toString());
    expect(response.ok(), `patient deletion failed with HTTP ${response.status()}`).toBeTruthy();

    await this.goToHomePage();
    await this.patientSearchIcon().click();
    await this.patientSearchBar().fill(`${patientName.firstName} ${patientName.givenName}`);
    await expect(this.page.getByRole('link', { name: patientFullName })).toHaveCount(0);
  }

  async addPatientCondition() {
    await this.page.getByRole('link', { name: /conditions/i }).click();
    await this.page.getByText(/record conditions/i).click();
    await this.page.getByPlaceholder(/search conditions/i).fill('Typhoid fever');
    await this.page.getByRole('menuitem', { name: 'Typhoid fever' }).click();
    await this.page.getByRole('spinbutton', { name: 'day, Onset date' }).fill('27');
    await this.page.getByRole('spinbutton', { name: 'month, Onset date' }).fill('07');
    await this.page.getByRole('spinbutton', { name: 'year, Onset date' }).fill('2023');
    await this.page.locator('label').filter({ hasText: /^Active$/ }).locator('span').first().click();
    await this.page.getByRole('button', { name: /save & close/i }).click();
    await expect(this.page.getByText(/condition saved successfully/i)).toBeVisible(), delay(2000);
    await expect(this.page.locator('table tbody tr:nth-child(1) td:nth-child(1)')).toHaveText('Typhoid fever');
  }

  async voidPatientCondition() {
    await this.page.getByRole('link', { name: /conditions/i }).click();
    await this.page.getByRole('button', { name: /options/i }).click();
    await this.page.getByRole('menuitem', { name: /delete/i }).click();
    await this.page.getByRole('button', { name: /delete/i }).click();
    await expect(this.page.getByText(/condition deleted/i)).toBeVisible();
  }

  async addPatientBiometrics() {
    await this.page.getByRole('link', { name: /vitals & Biometrics/i }).click();
    await this.page.getByText('Record biometrics').click();
    await this.page.getByRole('spinbutton', { name: /weight/i }).fill('78');
    await this.page.getByRole('spinbutton', { name: /height/i }).fill('165');
    await this.page.getByRole('spinbutton', { name: /muac/i }).fill('34');
    await this.page.getByRole('button', { name: /save and close/i }).click();
    await expect(this.page.getByText(/biometrics saved/i)).toBeVisible();
  }

  async addPatientAppointment() {
    await this.page.getByRole('link', { name: /appointments/i }).click();
    await this.page.getByRole('button', { name: 'Add', exact: true }).click();
    await this.page.getByLabel(/select a service/i).selectOption('General Medicine service');
    await this.page.getByLabel(/select an appointment type/i).selectOption('Scheduled');
    await this.page.locator('#duration').fill('40');
    await this.page.getByPlaceholder(/write any additional points here/i).fill('This is an appointment.');
    await this.page.getByRole('button', { name: /save and close/i }).click();
    await expect(this.page.getByText(/appointment scheduled/i)).toBeVisible();
    await this.page.getByRole('tab', { name: /today/i }).click();
    await expect(this.page.locator('table tbody tr:nth-child(1) td:nth-child(3)')).toHaveText(/general medicine service/i);
    await expect(this.page.locator('table tbody tr:nth-child(1) td:nth-child(5)')).toHaveText(/scheduled/i);
    await expect(this.page.locator('table tbody tr:nth-child(1) td:nth-child(4)')).toHaveText(/scheduled/i);
  }

  async cancelPatientAppointment() {
    await this.page.getByRole('link', { name: /appointments/i }).click();
    await this.page.getByRole('tab', { name: /today/i }).click();
    await this.page.getByRole('button', { name: /options/i }).click();
    await this.page.getByRole('menuitem', { name: /cancel/i }).click();
    await this.page.getByRole('button', { name: /cancel appointment/i }).click();
    await expect(this.page.getByText(/appointment cancelled successfully/i)).toBeVisible();
   }

   async navigateToAttachments() {
    await (this.page.getByRole('link', { name: /attachments/i })).click();
  }

  async navigateToLabOrderForm() {
    await this.page.getByLabel(/order basket/i).click(), delay(2000);
    await expect(this.page.locator('text=Lab orders').locator('xpath=../..').locator('button:has-text("Add")')).toBeVisible();
    await this.page.locator('text=Lab orders').locator('xpath=../..').locator('button:has-text("Add")').click();
  }

  async saveLabOrder(orderName: string) {
    const labResult = this.page.getByRole('listitem').filter({ hasText: orderName }).first();
    await expect(labResult).toBeVisible();
    await labResult.getByRole('button', { name: /order form/i }).click();
    await this.page.getByLabel(/fulfillment destination/i).selectOption('internal');
    const serviceLocation = this.page.getByRole('combobox', { name: /service location/i });
    await expect(serviceLocation).toBeEnabled();
    await serviceLocation.click();
    await this.page.getByRole('option').first().click();
    await this.page.getByRole('button', { name: /save order/i }).click();
    await this.page.getByRole('button', { name: /sign and close/i }).click();
    await expect(this.page.getByText(/^order placed$/i)).toBeVisible(), delay(5000);
  }

  async navigateToLabOrders() {
    await this.page.getByRole('link', { name: /orders/i }).click();
  }

  async recordWeight() {
    await this.page.getByRole('link', { name: /vitals & biometrics/i }).click();
    await this.page.getByRole('button', { name: /record biometrics/i }).click();
    await this.page.getByRole('spinbutton', { name: /weight/i }).fill('75');
    await this.page.getByRole('button', { name: /save and close/i }).click();
    await expect(this.page.getByText(/vitals and biometrics saved/i)).toBeVisible(), delay(2000);
  }

  async voidEncounter() {
    await this.page.getByRole('link', { name: /visits/i }).click();
    await this.page.getByRole('tab', { name: /all encounters/i }).click();
    await this.page.getByRole('button', { name: /options/i, exact: true }).click();
    await this.page.getByRole('menuitem', { name: /delete this encounter/i }).click();
    await this.page.getByRole('button', { name: /danger delete/i }).click();
    await expect(this.page.getByText(/encounter deleted/i)).toBeVisible(), delay(5000);
  }

  async voidObs() {
    await this.page.getByRole('link', { name: 'Vitals & Biometrics' }).click();
    await this.page.getByRole('button', { name: 'Options' }).click();
    await this.page.getByRole('menuitem', { name: 'Delete' }).click();
    await this.page.getByRole('button', { name: 'danger Delete' }).click(), delay(5000);
  }

  async cancelLabOrder(orderName = 'Blood urea nitrogen') {
    await this.page.getByRole('link', { name: /orders/i }).click();
    const orderRow = this.page.getByRole('row').filter({ hasText: orderName });
    await expect(orderRow).toBeVisible();
    await orderRow.getByRole('button', { name: /actions menu|options/i }).click();
    await this.page.getByRole('menuitem', { name: /cancel order/i }).click();
    await expect(this.page.getByRole('button', { name: /sign and close/i })).toBeEnabled();
    await this.page.getByRole('button', { name: /sign and close/i }).click(), delay(3000);
  }

  async viewTestResults() {
    await this.searchPatient(`${patientName.firstName + ' ' + patientName.givenName}`);
    await expect(this.page.getByRole('link', { name: /results/i })).toBeVisible();
    await this.page.getByRole('link', { name: /results/i }).click();
  }

  async navigateToDrugOrderForm() {
    await this.page.getByLabel(/order basket/i).click(), delay(2000);
    await expect(this.page.locator('text=Drug orders').locator('xpath=../..').locator('button:has-text("Add")')).toBeVisible();
    await this.page.locator('text=Drug orders').locator('xpath=../..').locator('button:has-text("Add")').click();
  }

  async fillDrugOrderForm(medicationName: string) {
    // A drug can have multiple backend order templates, each rendered as its
    // own result tile. This helper overwrites every clinically relevant field,
    // so select the first tile for the exact requested drug deterministically.
    const drugResult = this.page.getByRole('listitem').filter({ hasText: medicationName }).first();
    await expect(drugResult).toBeVisible();
    await drugResult.getByRole('button', { name: /order form/i }).click();
    await this.page.getByPlaceholder('Dose').fill('4');
    await this.page.getByRole('combobox', { name: /route/i }).click(), delay(1500);
    await this.page.getByRole('option', { name: 'Oral', exact: true }).click(), delay(1500);
    await this.page.getByRole('combobox', { name: /frequency/i }).click(), delay(1500);
    await this.page.getByRole('option', { name: 'Twice daily', exact: true }).click(), delay(1500);
    await this.page.getByPlaceholder(/additional dosing instructions/i).fill('Take after meal');
    await this.page.getByLabel('Duration', { exact: true }).fill('5');
    await this.page.getByLabel(/quantity to dispense/i).fill('12');
    await this.page.getByLabel(/prescription refills/i).fill('3');
    await this.page.locator('#indication').fill('Hypertension');
  }

  async saveDrugOrder() {
    await this.page.getByRole('button', { name: /save order/i }).click();
    await expect(this.page.getByRole('button', { name: /sign and close/i })).toBeVisible();
    await this.page.getByRole('button', { name: /sign and close/i }).click(), delay(3000);
  }

  async createDrugOrderWithFreeTextDosage() {
    const medicationName = 'Acetaminophen 325 mg';
    await this.navigateToDrugOrderForm();
    await this.page.getByRole('searchbox').fill(medicationName);
    const drugResult = this.page.getByRole('listitem').filter({ hasText: medicationName }).first();
    await expect(drugResult).toBeVisible();
    await drugResult.getByRole('button', { name: 'Order form' }).click();
    const freeTextDosageToggle = this.page.getByRole('switch', { name: /free text dosage/i });
    await this.page.locator('label[for="freeTextDosageToggle"]').click();
    await expect(freeTextDosageToggle).toBeChecked();
    await this.page.getByPlaceholder('Free text dosage').fill('2 Tablets - Every after eight hours - To be taken after a meal.');
    await this.page.getByLabel('Duration', { exact: true }).fill('3');
    await this.page.getByLabel('Quantity to dispense').fill('18');
    await this.page.getByLabel('Prescription refills').fill('2');
    await this.page.locator('#indication').fill('Hypertension');
    await this.page.getByRole('button', { name: /save order/i }).focus();
    await expect(this.page.getByText(/save order/i)).toBeVisible();
    await this.page.getByRole('button', { name: /save order/i }).click();
    await this.page.getByRole('button', { name: /sign and close/i }).focus();
    await expect(this.page.getByText(/sign and close/i)).toBeVisible();
    await this.page.getByRole('button', { name: /sign and close/i }).click(), delay(5000);
  }

  async modifyDrugOrderDescription(medicationName: string) {
    await this.page.getByRole('link', { name: 'Medications', exact: true }).click();
    const medicationRow = this.page
      .getByRole('row')
      .filter({ hasText: medicationName, hasNotText: /discontinued/i })
      .filter({ has: this.page.getByRole('button', { name: /options|actions menu/i }) });
    await expect(medicationRow).toHaveCount(1);
    await medicationRow.getByRole('button', { name: /options|actions menu/i }).click();
    await this.page.getByRole('menuitem', { name: /modify/i, exact: true }).click();
    await this.page.getByPlaceholder('Dose').fill('8');
    await this.page.getByRole('combobox', { name: 'Frequency' }).clear(), delay(1000);
    await this.page.getByRole('option', { name: 'Thrice daily', exact: true }).click();
    await this.page.getByLabel('Duration', { exact: true }).fill('6');
    await this.page.getByLabel(/quantity to dispense/i).fill('8');
    await this.page.getByRole('button', { name: /save order/i }).click();
    const signAndClose = this.page.getByRole('button', { name: /sign and close/i });
    if (await signAndClose.isVisible({ timeout: 3000 }).catch(() => false)) {
      await signAndClose.click();
    }
    await expect(this.page.getByText('Order updated', { exact: true })).toBeVisible(), delay(3000);
  }

  async discontinueDrugOrder(medicationName: string) {
    const orderBasket = this.page.locator('[data-extension-slot-name="order-basket-slot"]');
    await this.page.getByRole('link', { name: 'Medications', exact: true }).click();
    const medicationRow = this.page
      .getByRole('row')
      .filter({ hasText: medicationName, hasNotText: /discontinued/i })
      .filter({ has: this.page.getByRole('button', { name: /options|actions menu/i }) });
    await expect(medicationRow).toHaveCount(1);
    await medicationRow.getByRole('button', { name: /options|actions menu/i }).click();
    await this.page.getByRole('menuitem', { name: /discontinue/i }).click();
    await expect(orderBasket.getByText(/discontinue/i)).toBeVisible();
    await this.page.getByRole('button', { name: /sign and close/i }).click();
    await expect(this.page.getByText(/discontinued/i).filter({ hasText: medicationName })).toBeVisible();
  }

  async updatePatientDetails() {
    await this.page.getByRole('button', { name: /actions/i, exact: true }).click();
    await this.page.getByRole('menuitem', { name: /edit patient details/i }).click(), delay(4000);
    await expect(this.page.locator('#givenName')).toBeVisible();
    await this.page.locator('#givenName').fill(`${patientName.updatedFirstName}`), delay(2000);
    await this.page.locator('label').filter({ hasText: /female/i }).locator('span').first().click();
    await this.page.getByRole('spinbutton', { name: 'day, Date of birth' }).fill('18');
    await this.page.getByRole('spinbutton', { name: 'month, Date of birth' }).fill('08');
    await this.page.getByRole('spinbutton', { name: 'year, Date of birth' }).fill('2003');
    await this.page.getByRole('button', { name: /update patient/i }).click();
    await expect(this.page.getByText(/patient details updated/i)).toBeVisible();
    patientName.firstName = `${patientName.updatedFirstName}`;
    patientFullName = patientName.firstName + ' ' + patientName.givenName;
    delay(5000);
  }

  async addRole() {
    await this.page.getByRole('link', { name: /add role/i }).click();
    await this.page.locator('#role').fill(`${openmrsRoleName.roleName}`);
    await this.page.locator('textarea[name="description"]').fill('OpenMRS role for e2e test');
    await this.page.getByLabel('Application: Edits Existing Encounters').check();
    await this.page.getByLabel('Application: Enters Vitals').check();
    await this.page.getByLabel('Application: Records Allergies').check();
    await this.page.getByLabel('Application: Uses Patient Summary').check();
    await this.page.getByLabel('Organizational: Registration Clerk').check();
    await this.page.getByRole('button', { name: /save role/i }).click();
    await expect(this.page.getByText(/role saved/i)).toBeVisible(), delay(160000);
  }

  async updateRole() {
    await this.page.getByRole('link', { name: `${openmrsRoleName.roleName}` }).click();
    await this.page.locator('textarea[name="description"]').fill('Updated role description');
    await this.page.getByLabel('Application: Registers Patients').check();
    await this.page.getByLabel('Application: Writes Clinical Notes').check();
    await this.page.getByRole('button', { name: /save role/i }).click();
    await expect(this.page.getByText(/role saved/i)).toBeVisible(), delay(180000);
  }

  async unlinkInheritedRoles() {
    await this.page.getByRole('link', { name: `${openmrsRoleName.roleName}` }).click();
    await this.page.getByLabel('Application: Edits Existing Encounters').uncheck();
    await this.page.getByLabel('Application: Enters Vitals').uncheck();
    await this.page.getByLabel('Application: Records Allergies').uncheck();
    await this.page.getByLabel('Application: Uses Patient Summary').uncheck();
    await this.page.getByLabel('Organizational: Registration Clerk').uncheck();
    await this.page.getByRole('button', { name: /save role/i }).click();
    await expect(this.page.getByText(/role saved/i)).toBeVisible(), delay(2000);
  }

  async unlinkUpdatedInheritedRoles() {
    await this.page.getByRole('link', { name: `${openmrsRoleName.roleName}` }).click();
    await this.page.getByLabel('Application: Edits Existing Encounters').uncheck();
    await this.page.getByLabel('Application: Enters Vitals').uncheck();
    await this.page.getByLabel('Application: Records Allergies').uncheck();
    await this.page.getByLabel('Application: Registers Patients').uncheck();
    await this.page.getByLabel('Application: Writes Clinical Notes').uncheck();
    await this.page.getByLabel('Application: Uses Patient Summary').uncheck();
    await this.page.getByLabel('Organizational: Registration Clerk').uncheck();
    await this.page.getByRole('button', { name: /save role/i }).click();
    await expect(this.page.getByText(/role saved/i)).toBeVisible();
  }

  async deleteRole() {
    await this.page.goto(`${O3_URL}/openmrs/admin/users/role.list`);
    await this.unlinkInheritedRoles();
    await this.page.getByRole('row', { name: `${openmrsRoleName.roleName}` }).getByRole('checkbox').check();
    await this.page.getByRole('button', { name: 'Delete Selected Roles' }).click();
    await expect(this.page.getByText(`${openmrsRoleName.roleName} deleted`)).toBeVisible();
    await this.page.getByRole('link', { name: /log out/i }).click();
  }

  async searchUser() {
    await this.page.goto(`${O3_URL}/openmrs/admin/users/users.list`);
    await this.page.getByRole('textbox').fill(`${user.userName}`);
    await this.page.getByRole('button', { name: 'Search' }).click();
    await this.page.getByRole('link', { name: `${user.userName}`, exact: true }).click();
  }

  async navigateToRoles() {
  await this.page.goto(`${O3_URL}/openmrs/admin/users/role.list`);
  }

  async logout() {
    await this.page.goto(`${O3_URL}/openmrs`);
    await expect(this.page.getByRole('link', { name: /log out/i })).toBeVisible();
    await this.page.getByRole('link', { name: /log out/i }).click(), delay(4000);
    const facadeUrl = process.env.O3_FACADE_URL;
    if (facadeUrl) {
      await expect(this.page).toHaveURL(`${facadeUrl}/login`);
      await expect(this.page.getByRole('heading', { name: 'Welcome to SEKMET' })).toBeVisible();
    } else {
      await expect(this.page.locator('#username')).toBeVisible();
    }
  }
}
