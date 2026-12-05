import { test, expect } from '@playwright/test';
import { Keycloak, user } from '../utils/functions/keycloak';
import { SENAITE } from '../utils/functions/senaite';
import { SENAITE_URL } from '../utils/configs/globalSetup';

let senaite: SENAITE;
let keycloak: Keycloak;
let browserContext;
let page;

test.beforeAll(async ({ browser }) => {
  browserContext = await browser.newContext();
  page = await browserContext.newPage();
  keycloak = new Keycloak(page);
  senaite = new SENAITE(page);

  await keycloak.open();
  await keycloak.createUser();
});

test('SENAITE role projection is applied and logout ends the Keycloak session.', async ({}) => {
  // setup
  await senaite.open();
  const response = await page.request.get(
    `${SENAITE_URL}/senaite/@@API/senaite/v1/users/current`,
  );
  expect(response.status()).toBe(200);
  const currentUser = await response.json();
  expect(currentUser.items).toHaveLength(1);
  expect(currentUser.items[0].username).toBe(user.userName);
  expect(currentUser.items[0].authenticated).toBe(true);
  expect(currentUser.items[0].roles).toContain('LabManager');
  await keycloak.navigateToHomePage();
  await keycloak.navigateToClients();
  await keycloak.selectSENAITEId();
  await keycloak.selectSessions();
  await expect(page.getByText(`${user.userName}`)).toBeVisible();

  // replay
  await senaite.logout();
  await expect(page.locator('#username')).toBeVisible();

  // verify
  await keycloak.navigateToHomePage();
  await keycloak.navigateToClients();
  await keycloak.selectSENAITEId();
  await keycloak.selectSessions();
  await expect(page.getByText(`${user.userName}`)).not.toBeVisible();
  await senaite.navigateToHomePage();
  await expect(page.locator('#username')).toBeVisible();
});

test.afterAll(async ({}) => {
  await keycloak.deleteUser();
});
