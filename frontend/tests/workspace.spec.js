import { test, expect } from '@playwright/test';

const topic = {
  id: 7,
  title: 'Campus portal',
  description: 'One portal for campus requests.',
  status: 'AVAILABLE',
  interests: [],
  supervisor_id: 2,
  supervisor: { full_name: 'Demo Supervisor', remaining_teams: 1 },
  max_team_size: 3,
  required_roles: [],
  expected_deliverables: 'Web application',
  prerequisites: [],
};
const team = {
  id: 4,
  name: 'Solo study',
  status: 'FORMING',
  leader_user_id: 1,
  max_team_size: 3,
  members: [],
};
const application = {
  id: 9,
  topic_title: topic.title,
  team_name: team.name,
  status: 'PENDING',
  justification: 'Relevant project.',
};
const paged = (items) => ({ items, total: items.length, offset: 0, limit: 10 });

async function signIn(page, role, endpoints) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1', '');
    const responses = {
      'POST /auth/login': { access_token: 'fixture-token' },
      'GET /auth/me': { id: 1, role, full_name: 'Demo User' },
      'GET /topics': paged([topic]),
      ...endpoints,
    };
    if (path !== '/auth/login')
      expect(request.headers().authorization).toBe('Bearer fixture-token');
    const entry = responses[request.method() + ' ' + path];
    if (entry === undefined) throw new Error('Unexpected API request: ' + path);
    const result = typeof entry === 'function' ? entry(request) : entry;
    await route.fulfill({ status: result.httpStatus || 200, json: result });
  });
  await page.goto('/');
  await page.getByLabel('University email').fill('demo@astanait.edu.kz');
  await page.getByLabel('Password', { exact: true }).fill('local-demo-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
}

for (const width of [375, 768, 1440]) {
  test('student submits a solo application at ' + width + 'px', async ({ page }) => {
    let submitted = false;
    await page.setViewportSize({ width, height: 900 });
    await signIn(page, 'STUDENT', {
      'GET /teams/me': team,
      'POST /teams/4/applications': (req) => {
        expect(req.postDataJSON()).toEqual({ topic_id: 7, justification: 'Relevant project.' });
        submitted = true;
        return application;
      },
      'GET /applications': () => paged(submitted ? [application] : []),
    });
    await page.getByText('Project details').click();
    await page.getByLabel('Why is this topic suitable?').fill('Relevant project.');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await page.getByRole('button', { name: 'Submit application' }).click();
    await expect(page.getByText('Solo study · PENDING')).toBeVisible();
  });
}

