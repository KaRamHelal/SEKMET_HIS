import { Page, expect } from '@playwright/test';
import { KEYCLOAK_ADMIN_URL, KEYCLOAK_URL } from '../configs/globalSetup';
import { supersetRoleName } from './superset';
import { delay, openmrsRoleName } from './openmrs';
import { odooGroupName } from './odoo';

export var keycloakRoleName = {
  roleName : `${(Math.random() + 1).toString(36).substring(2)}`
}

export var user = {
  userName : '',
  firstName : '',
  lastName : '',
  email : '',
  password: '',
}
export class Keycloak {
  constructor(readonly page: Page) {}

  readonly addUserButton = () => this.page.getByTestId('add-user');

  async open() {
    const publicOrigin = new URL(KEYCLOAK_URL).origin;
    const adminOrigin = new URL(KEYCLOAK_ADMIN_URL).origin;
    if (publicOrigin !== adminOrigin) {
      await this.page.route(
        url => url.origin === publicOrigin && url.pathname.startsWith('/realms/master/'),
        async route => {
          const requestUrl = new URL(route.request().url());
          const response = await route.fetch({
            url: `${adminOrigin}${requestUrl.pathname}${requestUrl.search}`,
            maxRedirects: 0,
          });
          await route.fulfill({ response });
        },
      );
    }
    await this.page.goto(`${KEYCLOAK_ADMIN_URL}/admin/master/console`);
    await this.page.getByLabel(/username or email/i).fill(`${process.env.KEYCLOAK_USERNAME}`);
    await this.page.locator('#password').fill(`${process.env.KEYCLOAK_PASSWORD}`);
    await this.page.getByRole('button', { name: /sign in/i }).click();
    await expect(this.page).toHaveURL(/.*console/);
    await delay(6000);
  }

  async enterCredentials() {
    await this.page.locator('#username').fill(`${process.env.OZONE_USERNAME}`);
    const continueButton = this.page.getByRole('button', { name: /continue/i });
    if (await continueButton.isVisible()) {
      await continueButton.click();
    }
    await this.page.locator('#password').fill(`${process.env.OZONE_PASSWORD}`);
    await this.page.getByRole('button', { name: /sign in/i }).click();
  }

  async enterUserCredentials() {
    await this.page.locator('#username').fill(`${user.userName}`);
    const continueButton = this.page.getByRole('button', { name: /continue/i });
    if (await continueButton.isVisible()) {
      await continueButton.click();
    }
    await this.page.locator('#password').fill(`${user.password}`);
    await this.page.getByRole('button', { name: /sign in/i }).click();
  }

  async createRole() {
    await this.page.getByTestId('create-role').click();
    await this.page.getByLabel('Role name').fill(`${keycloakRoleName.roleName}`);
    await this.page.getByLabel('Description').fill('This is Keycloak test role');
    await this.page.getByTestId(/save/i).click();
    await expect(this.page.getByText(/role created/i)).toBeVisible(), delay(2000);
  }

  async navigateToHomePage() {
    await this.page.goto(`${KEYCLOAK_ADMIN_URL}/admin/master/console`);
  }
  
  async navigateToClients() {
    await this.selectSekmetRealm();
    await this.page.getByRole('link', { name: 'Clients' }).click(), delay(2000);
  }

