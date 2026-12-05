import { expect } from '@playwright/test';
import { O3_URL, ORTHANC_URL, test } from '../utils/configs/globalSetup';
import { OpenMRS, patientName } from '../utils/functions/openmrs';
import { Orthanc } from '../utils/functions/orthanc';

let openmrs: OpenMRS;
let orthanc: Orthanc;

test.beforeEach(async ({ page }) => {
  openmrs = new OpenMRS(page);
  orthanc = new Orthanc(page);
  await openmrs.login();
});

test('Uploading a DICOM study in Orthanc creates the corresponding radiology image for the OpenMRS patient.', async ({ page }) => {
  // setup
  await openmrs.createPatient();
  await openmrs.startPatientVisit();
  await openmrs.navigateToAttachments();
  await expect(page.getByText(/there are no attachments to display for this patient/i)).toBeVisible();
  const patientIdentifier = await openmrs.getOpenMrsIdentifier();
  const imagingOrder = await openmrs.createInternalImagingOrder();

  // replay
  await orthanc.open();
  await expect(page.locator('#lookup').getByText('Orthanc server')).toBeVisible();
  const worklist = await orthanc.readWorklist(imagingOrder.uuid);
  expect(worklist.AccessionNumber).toBe(imagingOrder.orderNumber);
  expect(worklist.PatientID).toBe(patientIdentifier);
  await page.goto(`${ORTHANC_URL}/ui/app/index.html`);
  await orthanc.uploadAttachments();
  await expect(page.locator('text=VIX - Extrémités')).toBeVisible();
  await expect(page.locator('text=Uploaded studies')).toBeVisible();
  await orthanc.navigateToImageStudyForm();
  await orthanc.setExactStudyCorrelation(
    worklist.AccessionNumber,
    worklist.PatientID,
    worklist.StudyInstanceUID,
  );
  await orthanc.clickOnModifyButton();

  // verify
  await page.goto(`${O3_URL}`);
  await openmrs.searchPatient(`${patientName.firstName + ' ' + patientName.givenName}`);
  await openmrs.navigateToAttachments();
  await expect.poll(async () => {
    await page.reload({ waitUntil: 'domcontentloaded' });
    return page.getByText(/radiology-image/i).count();
  }, {
    message: 'the intended Orthanc EIP did not create the OpenMRS attachment',
    timeout: 120_000,
    intervals: [2_000, 5_000, 10_000],
  }).toBeGreaterThan(0);
  await expect(page.getByText(/radiology-image/i)).toBeVisible();
  await expect.poll(async () =>
    (await openmrs.readExactImagingAttachment(imagingOrder.uuid, worklist.StudyInstanceUID)).length,
  {
    message: 'the attachment did not retain the exact imaging order and StudyInstanceUID',
    timeout: 120_000,
    intervals: [2_000, 5_000, 10_000],
  }).toBe(1);
  await orthanc.expectWorklistAbsent(imagingOrder.uuid);
  await page.getByLabel(/table view/i).click();
  const radiologyAttachment = page.getByRole('button', { name: /radiology-image\.png/i });
  await expect(radiologyAttachment).toBeVisible();
  await radiologyAttachment.click();
  await expect(page.locator(`a[href$="/stone-webviewer/index.html?study=${worklist.StudyInstanceUID}"]`)).toBeVisible();

  // complete the native clinical lifecycle for the exact acquired request
  const attachments = await openmrs.readExactImagingAttachment(imagingOrder.uuid, worklist.StudyInstanceUID);
  expect(attachments).toHaveLength(1);
  const attachmentUuid = attachments[0]?.uuid;
  expect(attachmentUuid, 'the acquired imaging attachment has no native Obs UUID').toBeTruthy();
  const narrative = `No acute osseous abnormality (${imagingOrder.orderNumber})`;

  await openmrs.navigateToLabOrders();
  const orderRow = page.getByRole('row').filter({
    has: page.getByRole('cell', { name: imagingOrder.orderNumber, exact: true }),
  });
  await expect(orderRow).toBeVisible();
  await orderRow.getByRole('button', { name: /actions menu|options/i }).click();
  await page.getByRole('menuitem', { name: /add imaging report/i }).click();
  await page.getByLabel(/imaging report/i).fill(narrative);
  await page.getByRole('button', { name: /save draft/i }).click();
  await expect(page.getByText(/draft saved/i)).toBeVisible();
  await expect(page.getByRole('button', { name: /finalize report/i })).toBeEnabled();
  await page.getByRole('button', { name: /finalize report/i }).click();
  await expect(page.getByText(/imaging report finalized/i)).toBeVisible();

  await page.getByRole('button', { name: /record performed procedure/i }).click();
  await expect(page.getByText(/imaging procedure is locked to the selected order/i)).toBeVisible();
  await page.getByPlaceholder(/search body sites/i).fill('eye');
  await page.getByRole('option', { name: 'Eye', exact: true }).click();
  const performer = page.getByRole('combobox', { name: /performer/i });
  await performer.click();
  await page.getByRole('option').first().click();

  const today = new Date();
  const fillDateTime = async (groupName: RegExp, time: string) => {
    const group = page.getByRole('group', { name: groupName });
    const date = group.getByLabel(/^date$/i);
    await date.getByRole('spinbutton', { name: /day/i }).fill(String(today.getDate()).padStart(2, '0'));
    await date.getByRole('spinbutton', { name: /month/i }).fill(String(today.getMonth() + 1).padStart(2, '0'));
    await date.getByRole('spinbutton', { name: /year/i }).fill(String(today.getFullYear()));
    await group.getByLabel(/^time$/i).fill(time);
    await group.getByLabel(/am\/pm/i).selectOption('AM');
  };
  await fillDateTime(/start date and time/i, '09:00');
  await fillDateTime(/end date and time/i, '09:30');
  await page.getByRole('button', { name: /save & close/i }).click();
  await expect(page.getByText(/procedure saved/i)).toBeVisible();

  await openmrs.navigateToLabOrders();
  const completedOrderRow = page.getByRole('row').filter({
    has: page.getByRole('cell', { name: imagingOrder.orderNumber, exact: true }),
  });
  await completedOrderRow.getByRole('button', { name: /expand/i }).click();
  await page.getByRole('button', { name: /acknowledge clinical result/i }).click();
  await expect(page.getByText(/clinical result acknowledged/i)).toBeVisible();
  await openmrs.expectExactImagingClinicalState(imagingOrder, attachmentUuid as string, narrative);
});

test.afterEach(async () => {
  await orthanc.removeAttachments();
});