test('supervisor must explain rejection', async ({ page }) => {
  let feedback;
  await signIn(page, 'SUPERVISOR', {
    'GET /applications': () =>
      paged([{ ...application, ...(feedback && { feedback, status: 'REJECTED' }) }]),
    'GET /supervisors/me': { approved_teams: 1, remaining_teams: 2 },
    'GET /applications/9/team': {
      max_team_size: 2,
      members: [
        {
          role_in_team: 'FRONTEND',
          is_leader: true,
          profile: {
            user_id: 3,
            full_name: 'Demo student',
            skills: [{ skill_id: 1, name: 'React', proficiency: 4 }],
            interests: [{ id: 1, name: 'Web Systems' }],
          },
        },
      ],
    },
    'POST /applications/9/reject': (req) => {
      feedback = req.postDataJSON().feedback;
      return application;
    },
  });
  await expect(page.getByRole('button', { name: 'Approve' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Review team' }).click();
  await expect(page.getByText('Leader', { exact: true })).toBeVisible();
  await expect(page.getByText('React · 4/5')).toBeVisible();
  await page.getByRole('button', { name: 'Reject' }).click();
  await expect(page.getByRole('status')).toContainText('Give the team a reason');
  await page.getByLabel('Feedback').fill('Clarify the evaluation method.');
  await page.getByRole('button', { name: 'Reject' }).click();
  await expect(page.getByText('Solo study · REJECTED')).toBeVisible();
});

test('administrator changes capacity', async ({ page }) => {
  let limit = 3;
  await signIn(page, 'DEPARTMENT_ADMIN', {
    'GET /admin/allocations/statistics': {
      allocated_students: 1,
      unallocated_students: 2,
      students_without_team: 2,
    },
    'GET /admin/supervisors': () => [
      {
        supervisor_id: 2,
        full_name: 'Demo Supervisor',
        max_teams: limit,
        approved_teams: 1,
        pending_applications: 1,
        remaining_teams: limit - 1,
      },
    ],
    'GET /programs': [],
    'PUT /admin/supervisors/2/quota': (req) => {
      limit = req.postDataJSON().max_teams;
      return {};
    },
  });
  await page.getByLabel('Team limit').fill('5');
  await page.getByRole('button', { name: 'Save limit' }).click();
  await expect(page.getByText(/4 remaining/)).toBeVisible();
});

test('expired session returns to sign in', async ({ page }) => {
  await signIn(page, 'STUDENT', { 'GET /topics': { httpStatus: 401, detail: 'Session expired' } });
  await expect(page.getByText('Your session expired. Sign in again.')).toBeVisible();
  await expect(page.getByRole('navigation')).toHaveCount(0);
});

test('profile update preserves existing attributes and shows server ranking', async ({ page }) => {
  const profile = {
    student_id: 'S1',
    primary_role: 'FRONTEND',
    gpa: 3.2,
    bio: '',
    preferred_methodologies: 'Agile',
    skills: [],
    interests: [],
    program: { name: 'Software Engineering' },
  };
  await signIn(page, 'STUDENT', {
    'GET /profiles/me': profile,
    'GET /skills': [{ id: 5, name: 'React' }],
    'GET /interests': [{ id: 3, name: 'Education' }],
    'PUT /profiles/me': (req) => {
      expect(req.postDataJSON()).toEqual({
        student_id: 'S1',
        primary_role: 'FRONTEND',
        bio: '',
        gpa: 3.2,
        preferred_methodologies: 'Agile',
        skills: [{ skill_id: 5, proficiency: 4 }],
        interest_ids: [3],
      });
      return profile;
    },
    'GET /recommendations/topics': paged([
      {
        topic,
        score: 82,
        explainability: {
          contributions: { skill_score: 52, role_balance_score: 15, interest_score: 15 },
          reasons: ['Shared interest in education'],
          warnings: [],
          prerequisite_gaps: [],
        },
      },
    ]),
  });
  await page.getByRole('button', { name: 'Profile', exact: true }).click();
  await page.getByLabel('React').selectOption('4');
  await page.getByLabel('Education').check();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('Saved.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Topics', exact: true }).click();
  await page.getByRole('button', { name: 'My matches' }).click();
  await page.getByText('Match score · 82 / 100').click();
  await expect(page.getByText('Shared interest in education')).toBeVisible();
});

test('accepting an invitation refreshes the team and inbox', async ({ page }) => {
  let joined = false;
  await signIn(page, 'STUDENT', {
    'GET /teams/me': () =>
      joined
        ? {
            ...team,
            status: 'LOCKED',
            members: [
              {
                id: 2,
                full_name: 'Demo User',
                role_in_team: 'FRONTEND',
                invitation_status: 'ACCEPTED',
              },
            ],
          }
        : { httpStatus: 404 },
    'GET /invitations': () => paged(joined ? [] : [{ id: 5, team_name: 'Solo study' }]),
    'GET /recommendations/teammates': paged([]),
    'POST /invitations/5/accept': () => {
      joined = true;
      return {};
    },
  });
  await page.getByRole('button', { name: 'Team', exact: true }).click();
  await page.getByRole('button', { name: 'Accept', exact: true }).click();
  await expect(page.getByText('Demo User · FRONTEND · ACCEPTED')).toBeVisible();
  await expect(page.getByText('No pending invitations.')).toBeVisible();
});

test('a conflicting approval refreshes capacity, application and team without resubmitting', async ({
  page,
}) => {
  let writes = 0,
    reviews = 0;
  await signIn(page, 'SUPERVISOR', {
    'GET /applications': () => paged([{ ...application, status: writes ? 'APPROVED' : 'PENDING' }]),
    'GET /supervisors/me': () => ({ approved_teams: writes, remaining_teams: 1 - writes }),
    'GET /applications/9/team': () => {
      reviews++;
      return {
        max_team_size: 1,
        members: [
          {
            role_in_team: 'BACKEND',
            is_leader: true,
            profile: { user_id: 4, full_name: 'Applicant', skills: [], interests: [] },
          },
        ],
      };
    },
    'POST /applications/9/approve': () => {
      writes++;
      return { httpStatus: 409, detail: 'Application is not pending or team is not locked' };
    },
  });
  await page.getByRole('button', { name: 'Review team' }).click();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Application is not pending');
  await expect(page.getByText('Solo study · APPROVED')).toBeVisible();
  await expect(page.getByText('1 approved · 0 remaining')).toBeVisible();
  await expect(page.getByText('Applicant', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve', exact: true })).toHaveCount(0);
  expect(reviews).toBeGreaterThanOrEqual(2);
  expect(writes).toBe(1);
});

test('a stale application refreshes roster, pending work and topic capacity once', async ({
  page,
}) => {
  let writes = 0;
  await signIn(page, 'STUDENT', {
    'GET /teams/me': () => ({ ...team, status: writes ? 'LOCKED' : 'FORMING' }),
    'GET /applications': () => paged([application]),
    'GET /topics/7': { ...topic, supervisor: { ...topic.supervisor, remaining_teams: 0 } },
    'POST /teams/4/applications': () => {
      writes++;
      return { httpStatus: 409, detail: 'Team roster is locked' };
    },
  });
  await page.getByText('Project details').click();
  await page.getByLabel('Why is this topic suitable?').fill('Relevant project.');
  await page.getByRole('button', { name: 'Submit application' }).click();
  await expect(page.getByRole('alert')).toContainText('Team roster is locked');
  await expect(page.getByText('Solo study · LOCKED · 0 team places remaining')).toBeVisible();
  await expect(page.getByText('Campus portal · PENDING')).toBeVisible();
  expect(writes).toBe(1);
});

test('a locked team cannot request team recommendations', async ({ page }) => {
  await signIn(page, 'STUDENT', { 'GET /teams/me': { ...team, status: 'LOCKED' } });
  await page.getByRole('button', { name: 'Topics for my team' }).click();
  await expect(page.getByText(/Current status · LOCKED/)).toBeVisible();
  await expect(page.getByRole('article')).toHaveCount(0);
});
