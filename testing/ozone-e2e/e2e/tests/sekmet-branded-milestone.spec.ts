import { expect, test, type Page } from '@playwright/test';

const clinicalUrl = process.env.O3_FACADE_URL ?? 'https://sekmet.example.org';
const authHost = new URL(
  process.env.KEYCLOAK_URL_DEV ?? 'https://sekmet-auth.example.org',
).hostname;
const o3Url = new URL(
  process.env.O3_URL_DEV ?? 'https://sekmet-clinical.example.org',
);
const o3Host = o3Url.hostname;
const odooHost = new URL(
  process.env.ODOO_URL_DEV ?? 'https://sekmet-erp.example.org',
).hostname;
const senaiteHost = new URL(
  process.env.SENAITE_URL_DEV ?? 'https://sekmet-lims.example.org',
).hostname;
const supersetHost = new URL(
  process.env.SUPERSET_URL_DEV ?? 'https://sekmet-analytics.example.org',
).hostname;
const orthancUrl = process.env.ORTHANC_URL_DEV
  ? new URL(process.env.ORTHANC_URL_DEV)
  : null;
// The launcher now shows only the applications a person's collections grant.
// This spec asserts every card because it runs as the maximum diagnostic
// profile, which holds every collection; a narrower persona would
// legitimately see fewer.
const username = process.env.SEKMET_TEST_USERNAME ?? '';
const password = process.env.SEKMET_TEST_PASSWORD ?? '';

async function selectVisibleRadioLabel(page: Page, name: string) {
  const radio = page.getByRole('radio', { name, exact: true });
  await expect(radio).toBeVisible();
  const id = await radio.getAttribute('id');
  if (!id) {
    throw new Error(`visible radio ${name} does not have a label target`);
  }
  await page.locator(`label[for="${id}"]`).click();
}

interface ClinicalHomeLabels {
  searchPatient: string;
  addPatient: string;
  myAccount: string;
  appMenu: string;
}

async function expectClinicalHomeReady(page: Page, labels: ClinicalHomeLabels) {
  await expect(
    page.getByRole('button', { name: labels.searchPatient, exact: true }),
  ).toBeEnabled({ timeout: 60_000 });
  await expect(
    page.getByRole('button', { name: labels.addPatient, exact: true }),
  ).toBeEnabled();
  await expect(
    page.getByRole('button', { name: labels.myAccount, exact: true }),
  ).toBeEnabled();
  await expect(
    page.getByRole('button', { name: labels.appMenu, exact: true }),
  ).toBeEnabled();
  await expect.poll(() => new URL(page.url()).pathname).toMatch(/^\/home(?:\/.*)?$/);
}

