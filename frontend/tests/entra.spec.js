import { test, expect } from '@playwright/test';

test('An unconfigured university tenant leaves the password form usable', async ({ page }) => {
  await page.route('**/api/v1/auth/entra/start', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Unavailable' } }),
  );
  await page.goto('/');
  await page.getByRole('button', { name: 'Continue with Microsoft' }).click();
  await expect(page.getByRole('alert')).toContainText('not configured');
  await expect(page.getByLabel('University email')).toBeEditable();
});

test('Entra callback links once, clears the fragment and uses the local role', async ({ page }) => {
  let exchanges = 0;
  await page.route('**/api/v1/auth/entra/start', (route) =>
    route.fulfill({
      json: {
        url: 'https://login.microsoftonline.com/example/oauth2/v2.0/authorize?state=sample',
        transaction: 'transaction-only',
      },
    }),
  );
  await page.route('https://login.microsoftonline.com/**', (route) =>
    route.fulfill({
      status: 302,
      headers: { location: new URL('/#code=code&state=sample', page.url()).href },
    }),
  );
  await page.route('**/api/v1/auth/entra/exchange', (route) => {
    exchanges++;
    expect(route.request().postDataJSON()).toEqual({
      code: 'code',
      state: 'sample',
      transaction: 'transaction-only',
    });
    return route.fulfill({ json: { account: 'student@example.com', proof: 'proof-only' } });
  });
  await page.route('**/api/v1/auth/entra/link', (route) => {
    expect(route.request().postDataJSON()).toEqual({
      email: 'user@astanait.edu.kz',
      password: 'local-password',
      proof: 'proof-only',
    });
    return route.fulfill({ json: { access_token: 'access' } });
  });
  await page.route('**/api/v1/auth/me', (route) =>
    route.fulfill({ json: { id: 1, full_name: 'Demo Student', role: 'STUDENT' } }),
  );
  await page.route('**/api/v1/topics**', (route) =>
    route.fulfill({ json: { items: [], total: 0 } }),
  );
  await page.goto('/');
  await page.getByRole('button', { name: 'Continue with Microsoft' }).click();
  await expect(page.getByRole('heading', { name: 'Link your account' })).toBeVisible();
  expect(new URL(page.url()).hash).toBe('');
  expect(await page.evaluate(() => sessionStorage.getItem('dc.entra'))).toBe(null);
  await page.getByLabel('University email').fill('user@astanait.edu.kz');
  await page.getByLabel('Password', { exact: true }).fill('local-password');
  await page.getByRole('button', { name: 'Link and sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Topics' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Profile', exact: true })).toHaveCount(1);
  await expect(page.locator('header .avatar')).toHaveCount(0);
  expect(exchanges).toBe(1);
});
