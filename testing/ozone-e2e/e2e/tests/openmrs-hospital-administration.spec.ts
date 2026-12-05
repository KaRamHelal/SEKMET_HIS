import { expect, test, type Page } from '@playwright/test';

// Diagnostic companion of testing/ozone-e2e/matrices/o3-hospital-administration-release-acceptance.md.
// Direct Chrome DevTools verification owns the verdict; this spec repeats the parts of HADM-01, -02, -05, -07, -08,
// -10, -13 and -14 that regressed in live runs: admin links, ward creation with the required Arabic
// location name, the metadata mapping lifecycle, flag priority/tag saves by the hospital
// administrator, scripted flags staying technical, a chart flag switched off and on again, the
// appointment Clinics & schedules workspace fitting its panel (HIS-0020 D228, HIS-0027 D5), and a
// clinic listing only its services and retiring together with its walk-in queue (HIS-0027).
// Every object it creates carries a unique marker and is cleaned up.

const facadeUrl = process.env.O3_FACADE_URL ?? 'https://sekmet.example.org';
const o3Url = new URL(process.env.O3_URL_DEV ?? 'https://sekmet-clinical.example.org');
const hospitalAdmin = {
  username: process.env.SEKMET_HOSPITAL_ADMIN_USERNAME ?? '',
  password: process.env.SEKMET_HOSPITAL_ADMIN_PASSWORD ?? '',
};
const technical = { username: process.env.SEKMET_TEST_USERNAME ?? '', password: process.env.SEKMET_TEST_PASSWORD ?? '' };
const marker = `HADM-e2e-${Date.now()}`;

// Every test creates and removes its own marked objects, so one failure must not hide the others.
test.describe.configure({ mode: 'default' });

async function signIn(page: Page, { username, password } = hospitalAdmin) {
  expect(username).not.toBe('');
  expect(password).not.toBe('');
  await page.goto(facadeUrl, { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'Sign in securely' }).click();
  // Keycloak can pre-fill the username after the form renders; fill the loaded form and read it back.
  await page.waitForLoadState('load');
  await page.locator('#username').fill(username);
  await page.locator('#password').fill(password);
  await expect(page.locator('#username')).toHaveValue(username);
  await page.getByRole('button', { name: /sign in/i }).click();
  await expect(page).toHaveURL(`${facadeUrl}/apps`);
  await page.getByRole('link', { name: /^SEKMET Clinical/ }).click();
  await expect.poll(() => new URL(page.url()).hostname).toBe(o3Url.hostname);
  // O3 lands on "/" first and redirects; decide only once it reaches the picker or home.
  await expect.poll(() => new URL(page.url()).pathname).toMatch(/^\/(?:login\/location|home)(?:\/.*)?$/);
  if (new URL(page.url()).pathname === '/login/location') {
    const location = page.getByRole('radio').first();
    const id = await location.getAttribute('id');
    await page.locator(`label[for="${id}"]`).click();
    await page.getByRole('button', { name: /confirm/i }).click();
  }
  await expect.poll(() => new URL(page.url()).pathname).toMatch(/^\/home(?:\/.*)?$/);
}

test('HADM-01 System Administration cards stay on the SEKMET host', async ({ page }) => {
  await signIn(page);
  await page.goto(`${o3Url.origin}/system-administration`, { waitUntil: 'domcontentloaded' });
  for (const name of [/Metadata mapping/, /Manage flags/, /Manage beds/, /Open Concept Lab/]) {
    const card = page.getByRole('link', { name }).first();
    await expect(card).toBeVisible();
    const href = (await card.getAttribute('href')) ?? '';
    // a protocol-relative "//x" link sends the browser to another host
    expect(href.startsWith('/') && !href.startsWith('//'), `${name} href ${href}`).toBeTruthy();
  }
});