test('SEKMET facade signs in and opens every milestone workspace', async ({ page }) => {
  expect(username).not.toBe('');
  expect(password).not.toBe('');
  const externalRequests: string[] = [];
  const pageErrors: string[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if ((url.protocol === 'http:' || url.protocol === 'https:') && !url.hostname.endsWith('.example.org')) {
      externalRequests.push(request.url());
    }
  });
  page.on('pageerror', (error) => pageErrors.push(error.message));

  await page.goto(clinicalUrl, { waitUntil: 'domcontentloaded' });
  await expect(page).toHaveTitle(/SEKMET/);
  await expect(page.getByRole('heading', { name: 'Welcome to SEKMET' })).toBeVisible();
  await page.getByRole('link', { name: 'Sign in securely' }).click();

  await expect.poll(() => new URL(page.url()).hostname).toBe(authHost);
  const identityUrl = new URL(page.url());
  expect(identityUrl.pathname).toContain('/realms/sekmet/');
  expect(identityUrl.searchParams.get('client_id')).toBe('sekmet-clinical');
  expect(page.url()).not.toMatch(/ozone|openmrs/i);
  await expect(page.locator('.kc-logo-text')).toContainText('SEKMET');
  const identityBackground = await page.locator('body').evaluate((element) =>
    window.getComputedStyle(element).backgroundImage,
  );
  expect(identityBackground).toContain('linear-gradient');
  expect(identityBackground).not.toContain('sekmet_backdrop.jpg');
  // SEKMET IAM pre-fills its named sign-in profile (hospital-admin) on the
  // canonical auth host. This spec signs in as the diagnostic profile, so it
  // asserts the pre-fill is present without comparing credential values.
  await expect(page.locator('body')).toHaveClass(/sekmet-demo-login/);
  await expect(page.locator('#username')).not.toHaveValue('');
  await expect(page.locator('#password')).not.toHaveValue('');
  await expect(page.locator('.sekmet-powered-by-text')).toHaveCount(0);
  await expect(page.locator('.sekmet-powered-by-logo')).toHaveCount(1);
  await page.locator('#username').fill(username);
  const continueButton = page.getByRole('button', { name: /continue/i });
  if (await continueButton.isVisible()) {
    await continueButton.click();
  }
  await page.locator('#password').fill(password);
  await page.getByRole('button', { name: /sign in/i }).click();

  await expect(page).toHaveURL(`${clinicalUrl}/apps`);
  await expect(page.getByRole('heading', { name: 'Choose your workspace' })).toBeVisible();
  const applicationNames = [
    'SEKMET Clinical',
    'SEKMET ERP',
    'SEKMET Laboratory',
    'SEKMET Analytics',
  ];
  if (orthancUrl) {
    applicationNames.push('SEKMET Radiology');
  }
  for (const name of applicationNames) {
    await expect(page.getByRole('link', { name: new RegExp(`^${name}`) })).toBeVisible();
  }

  const workspaces = [
    { name: 'SEKMET Clinical', host: o3Host, path: /^\/(?:login\/location|home)?$/ },
    { name: 'SEKMET ERP', host: odooHost, path: /^\/(?:web|my)(?:\/|$)/ },
    { name: 'SEKMET Laboratory', host: senaiteHost, path: /senaite-dashboard/ },
    { name: 'SEKMET Analytics', host: supersetHost, path: /superset|welcome/ },
  ];
  if (orthancUrl) {
    workspaces.push({
      name: 'SEKMET Radiology',
      host: orthancUrl.hostname,
      path: /^\/(?:ui\/app\/?(?:index\.html)?)?$/,
    });
  }

  for (const workspace of workspaces) {
    await page.goto(`${clinicalUrl}/apps`, { waitUntil: 'domcontentloaded' });
    await page.getByRole('link', { name: new RegExp(`^${workspace.name}`) }).click();
    await page.waitForLoadState('domcontentloaded');
    await expect.poll(() => new URL(page.url()).hostname).toBe(workspace.host);
    await expect.poll(() => new URL(page.url()).pathname).toMatch(workspace.path);
    if (workspace.name === 'SEKMET Clinical') {
      await page.goto(`${o3Url.origin}/login/location?update=true`, { waitUntil: 'domcontentloaded' });
      await expect(page).toHaveURL(/\/login\/location\?update=true$/);
      await expect(page.getByRole('radio', { name: 'Medicine Ward', exact: true })).toBeVisible();
      await expect(page.getByRole('radio', { name: 'جناح الباطنة', exact: true })).toHaveCount(0);
      // Specialty clinics are collapsed beneath Outpatient Clinic (HIS-0027 S6).
      await expect(page.getByRole('radio', { name: 'Cardiology Clinic', exact: true })).toHaveCount(0);
      await page.getByRole('button', { name: 'Show more: Outpatient Clinic', exact: true }).click();
      await expect(page.getByRole('radio', { name: 'Cardiology Clinic', exact: true })).toBeVisible();
      await selectVisibleRadioLabel(page, 'Medicine Ward');
      await page.getByRole('button', { name: 'Confirm', exact: true }).click();
      await expectClinicalHomeReady(page, {
        searchPatient: 'Search patient',
        addPatient: 'Add patient',
        myAccount: 'My Account',
        appMenu: 'App Menu',
      });
      await page.goto(`${o3Url.origin}/home/service-queues`, { waitUntil: 'domcontentloaded' });
      await expect(page.getByText('Service queues', { exact: true }).first()).toBeVisible();
      await expect(page.getByRole('button', { name: 'Check in patient', exact: true })).toBeVisible();
      await expect(page.locator('body')).not.toContainText('An error has occurred. Please try reloading the page.');
      expect(pageErrors, `clinical page errors:\n${pageErrors.join('\n')}`).toEqual([]);
    }
    await expect(page.locator('body')).not.toContainText(/502 Bad Gateway|503 Service Unavailable/);
  }

  expect(externalRequests, `browser contacted external hosts:\n${externalRequests.join('\n')}`).toEqual([]);
});

