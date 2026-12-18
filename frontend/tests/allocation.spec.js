import { test, expect } from '@playwright/test';

test('department provisions a team, supervisor reviews it and allocation consumes a place', async ({
  page,
}) => {
  test.skip(process.env.LOCAL_DEMO_TEST !== '1', 'Requires a disposable seeded local API');
  test.setTimeout(120000);
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  const id = Date.now();
  const email = (name) => name + id + '@astanait.edu.kz';
  const password = 'Demo-' + crypto.randomUUID();
  const title = 'Campus requests ' + id;
  const team = 'Campus team ' + id;
  const program = 'CS' + id;
  const lecturer = 'Supervisor ' + id;
  const leader = 'Leader ' + id;
  const partner = 'Partner ' + id;
  const button = (name, root = page) => root.getByRole('button', { name, exact: true });
  const click = (name, root) => button(name, root).click({ timeout: 8000 });
  const field = (name, root = page) => root.getByLabel(name, { exact: true });
  const select = (name, root = page) => root.getByRole('combobox', { name, exact: true });
  const card = (name) =>
    page.getByRole('article').filter({ has: page.getByRole('heading', { name, exact: true }) });
  async function login(user, tab = page) {
    await field('University email', tab).fill(user ? email(user) : 'demo.admin@astanait.edu.kz');
    await field('Password', tab).fill(user ? password : 'DemoAdmin2026!');
    await click('Sign in', tab);
    await expect(button('Sign out', tab)).toBeVisible();
  }
  async function issue() {
    await page.getByRole('checkbox').check();
    await click('Issue one-time code');
    const code = await page.getByLabel(/Share privately/).inputValue({ timeout: 6000 });
    await click('Done');
    return code;
  }
  async function activate(user, code) {
    await click('Use a one-time code');
    await field('One-time code').fill(code);
    await field('New password').fill(password);
    await field('Confirm password').fill(password);
    await click('Set password');
    await expect(page.getByText(/Password set/)).toBeVisible();
    await login(user);
  }
  async function profile(skill) {
    await click('Profile');
    await select(skill).selectOption('4', { timeout: 6000 });
    await field('Web Systems').check();
    await click('Save');
    await expect(page.getByText('Saved.')).toBeVisible();
  }

  await page.goto('/');
  await login();
  await click('Catalogs');
  await page.getByRole('textbox', { name: 'Name', exact: true }).fill('Systems ' + id);
  await page.getByRole('textbox', { name: 'Program code' }).fill(program);
  await click('Add entry');
  await expect(page.getByText('Systems ' + id, { exact: false })).toBeVisible();
  await click('Accounts');
  await select('Account type').selectOption('SUPERVISOR');
  await field('Full name').fill(lecturer);
  await field('University email').fill(email('supervisor'));
  await click('Review account');
  await click('Create account');
  const supervisorCode = await issue();
  await click('Department');
  const capacity = card(lecturer);
  await field('Team limit', capacity).fill('2');
  await click('Save limit', capacity);
  await expect(capacity).toContainText('2 remaining');

  await click('Import CSV');
  const csv = [
    'email,full_name,student_id,program_code,primary_role',
    [email('leader'), leader, 'L' + id, program, 'FRONTEND'].join(','),
    [email('partner'), partner, 'P' + id, program, 'BACKEND'].join(','),
  ].join('\r\n');
  await field('CSV file').setInputFiles({
    name: 'students.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(csv),
  });
  await click('Preview import');
  await expect(page.getByText(/2 valid · 0 invalid/)).toBeVisible();
  await click('Confirm import');
  async function codeFor(name) {
    await click('Activate account', page.locator('.person').filter({ hasText: name }));
    return issue();
  }
  const leaderCode = await codeFor(leader);
  const partnerCode = await codeFor(partner);
  await click('Sign out');

  await activate('supervisor', supervisorCode);
  await click('Profile');
  await field('Department').fill('Information Systems');
  await field('Bio').fill('Campus services researcher');
  await field('Web Systems').check();
  await click('Save profile');
  await expect(page.getByText('Saved.')).toBeVisible();
  await click('Topics');
  await click('Publish a topic');
  await field('Title').fill(title);
  await field('Project description').fill('Track requests around the campus.');
  await field('Expected deliverables').fill('Working web portal');
  await field('FRONTEND').check();
  await field('BACKEND').check();
  await select('React').selectOption('3');
  await select('FastAPI').selectOption('4');
  await field('Web Systems').check();
  await click('Publish');
  const project = card(title);
  await click('Edit topic', project);
  await expect(select('React', project)).toHaveValue('3');
  await expect(field('Web Systems', project)).toBeChecked();
  await field('Maximum team size', project).fill('2');
  await click('Save changes', project);
  await expect(project).toContainText('Up to 2 students');
  await click('Publish a topic');
  const spare = card('Test archive ' + id);
  await field('Title').fill('Test archive ' + id);
  await field('Project description').fill('Temporary test project');
  await field('Expected deliverables').fill('Prototype');
  await click('Publish');
  await click('Archive', spare);
  await click('Confirm archive', spare);
  await expect(spare).toHaveCount(0);
  await select('Topic status').selectOption('ARCHIVED');
  await expect(spare).toBeVisible();
  await expect(button('Edit topic', spare)).toHaveCount(0);
  await click('Sign out');

  await activate('partner', partnerCode);
  await profile('FastAPI');
  await click('Sign out');
  await activate('leader', leaderCode);
  await profile('React');
  await click('Overview');
  await expect(page.locator('.overview-grid')).toBeVisible();
  await click('Explore all topics →');
  await click('Filters');
  await select('Skill').selectOption({ label: 'React' });
  await expect(card(title)).toBeVisible();
  await click('Supervisors');
  await field('Search supervisors').fill(lecturer);
  await click('Search');
  await expect(card(lecturer)).toContainText('Campus services researcher');
  await click('View topics', card(lecturer));
  await expect(page.getByRole('article')).toHaveCount(1);
  await project.getByText('Project details').click();
  await click('About supervisor', project);
  await expect(project).toContainText('Information Systems');
  await click('Team');
  await field('Team name').fill(team);
  await field('Maximum members').fill('1');
  await click('Create team');
  await click('Topics for my team');
  await project.getByText(/Match score/).click({ timeout: 6000 });
  await expect(project).toContainText('Missing roles · BACKEND');
  await expect(project).toContainText('Skill gaps · FastAPI');
  await click('Team');
  await page.getByText('Edit team').click();
  await field('Maximum members').fill('2');
  await click('Save team');
  await card(partner).getByText('Skills and interests').click();
  await expect(card(partner)).toContainText('FastAPI · 4/5');
  await click('Send invitation', card(partner));
  await expect(page.getByText(partner + ' · BACKEND · INVITED')).toBeVisible();
  await click('Sign out');

  await login('partner');
  await click('Team');
  await click('Accept', card(team));
  await expect(page.getByText(/2 \/ 2 accepted/)).toBeVisible();
  await expect(page.getByText('Edit team')).toHaveCount(0);
  await click('Topics for my team');
  await project.getByText('Project details').click();
  await expect(project).toContainText('Only your team leader');
  await expect(button('Submit application')).toHaveCount(0);
  await click('Sign out');

  await login('leader');
  await click('Topics for my team');
  await project.getByText(/Match score/).click();
  await expect(project).toContainText('Covered roles · BACKEND, FRONTEND');
  await expect(project).toContainText('Skill gaps · None');
  await expect(project).toContainText('React · 4/5 · ' + leader);
  await expect(project).toContainText('FastAPI · 4/5 · ' + partner);
  await project.getByText('Project details').click();
  await field('Why is this topic suitable?', project).fill('We cover both development roles.');
  await click('Submit application', project);
  await expect(project).toContainText(team + ' · PENDING');
  await click('Sign out');

  await login('supervisor');
  await click('Overview');
  await expect(page.locator('.overview-grid')).toContainText('Pending reviews');
  await click('Review applications');
  await click('Review team', project);
  await expect(project.getByText(leader, { exact: true })).toBeVisible();
  await expect(project.getByText(partner, { exact: true })).toBeVisible();
  await expect(project.getByText('Leader', { exact: true })).toBeVisible();
  await expect(project).toContainText('FastAPI · 4/5');
  await expect(project).toContainText('Interests · Web Systems');
  // The department changes the limit while the supervisor has the team open.
  const admin = await page.context().newPage();
  await admin.goto('/');
  await login(null, admin);
  const quota = admin.getByRole('article').filter({ hasText: lecturer });
  async function updateQuota(limit) {
    await field('Team limit', quota).fill(String(limit));
    await click('Save limit', quota);
    await expect(quota).toContainText('1 pending · ' + limit + ' remaining');
  }
  await updateQuota(0);
  await click('Approve', project);
  await expect(page.getByRole('alert')).toContainText('Supervisor quota is exhausted');
  await expect(page.getByText('0 approved · 0 remaining')).toBeVisible();
  await expect(project.getByText(partner, { exact: true })).toBeVisible();
  await expect(project).toContainText(team + ' · PENDING');
  await updateQuota(2);
  await admin.close();
  await click('Dismiss');
  await click('Approve', project);
  await expect(project).toContainText(team + ' · APPROVED');
  await expect(page.getByText('1 approved · 1 remaining')).toBeVisible();
  await click('Topics');
  await select('Topic status').selectOption('ALLOCATED');
  await expect(project).toBeVisible();
  await expect(button('Archive', project)).toHaveCount(0);
  await expect(button('Edit topic', project)).toHaveCount(0);
  await click('Sign out');
  await login();
  await expect(capacity).toContainText('1 approved · 0 pending · 1 remaining');
  expect(errors).toEqual([]);
});
