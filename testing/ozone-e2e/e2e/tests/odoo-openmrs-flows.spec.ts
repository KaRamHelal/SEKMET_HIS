import { test, expect } from '@playwright/test';
import { OpenMRS, patientName } from '../utils/functions/openmrs';
import { Odoo } from '../utils/functions/odoo';
import { Keycloak } from '../utils/functions/keycloak';

let odoo: Odoo
let openmrs: OpenMRS;
let keycloak: Keycloak;
let browserContext;
let page;
const useExistingUser = process.env.SRX_E2E_EXISTING_USER === 'true';
const externalRequests: string[] = [];
const pageErrors: string[] = [];
const consoleErrors: string[] = [];
const failedResponses: string[] = [];
let patientCreated = false;
let ephemeralUserCreated = false;

async function openOdooSalesForPatient() {
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
}

async function openOdooQuotationForPatient() {
  await openOdooSalesForPatient();
  await odoo.openFirstQuotation();
}

async function waitForOdooState(
  message: string,
  refreshState: () => Promise<void>,
  stateIsCurrent: () => Promise<boolean>,
) {
  await expect.poll(async () => {
    await refreshState();
    return stateIsCurrent();
  }, {
    message,
    timeout: 120_000,
    intervals: [2_000, 5_000, 10_000],
  }).toBe(true);
}

// These tests are one cumulative customer journey over a single disposable
// patient. A worker restart must not silently repeat setup and then execute a
// later step without the state produced by its predecessors.
test.describe.configure({ mode: 'serial' });

test.beforeAll(async ({ browser }, testInfo) => {
  testInfo.setTimeout(360_000);
  browserContext = await browser.newContext();
  page = await browserContext.newPage();
  openmrs = new OpenMRS(page);
  keycloak = new Keycloak(page);
  odoo = new Odoo(page);

  page.on('request', request => {
    const url = new URL(request.url());
    if ((url.protocol === 'http:' || url.protocol === 'https:') && !url.hostname.endsWith('.example.org')) {
      externalRequests.push(request.url());
    }
  });
  page.on('pageerror', error => pageErrors.push(error.message));
  page.on('console', message => {
    if (message.type() === 'error') consoleErrors.push(message.text());
  });
  page.on('response', response => {
    if (response.status() >= 400) failedResponses.push(`${response.status()} ${response.url()}`);
  });

  if (useExistingUser) {
    await openmrs.login();
  } else {
    await keycloak.open();
    await keycloak.createUser();
    ephemeralUserCreated = true;
    await openmrs.open();
  }
  await openmrs.createPatient();
  patientCreated = true;
  await openmrs.startPatientVisit();
});

test('Ordering a lab test for an OpenMRS patient creates the corresponding Odoo customer with a filled quotation.', async ({}) => {
  // setup
  await openmrs.searchPatient(`${patientName.givenName}`);
  
  // replay
  await openmrs.navigateToLabOrderForm();
  await page.getByRole('searchbox').fill('Blood urea nitrogen');
  await openmrs.saveLabOrder('Blood urea nitrogen');

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  const quotationTotal = page.locator('tr.o_data_row:nth-child(1) td:nth-child(7) span');
  await waitForOdooState('the BUN order did not create the expected Odoo quotation', openOdooSalesForPatient, async () =>
    (await quotationTotal.allTextContents()).some(text => /313\.50\s*LE/.test(text))
  );
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.firstName + ' ' + patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
  await expect(quotationTotal).toHaveText(/313\.50\s*LE/);
});

test('Ordering a drug for an OpenMRS patient creates the corresponding Odoo customer with a filled quotation.', async ({}) => {
  // setup
  await openmrs.searchPatient(`${patientName.givenName}`);

  // replay
  await openmrs.navigateToDrugOrderForm();
  await page.getByRole('searchbox').fill('Aspirin 325mg');
  await openmrs.fillDrugOrderForm('Aspirin 325mg');
  await openmrs.saveDrugOrder();

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.firstName + ' ' + patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
  await odoo.openFirstQuotation();
  const aspirinSubtotal = page.locator('tr', { has: page.locator('td', { hasText: 'Aspirin 325mg' }),}).locator('td[name="price_subtotal"]');
  await waitForOdooState('the Aspirin order did not update the existing Odoo quotation', openOdooQuotationForPatient, async () =>
    (await aspirinSubtotal.allTextContents()).some(text => /1,488\.00\s*LE/.test(text))
  );
  await expect(aspirinSubtotal).toHaveText(/1,488\.00\s*LE/);
});