  async selectSekmetRealm() {
    await this.page.getByTestId('nav-item-realms').click();
    await this.page.getByRole('link', { name: 'sekmet', exact: true }).click();
    await expect(this.page).toHaveURL(/#\/sekmet(?:\/|$)/);
  }

  async navigateToUsers() {
    await this.selectSekmetRealm();
    await this.page.getByRole('link', { name: 'Users' }).click(), delay(2000);
  }

  async searchUser() {
    await expect(this.page.getByPlaceholder('Search user')).toBeVisible();
    await this.page.getByPlaceholder('Search user').fill(`${user.userName}`);
    await this.page.getByPlaceholder('Search user').press('Enter');
    await this.page.locator('tr td:nth-child(2) a').click();
    await this.page.getByTestId('role-mapping-tab').click();
  }

  async searchAdminUser() {
    await expect(this.page.getByPlaceholder('Search user')).toBeVisible();
    await this.page.getByPlaceholder('Search user').fill('jdoe');
    await this.page.getByPlaceholder('Search user').press('Enter');
    await this.page.locator('tr td:nth-child(2) a').click();
    await this.page.getByTestId('role-mapping-tab').click();
  }

  async selectOpenMRSId() {
    await expect(this.page.getByPlaceholder(/search for client/i)).toBeVisible();
    await this.page.getByPlaceholder(/search for client/i).fill('sekmet-clinical');
    await this.page.getByRole('button', { name: /search/i }).click();
    await this.page.getByRole('link', { name: 'sekmet-clinical', exact: true }).click();
  }

  async selectOdooId() {
    await expect(this.page.getByPlaceholder(/search for client/i)).toBeVisible();
    await this.page.getByPlaceholder(/search for client/i).fill('sekmet-erp');
    await this.page.getByRole('button', { name: /search/i }).click();
    await this.page.getByRole('link', { name: 'sekmet-erp', exact: true }).click();
  }

  async selectSENAITEId() {
    await expect(this.page.getByPlaceholder(/search for client/i)).toBeVisible();
    await this.page.getByPlaceholder(/search for client/i).fill('sekmet-laboratory');
    await this.page.getByRole('button', { name: /search/i }).click();
    await this.page.getByRole('link', { name: 'sekmet-laboratory', exact: true }).click();
  }

  async selectSupersetId() {
    await expect(this.page.getByPlaceholder(/search for client/i)).toBeVisible();
    await this.page.getByPlaceholder(/search for client/i).fill('sekmet-analytics');
    await this.page.getByRole('button', { name: /search/i }).click();
    await this.page.getByRole('link', { name: 'sekmet-analytics', exact: true  }).click();
  }

  async selectRoles() {
    await this.page.getByTestId('rolesTab').click(), delay(4000);
    await this.page.reload();
  }

  async searchOpenMRSRole() {
    await expect(this.page.getByPlaceholder(/search role by name/i)).toBeVisible();
    await this.page.getByPlaceholder(/search role by name/i).fill(`${openmrsRoleName.roleName}`);
    await this.page.getByRole('button', { name: 'Search' }).press('Enter');
  }

  async searchSupersetRole() {
    await expect(this.page.getByPlaceholder(/search role by name/i)).toBeVisible();
    await this.page.getByPlaceholder(/search role by name/i).fill(`${supersetRoleName.roleName}`);
    await this.page.getByRole('button', { name: 'Search' }).press('Enter');
  }

  async searchOdooRole() {
    await expect(this.page.getByPlaceholder(/search role by name/i)).toBeVisible();
    await this.page.getByPlaceholder(/search role by name/i).fill(`${odooGroupName.groupName}`);
    await this.page.getByRole('button', { name: 'Search' }).press('Enter');
  }

  async navigateToClientAttributes() {
    await this.page.getByRole('link', { name: `${openmrsRoleName.roleName}` }).click();
    await this.page.getByTestId('attributesTab').click();
  }

  async selectSessions() {
    await this.page.getByTestId('sessionsTab').click(), delay(2500);
  }

  async deleteSyncedRole() {
    await this.page.getByRole('row', { name: `${supersetRoleName.roleName}` }).getByLabel(/actions/i).click();
    await this.page.getByRole('menuitem', { name: 'Delete' }).click();
    await this.page.getByTestId('confirm').click();
    await expect(this.page.getByText(`The role has been deleted`)).toBeVisible(), delay(5000);
    await expect(this.page.getByText(`${supersetRoleName.roleName}`)).not.toBeVisible();
  }

  async createUser() {
    await this.navigateToUsers();
    await this.addUserButton().click();
    user = {
      userName : `${Array.from({ length: 5 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`,
      firstName: `${Array.from({ length: 6 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`,
      lastName: `${Array.from({ length: 6 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`,
      email: `${Array.from({ length: 6 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}@gmail.com`,
      password: `${Array.from({ length: 9 }, () => String.fromCharCode(Math.floor(Math.random() * 26) + 97)).join('')}`
    }
    await this.page.locator('input[name="username"]').fill(`${user.userName}`);
    await this.page.getByTestId('email').fill(`${user.email}`);
    await this.page.locator('label[for="emailVerified"]').filter({
      has: this.page.getByTestId('emailVerified'),
    }).click(), delay(1000);
    await expect(this.page.getByTestId('emailVerified')).toBeChecked();
    await this.page.getByTestId('firstName').fill(`${user.firstName}`);
    await this.page.getByTestId('lastName').fill(`${user.lastName}`);
    await this.saveUser();
    await this.setRequiredUserAttributes();
    await this.navigateToCredentials();
    await this.enterUserPassword();
    await this.confirmUserPassword();
    await this.navigateToRoles();
    await this.assignRolesToUser();
  }

  async saveUser() {
    await this.page.getByTestId('user-creation-save').click();
    await expect(this.page).toHaveURL(/#\/sekmet\/users\/[^/]+\/settings$/);
    await expect(this.page.getByRole('heading', { name: user.userName, exact: true })).toBeVisible();
    await expect(this.page.getByTestId('credentials')).toBeVisible(), delay(2000);
  }

  async navigateToCredentials() {
    await this.page.getByTestId('credentials').click();
  }

  async enterUserPassword() {
    await this.page.getByTestId('no-credentials-empty-action').click();
    await this.page.getByTestId('passwordField').fill(`${user.password}`);
    await this.page.getByTestId('passwordConfirmationField').fill(`${user.password}`);
  }

  async confirmUserPassword() {
    await this.page.locator('label').filter({ hasText: /onoff/i }).locator('span').first().click(), delay(1000);
    await this.page.getByTestId('confirm').click(), delay(1500);
    await this.page.getByTestId('confirm').click();
    await expect(this.page.getByText('Password', { exact: true })).toBeVisible(), delay(3000);
  }

  async navigateToRoles() {
    await this.page.getByTestId('role-mapping-tab').click();
    await this.page.getByTestId('add-role-mapping-button').click();
    await this.page.getByTestId('client-role').click(), delay(2000);
  }

  async assignRolesToUser() {
    const roles = [
      'Gamma',
      'Organizational: Doctor',
      'Billing Cashier',
      'LabManager',
    ];
    for (const [index, role] of roles.entries()) {
      if (index > 0) {
        await this.navigateToRoles();
      }
      const search = this.page
        .getByTestId('associatedRolesTextinput')
        .getByRole('textbox', { name: 'Search' });
      await search.fill(role);
      await search.press('Enter'), delay(2000);
      const targetRole = this.page.locator('tr').filter({
        has: this.page.getByText(role, { exact: true }),
      });
      await expect(targetRole).toHaveCount(1);
      await targetRole.locator('input[type="checkbox"]').check();
      await this.page.getByTestId('assign').click();
      await expect(this.page.getByText(/user role mapping successfully updated/i)).toBeVisible();
    }
    await this.verifyAssignedClientRoles();
  }

  private async adminAccessToken() {
    const response = await this.page.request.post(
      `${KEYCLOAK_ADMIN_URL}/realms/master/protocol/openid-connect/token`,
      {
        form: {
          client_id: 'admin-cli',
          username: process.env.KEYCLOAK_USERNAME ?? '',
          password: process.env.KEYCLOAK_PASSWORD ?? '',
          grant_type: 'password',
        },
      },
    );
    expect(response.ok()).toBeTruthy();
    const body = await response.json();
    expect(body.access_token).toBeTruthy();
    return body.access_token as string;
  }

  private async findExactUser(token: string) {
    const response = await this.page.request.get(
      `${KEYCLOAK_ADMIN_URL}/admin/realms/sekmet/users`,
      {
        headers: { Authorization: `Bearer ${token}` },
        params: { username: user.userName, exact: 'true', briefRepresentation: 'false' },
      },
    );
    expect(response.ok()).toBeTruthy();
    const users = await response.json();
    expect(users).toHaveLength(1);
    expect(users[0]).toMatchObject({ username: user.userName, email: user.email });
    return users[0] as {
      id: string;
      username: string;
      email: string;
      attributes?: Record<string, string[]>;
      [key: string]: unknown;
    };
  }

  private async setRequiredUserAttributes() {
    const token = await this.adminAccessToken();
    const exactUser = await this.findExactUser(token);
    const response = await this.page.request.put(
      `${KEYCLOAK_ADMIN_URL}/admin/realms/sekmet/users/${exactUser.id}`,
      {
        headers: { Authorization: `Bearer ${token}` },
        data: {
          ...exactUser,
          attributes: {
            ...(exactUser.attributes ?? {}),
            gender: ['M'],
            provider: ['false'],
          },
        },
      },
    );
    expect(response.status()).toBe(204);
    const updatedUser = await this.findExactUser(token);
    expect(updatedUser.attributes?.gender).toEqual(['M']);
    expect(updatedUser.attributes?.provider).toEqual(['false']);
  }

  private async verifyAssignedClientRoles() {
    const token = await this.adminAccessToken();
    const exactUser = await this.findExactUser(token);
    const response = await this.page.request.get(
      `${KEYCLOAK_ADMIN_URL}/admin/realms/sekmet/users/${exactUser.id}/role-mappings`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    expect(response.ok()).toBeTruthy();
    const roleMappings = await response.json();
    const actualRoles = Object.entries(roleMappings.clientMappings ?? {})
      .filter(([client]) => client.startsWith('sekmet-'))
      .flatMap(([client, value]) =>
        ((value as { mappings?: Array<{ name: string }> }).mappings ?? [])
          .map(role => `${client}:${role.name}`),
      )
      .sort();
    expect(actualRoles).toEqual([
      'sekmet-analytics:Gamma',
      'sekmet-clinical:Organizational: Doctor',
      'sekmet-erp:Billing Cashier',
      'sekmet-laboratory:LabManager',
    ]);
  }

  async deleteUser() {
    const token = await this.adminAccessToken();
    const exactUser = await this.findExactUser(token);
    const response = await this.page.request.delete(
      `${KEYCLOAK_ADMIN_URL}/admin/realms/sekmet/users/${exactUser.id}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    expect(response.status()).toBe(204);

    const readback = await this.page.request.get(
      `${KEYCLOAK_ADMIN_URL}/admin/realms/sekmet/users`,
      {
        headers: { Authorization: `Bearer ${token}` },
        params: { username: user.userName, exact: 'true' },
      },
    );
    expect(readback.ok()).toBeTruthy();
    expect(await readback.json()).toHaveLength(0);
  }

  async confirmLogout() {
    await expect(this.page.getByText(/do you want to log out?/i)).toBeVisible();
    await expect(this.page.locator('#kc-logout')).toBeVisible();
    await this.page.locator('#kc-logout').click();
  }
}
