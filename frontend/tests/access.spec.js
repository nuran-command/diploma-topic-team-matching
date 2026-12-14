import { test, expect } from '@playwright/test';

test('first visit requires a code, matching passwords and a separate sign-in', async ({
  page,
}) => {
  await page.goto('/');
  await expect(page.getByText(/register|create account/i)).toHaveCount(0);
  await page.getByText('Use a one-time code').click();
  await page.getByLabel('One-time code').fill('x'.repeat(43));
  await page.getByLabel('New password', { exact: true }).fill('new-password');
  await page
    .getByLabel('Confirm password', { exact: true })
    .fill('other-password');
  await page.getByRole('button', { name: 'Set password', exact: true }).click();
  await expect(page.getByText('The passwords do not match.')).toBeVisible();
  await page.route('**/api/v1/auth/activate', (route) => {
    expect(route.request().postDataJSON()).toEqual({
      token: 'x'.repeat(43),
      password: 'new-password',
    });
    return route.fulfill({ status: 204 });
  });
  await page
    .getByLabel('Confirm password', { exact: true })
    .fill('new-password');
  await page.getByRole('button', { name: 'Set password', exact: true }).click();
  await expect(page.getByText(/Password set/)).toBeVisible();
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
});

for (const role of ['STUDENT', 'SUPERVISOR']) {
  test(
    'department provisions ' +
      role +
      ' and owner activates on a seeded local API',
    async ({ page }) => {
      test.skip(
        process.env.LOCAL_DEMO_TEST !== '1',
        'Requires a disposable seeded local API',
      );
      const email = role.toLowerCase() + Date.now() + '@astanait.edu.kz';
      const password = 'Local-' + crypto.randomUUID();
      const click = (name) =>
        page.getByRole('button', { name, exact: true }).click();
      async function login(email, password) {
        await page.getByLabel('University email').fill(email);
        await page.getByLabel('Password', { exact: true }).fill(password);
        await click('Sign in');
      }
      await page.goto('/');
      await login('demo.admin@astanait.edu.kz', 'DemoAdmin2026!');
      await click('Accounts');
      await page.getByLabel('Account type').selectOption(role);
      await page.getByLabel('Full name').fill('Demo, ' + role);
      await page.getByLabel('University email').fill(email);
      if (role === 'STUDENT') {
        await page.getByLabel('Student ID').fill('S' + Date.now());
        await page.getByLabel('Study program').selectOption('SE');
        await page.getByLabel('Development role').selectOption('FRONTEND');
      }
      await click('Review account');
      await click('Create account');
      await page.getByRole('checkbox').check();
      await click('Issue one-time code');
      const code = await page.getByLabel(/Share privately/).inputValue();
      await click('Done');
      await click('Sign out');
      await click('Use a one-time code');
      await page.getByLabel('One-time code').fill(code);
      await page.getByLabel('New password', { exact: true }).fill(password);
      await page.getByLabel('Confirm password', { exact: true }).fill(password);
      await click('Set password');
      await expect(page.getByText(/Password set/)).toBeVisible();
      await login(email, password);
      await expect(
        page.getByRole('heading', {
          name: role === 'STUDENT' ? 'Topics' : 'Applications',
          exact: true,
        }),
      ).toBeVisible();
      await expect(page.getByRole('button', { name: 'Accounts' })).toHaveCount(
        0,
      );
    },
  );
}