test('HADM-02 a ward needs its Arabic name and keeps its bed layout', async ({ page }) => {
  await signIn(page);
  await page.goto(`${o3Url.origin}/bed-management/wards`, { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Add ward' }).first().click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Ward name').fill(`Ward ${marker}`);
  const save = dialog.getByRole('button', { name: 'Save' });
  await expect(save).toBeDisabled();
  await dialog.getByLabel('Arabic location name').fill(`جناح ${marker}`);
  await dialog.getByLabel('Rows').fill('2');
  await dialog.getByLabel('Columns').fill('3');
  await save.click();
  const row = page.getByRole('row', { name: new RegExp(`Ward ${marker}`) });
  await expect(row).toContainText('2 rows × 3 columns');

  await row.getByRole('button', { name: 'Retire ward' }).click();
  await page.getByRole('dialog').getByLabel('Reason for retiring the ward').fill(marker);
  await page.getByRole('dialog').getByRole('button', { name: 'Retire ward' }).click();
  await expect(page.getByRole('row', { name: new RegExp(`Ward ${marker}`) })).toHaveCount(0);
});

test('HADM-05 a metadata source and mapping can be created, shown by name and retired', async ({ page }) => {
  await signIn(page);
  await page.goto(`${o3Url.origin}/system-administration/metadata-mapping`, { waitUntil: 'domcontentloaded' });

  await page.getByRole('tab', { name: 'Sources' }).click();
  await page.getByRole('button', { name: 'Add source' }).click();
  await page.getByRole('dialog').getByLabel('Name').fill(`Source ${marker}`);
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('row', { name: new RegExp(`Source ${marker}`) })).toBeVisible();

  await page.getByRole('tab', { name: 'Mappings' }).click();
  await page.getByRole('button', { name: 'Add mapping' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Source' }).click();
  await page.getByRole('option', { name: `Source ${marker}` }).click();
  await dialog.getByLabel('Code').fill(`location.${marker}`);
  await dialog.getByRole('combobox', { name: 'Type' }).click();
  await page.getByRole('option', { name: 'Location', exact: true }).click();
  await dialog.getByRole('combobox', { name: 'Mapped to' }).click();
  const target = page.getByRole('option').first();
  const targetName = (await target.textContent())?.trim() ?? '';
  await target.click();
  await dialog.getByRole('button', { name: 'Save' }).click();

  await page.getByRole('searchbox').fill(marker);
  const mappingRow = page.getByRole('row', { name: new RegExp(`location\\.${marker}`) });
  await expect(mappingRow).toContainText(targetName);
  await mappingRow.getByRole('button', { name: 'Retire mapping' }).click();
  await page.getByRole('dialog').getByLabel('Reason for retiring').fill(marker);
  await page.getByRole('dialog').getByRole('button', { name: 'Retire' }).click();
  await expect(mappingRow).toHaveCount(0);

  await page.getByRole('tab', { name: 'Sources' }).click();
  const sourceRow = page.getByRole('row', { name: new RegExp(`Source ${marker}`) });
  await sourceRow.getByRole('button', { name: 'Retire source' }).click();
  await page.getByRole('dialog').getByLabel('Reason for retiring').fill(marker);
  await page.getByRole('dialog').getByRole('button', { name: 'Retire' }).click();
  await expect(sourceRow).toHaveCount(0);
});

test('HADM-07 the hospital administrator saves flag priorities and tags', async ({ page }) => {
  await signIn(page);
  await page.goto(`${o3Url.origin}/patient-flags-admin`, { waitUntil: 'domcontentloaded' });

  await page.getByRole('tab', { name: 'Priorities' }).click();
  await page.getByRole('button', { name: 'Add priority' }).click();
  await page.getByRole('dialog').getByLabel('Name').fill(`Priority ${marker}`);
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click();
  const priorityRow = page.getByRole('row', { name: new RegExp(`Priority ${marker}`) });
  await expect(priorityRow).toBeVisible();

  await page.getByRole('tab', { name: 'Tags' }).click();
  await page.getByRole('button', { name: 'Add tag' }).click();
  await page.getByRole('dialog').getByLabel('Name').fill(`Tag ${marker}`);
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click();
  const tagRow = page.getByRole('row', { name: new RegExp(`Tag ${marker}`) });
  await expect(tagRow).toBeVisible();

  await tagRow.getByRole('button', { name: 'Delete tag' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(tagRow).toHaveCount(0);
  await page.getByRole('tab', { name: 'Priorities' }).click();
  await priorityRow.getByRole('button', { name: 'Delete priority' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(priorityRow).toHaveCount(0);
});

test('HADM-08 and HADM-10 a patient flag switched off on the chart can be switched back on', async ({ browser }) => {
  // The technical profile creates an SQL flag that matches exactly one patient, as HADM-10 allows it to.
  const techPage = await (await browser.newContext()).newPage();
  await signIn(techPage, technical);
  await techPage.goto(`${o3Url.origin}/patient-flags-admin`, { waitUntil: 'domcontentloaded' });
  await techPage.getByRole('button', { name: 'Add flag' }).click();
  const form = techPage.getByRole('dialog');
  await form.getByLabel('Flag', { exact: true }).fill(`Flag ${marker}`);
  await form.getByLabel('Message shown on the chart').fill(`Message ${marker}`);
  await form.getByText('SQL', { exact: true }).click();
  await form.getByLabel('Criteria').fill('select min(patient_id) from patient where voided = 0');
  await form.getByRole('button', { name: 'Save' }).click();
  const flagRow = techPage.getByRole('row', { name: new RegExp(`Flag ${marker}`) });
  await expect(flagRow).toBeVisible();

  // The hospital administrator sees the scripted flag but cannot change it.
  const adminPage = await (await browser.newContext()).newPage();
  await signIn(adminPage);
  await adminPage.goto(`${o3Url.origin}/patient-flags-admin`, { waitUntil: 'domcontentloaded' });
  const adminRow = adminPage.getByRole('row', { name: new RegExp(`Flag ${marker}`) });
  await expect(adminRow.getByRole('button', { name: 'Flagged patients' })).toBeVisible();
  for (const action of ['Edit flag', 'Re-evaluate', 'Delete flag']) {
    await expect(adminRow.getByRole('button', { name: action })).toHaveCount(0);
  }

  // On the matching patient's chart the flag is switched off and back on through Edit flags.
  await adminRow.getByRole('button', { name: 'Flagged patients' }).click();
  await adminPage.getByRole('dialog').getByRole('link').first().click();
  await expect(adminPage.getByText(`Message ${marker}`)).toBeVisible();
  for (const shown of [false, true]) {
    await adminPage.getByRole('button', { name: 'Edit flags' }).click();
    const tile = adminPage.locator('div', { hasText: `Message ${marker}` }).filter({ has: adminPage.getByRole('switch') }).last();
    await tile.getByRole('switch').click();
    await adminPage.getByRole('button', { name: 'Save & close' }).click();
    await adminPage.reload({ waitUntil: 'domcontentloaded' });
    await expect(adminPage.getByText(`Message ${marker}`)).toHaveCount(shown ? 1 : 0);
  }

  await techPage.reload({ waitUntil: 'domcontentloaded' });
  await techPage.getByRole('row', { name: new RegExp(`Flag ${marker}`) }).getByRole('button', { name: 'Delete flag' }).click();
  await techPage.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(techPage.getByRole('row', { name: new RegExp(`Flag ${marker}`) })).toHaveCount(0);
});

test('HADM-13 the Clinics & schedules workspace shows a whole weekly row inside its panel', async ({ page }) => {
  await signIn(page);
  await page.goto(`${o3Url.origin}/home/appointments`, { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Clinics & schedules' }).click();
  await page.getByRole('combobox', { name: 'Service' }).fill('General Medicine');
  await page.getByRole('option', { name: /General Medicine/ }).first().click();
  const addDay = page.getByRole('button', { name: 'Add day' });
  await addDay.click();
  // Read-only: the row is discarded, never saved.
  const panel = page.locator('form').filter({ has: addDay });
  const panelBox = await panel.boundingBox();
  for (const control of [
    panel.getByRole('combobox', { name: 'Provider' }).last(),
    panel.getByRole('button', { name: 'Remove' }).last(),
  ]) {
    const box = await control.boundingBox();
    expect(box && panelBox && box.x >= panelBox.x && box.x + box.width <= panelBox.x + panelBox.width).toBeTruthy();
  }
  await page.getByRole('button', { name: 'Discard' }).last().click();
});

test('HADM-14 a clinic lists only its services and an added clinic retires with its queue', async ({ page }) => {
  await signIn(page);
  await page.goto(`${o3Url.origin}/home/appointments`, { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Clinics & schedules' }).click();
  const clinic = page.getByRole('combobox', { name: 'Clinic' }).last();
  await clinic.fill('Cardiology');
  await page.getByRole('option', { name: 'Cardiology Clinic' }).click();
  await page.getByRole('combobox', { name: 'Service' }).last().click();
  await expect(page.getByRole('option')).toHaveText(['Cardiology Consultation']);
  await page.keyboard.press('Escape');

  await page.getByRole('button', { name: 'Add clinic' }).click();
  await page.getByLabel('Clinic name (English)').fill(`${marker} Clinic`);
  await page.getByLabel('Clinic name (Arabic)').fill(`عيادة ${marker}`);
  await page.getByRole('combobox', { name: 'Consultation charged at check-in' }).click();
  await page.getByRole('option', { name: 'Cardiology Consultation' }).click();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(clinic).toHaveValue(`${marker} Clinic`);
  await expect(page.getByText('This clinic has no services yet. Add one to take bookings.')).toBeVisible();

  await page.getByRole('button', { name: 'Edit clinic' }).click();
  await page.getByRole('button', { name: 'Retire clinic' }).click();
  await expect(clinic).toHaveValue('');
  await clinic.fill(marker);
  await expect(page.getByRole('option', { name: `${marker} Clinic` })).toHaveCount(0);
  await page.getByRole('button', { name: 'Discard' }).last().click();

  // The clinic's walk-in queue is retired with it.
  await page.goto(`${o3Url.origin}/home/service-queues/admin`, { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('heading', { name: 'Queues' })).toBeVisible();
  await expect(page.getByText(`${marker} Clinic`)).toHaveCount(0);
});