test('Arabic selected on shared login reaches every workspace until global logout', async ({ page, context }) => {
  expect(username).not.toBe('');
  expect(password).not.toBe('');
  const externalRequests: string[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if ((url.protocol === 'http:' || url.protocol === 'https:') && !url.hostname.endsWith('.example.org')) {
      externalRequests.push(request.url());
    }
  });

  await page.goto(`${clinicalUrl}/login`, { waitUntil: 'domcontentloaded' });
  await page.locator('[data-select-language="ar"]').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.getByRole('heading', { name: 'مرحباً بك في سيكمت' })).toBeVisible();
  await page.getByRole('link', { name: 'تسجيل الدخول الآمن' }).click();

  await expect.poll(() => new URL(page.url()).hostname).toBe(authHost);
  await expect(page.locator('html')).toHaveAttribute('lang', /^ar(?:[-_].*)?$/i);
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await page.locator('#username').fill(username);
  const passwordInput = page.locator('#password');
  if (!(await passwordInput.isVisible())) {
    await page.locator('#kc-login').click();
    await expect(passwordInput).toBeVisible();
  }
  await passwordInput.fill(password);
  await page.locator('#kc-login').click();

  await expect(page).toHaveURL(`${clinicalUrl}/apps`);
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.getByRole('heading', { name: 'اختر مساحة العمل' })).toBeVisible();
  await expect(page.locator('[data-select-language]')).toHaveCount(0);
  const languageCookie = (await context.cookies()).find((cookie) => cookie.name === 'sekmet-language');
  expect(languageCookie?.value).toBe('ar');

  const workspaces = [
    { name: 'SEKMET Clinical', host: o3Host, path: /^\/(?:login\/location|home)?$/ },
    { name: 'SEKMET ERP', host: odooHost, path: /^\/(?:web|my)(?:\/|$)/ },
    { name: 'SEKMET Laboratory', host: senaiteHost, path: /senaite-dashboard/ },
    { name: 'SEKMET Analytics', host: supersetHost, path: /superset|welcome/ },
  ];

  for (const workspace of workspaces) {
    await page.goto(`${clinicalUrl}/apps`, { waitUntil: 'domcontentloaded' });
    await page.getByRole('link', { name: new RegExp(`^${workspace.name}`) }).click();
    await page.waitForLoadState('domcontentloaded');
    await expect.poll(() => new URL(page.url()).hostname).toBe(workspace.host);
    await expect.poll(() => new URL(page.url()).pathname).toMatch(workspace.path);
    await expect.poll(
      async () => (await page.locator('html').getAttribute('lang')) ?? '',
      { message: `${workspace.name} must expose its native Arabic document language` },
    ).toMatch(/^ar(?:[-_].*)?$/i);
    await expect.poll(
      () => page.locator('html').evaluate((element) =>
        element.getAttribute('dir') || window.getComputedStyle(element).direction,
      ),
      { message: `${workspace.name} must expose its native Arabic document direction` },
    ).toBe('rtl');
    if (workspace.name === 'SEKMET Clinical') {
      await page.goto(`${o3Url.origin}/login/location?update=true`, { waitUntil: 'domcontentloaded' });
      await expect(page).toHaveURL(/\/login\/location\?update=true$/);
      await expect(page.getByRole('radio', { name: 'جناح الباطنة', exact: true })).toBeVisible();
      await expect(page.getByRole('radio', { name: 'Medicine Ward', exact: true })).toHaveCount(0);
      await expect(page.getByRole('radio', { name: 'عيادة القلب', exact: true })).toHaveCount(0);
      await page.getByRole('button', { name: 'عرض المزيد: العيادة الخارجية', exact: true }).click();
      await expect(page.getByRole('radio', { name: 'عيادة القلب', exact: true })).toBeVisible();
      await selectVisibleRadioLabel(page, 'جناح الباطنة');
      await page.getByRole('button', { name: 'تأكيد', exact: true }).click();
      await expectClinicalHomeReady(page, {
        searchPatient: 'البحث عن مريض',
        addPatient: 'إضافة مريض',
        myAccount: 'حسابي',
        appMenu: 'قائمة التطبيقات',
      });
    }
    await expect(page.locator('body')).not.toContainText(/502 Bad Gateway|503 Service Unavailable/);
  }

  await page.goto(`${clinicalUrl}/apps`, { waitUntil: 'domcontentloaded' });
  await page.getByRole('link', { name: 'تسجيل الخروج' }).click();
  await page.waitForLoadState('domcontentloaded');
  if (new URL(page.url()).hostname === authHost) {
    const confirmLogout = page.locator('#kc-logout');
    if (await confirmLogout.isVisible()) {
      await confirmLogout.click();
    }
  }
  await expect.poll(() => {
    const url = new URL(page.url());
    return `${url.hostname}${url.pathname}`;
  }).toBe(`${new URL(clinicalUrl).hostname}/login`);
  await page.locator('[data-select-language="en"]').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.locator('html')).toHaveAttribute('dir', 'ltr');
  await expect(page.getByRole('heading', { name: 'Welcome to SEKMET' })).toBeVisible();

  expect(externalRequests, `browser contacted external hosts:\n${externalRequests.join('\n')}`).toEqual([]);
});