test('Editing an OpenMRS patient name updates the corresponding Odoo customer in place.', async ({}) => {
  // setup
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.firstName + ' ' + patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');

  // replay
  await openmrs.goToHomePage();
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.updatePatientDetails();

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  const updatedCustomer = page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)');
  await waitForOdooState('the OpenMRS patient-name update did not reach the existing Odoo customer', openOdooSalesForPatient, async () =>
    (await updatedCustomer.allTextContents()).some(text => text.trim() === `${patientName.updatedFirstName} ${patientName.givenName}`)
  );
  await expect(updatedCustomer).toHaveText(`${patientName.updatedFirstName}` + ' ' + `${patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
});

test('Revising details of a synced OpenMRS drug order modifies the corresponding Odoo quotation line.', async ({}) => {
  // setup
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await odoo.openFirstQuotation();
  const drugOrderItem = page.getByText(/^Aspirin 325mg \|/);
  await expect(drugOrderItem).toContainText('4.0 Tablet');
  await expect(drugOrderItem).toContainText('Twice daily - 5 day');
  await expect(page.locator('[name="amount_total"]')).toHaveText(/2,009\.82\s*LE/);

  // replay
  await openmrs.goToHomePage();
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.modifyDrugOrderDescription('Aspirin 325mg');

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await odoo.openFirstQuotation();
  await waitForOdooState('the revised OpenMRS drug order did not update the existing Odoo line', openOdooQuotationForPatient, async () => {
    const descriptions = (await drugOrderItem.allTextContents()).join(' ');
    const totals = (await page.locator('[name="amount_total"]').allTextContents()).join(' ');
    return descriptions.includes('8.0 Tablet')
      && descriptions.includes('Thrice daily - 6 day')
      && /1,444\.38\s*LE/.test(totals);
  });
  await expect(drugOrderItem).toContainText('8.0 Tablet');
  await expect(drugOrderItem).toContainText('Thrice daily - 6 day');
  await expect(page.locator('[name="amount_total"]')).toHaveText(/1,444\.38\s*LE/);
});

test('Discontinuing one synced OpenMRS lab order removes only that line from a multi-line quotation.', async ({}) => {
  // setup
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');

  // replay
  await openmrs.goToHomePage();
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.cancelLabOrder();
  await expect(page.getByText('Discontinued Blood urea nitrogen')).toBeVisible();

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
  await odoo.openFirstQuotation();
  await waitForOdooState('the discontinued BUN order did not leave only the Aspirin line in Odoo', openOdooQuotationForPatient, async () =>
    await page.getByText('Blood urea nitrogen', { exact: true }).count() === 0
      && await page.getByText(/^Aspirin 325mg \|/).count() > 0
  );
  await expect(page.getByText('Blood urea nitrogen', { exact: true })).not.toBeVisible();
  await expect(page.getByText(/^Aspirin 325mg \|/)).toBeVisible();
});

test('Discontinuing a synced OpenMRS drug order for an Odoo customer with a single quotation line removes the corresponding quotation.', async ({}) => {
  // setup
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
  await odoo.openFirstQuotation();
  await expect(page.getByText('Aspirin 325mg', { exact: true })).toBeVisible();

  // replay
  await odoo.open();
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.discontinueDrugOrder('Aspirin 325mg');

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  const quotationStatus = page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span');
  await waitForOdooState('the discontinued final drug order did not cancel the empty Odoo quotation', openOdooSalesForPatient, async () =>
    (await quotationStatus.allTextContents()).some(text => text.trim() === 'Cancelled')
  );
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await expect(quotationStatus).toHaveText('Cancelled');
  await odoo.openFirstQuotation();
  await expect(page.getByText('Aspirin 325mg', { exact: true })).not.toBeVisible();
});

test('Discontinuing a synced OpenMRS drug order for an Odoo customer with multiple quotation lines removes the corresponding quotation.', async ({}) => {
  // setup
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.navigateToLabOrderForm();
  await page.getByRole('searchbox').fill('Complete blood count');
  await openmrs.saveLabOrder('Complete blood count');
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.navigateToDrugOrderForm();
  await page.getByRole('searchbox').fill('Aspirin 81mg');
  await openmrs.fillDrugOrderForm('Aspirin 81mg');
  await openmrs.saveDrugOrder();
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await waitForOdooState('the replacement OpenMRS orders did not create a current Odoo quotation', openOdooSalesForPatient, async () =>
    (await page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span').allTextContents()).some(text => text.trim() === 'Quotation')
  );
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
  await odoo.openFirstQuotation();
  await waitForOdooState('the replacement Odoo quotation did not receive both OpenMRS order lines', openOdooQuotationForPatient, async () =>
    await page.getByText('Complete blood count', { exact: true }).count() > 0
      && await page.getByText('Aspirin 81mg', { exact: true }).count() > 0
  );
  await expect(page.getByText('Complete blood count', { exact: true })).toBeVisible();
  await expect(page.getByText('Aspirin 81mg', { exact: true })).toBeVisible();

  // replay
  await openmrs.goToHomePage();
  await openmrs.searchPatient(`${patientName.givenName}`);
  await openmrs.discontinueDrugOrder('Aspirin 81mg');

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await odoo.openFirstQuotation();
  await waitForOdooState('the discontinued Aspirin 81mg order did not preserve only the neighboring Odoo line', openOdooQuotationForPatient, async () =>
    await page.getByText('Complete blood count', { exact: true }).count() > 0
      && await page.getByText('Aspirin 81mg', { exact: true }).count() === 0
  );
  await expect(page.getByText('Complete blood count', { exact: true })).toBeVisible();
  await expect(page.getByText('Aspirin 81mg', { exact: true })).not.toBeVisible();
});

test('Ordering a drug with a free text medication dosage for an OpenMRS patient creates the corresponding Odoo customer with a filled quotation.', async ({}) => {
  // setup
  await openmrs.searchPatient(`${patientName.givenName}`);

  // replay
  await openmrs.createDrugOrderWithFreeTextDosage();

  // verify
  await odoo.open();
  await odoo.navigateToSales();
  await odoo.searchCustomer();
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(4)')).toContainText(`${patientName.givenName}`);
  await expect(page.locator('tr.o_data_row:nth-child(1) td:nth-child(8) span')).toHaveText('Quotation');
  await odoo.openFirstQuotation();
  const freeTextLine = page.getByText(/^Acetaminophen 325 mg \|/);
  const expectedFreeTextLine = 'Acetaminophen 325 mg | 18.0 Tablet | 3 day - 2 Tablets - Every after eight hours - To be taken after a meal. | Orderer: SEKMET Hospital Administrator';
  await waitForOdooState('the free-text OpenMRS drug order did not update the existing Odoo quotation', openOdooQuotationForPatient, async () =>
    (await freeTextLine.allTextContents()).some(text => text.trim() === expectedFreeTextLine)
  );
  await expect(freeTextLine).toHaveText(expectedFreeTextLine);
});

test('Hospital administration gets request-only Apps access without Odoo software administration', async ({}) => {
  await odoo.open();
  await page.locator('button[title="Home Menu"]').click();
  await expect(page.getByRole('menuitem', { name: /^Apps$/i })).toBeVisible();
  await expect(page.getByRole('menuitem', { name: /^Settings$/i })).not.toBeVisible();
  await page.getByRole('menuitem', { name: /^Apps$/i }).click();
  await expect(page.getByRole('button', { name: /^Request Access$/i }).first()).toBeVisible();
  await expect(
    page.locator(
      '[name="button_immediate_install"], [name="button_immediate_upgrade"], [name="button_uninstall_wizard"]'
    )
  ).toHaveCount(0);
});

test('Clinical and ERP browser surfaces emit no failed or external requests', async ({}) => {
  expect(externalRequests, `browser contacted external hosts:\n${externalRequests.join('\n')}`).toEqual([]);
  expect(pageErrors, `uncaught page errors:\n${pageErrors.join('\n')}`).toEqual([]);
  expect(consoleErrors, `browser console errors:\n${consoleErrors.join('\n')}`).toEqual([]);
  expect(failedResponses, `HTTP failures:\n${failedResponses.join('\n')}`).toEqual([]);
});

test.afterAll(async ({}) => {
  if (patientCreated) {
    await openmrs.deletePatient();
  }
  if (ephemeralUserCreated) {
    await keycloak.deleteUser();
  }
  if (browserContext) {
    await browserContext.close();
  }
});
