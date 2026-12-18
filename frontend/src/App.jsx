import React, { useState, useMemo } from 'react';
import { createClient } from './api';
import { Login, Accounts } from './Access';
import { Profile, Topics } from './Discovery';
import { Supervisors, SupervisorProfile } from './Supervisors';
import { Catalogs, ImportAccounts } from './Administration';
import { Team, Applications, Department } from './Workflow';
import { Overview } from './Overview';
import './style.css';

const menus = {
  STUDENT: ['Overview', 'Topics', 'Supervisors', 'Team', 'Applications', 'Profile'],
  SUPERVISOR: ['Overview', 'Applications', 'Topics', 'Profile'],
  DEPARTMENT_ADMIN: ['Department', 'Accounts', 'Catalogs', 'Import CSV'],
};

const icons = {
  Overview: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  Topics: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  Team: 'M15 21v-2a6 6 0 00-12 0v2M9 10a4 4 0 100-8 4 4 0 100 8M16 4a4 4 0 010 7m1 3q5 1 5 7',
  Supervisors: 'M1 8l11-5 11 5-11 5zM5 10v7q7 5 14 0v-7m3-1v8',
  Applications: 'M5 2h10l5 5v15H5zM14 2v6h6M9 12h7M9 16h5',
  Accounts: 'M12 21H2v-2q0-6 7-6l4 1M9 10a4 4 0 100-8 4 4 0 100 8M18 12v9m-4-4h8',
  Department: 'M3 21h18M5 21V10m7 11V10m7 11V10M2 7l10-5 10 5z',
  Catalogs: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  'Import CSV': 'M12 16V2m-5 5 5-5 5 5M3 14v7h18v-7',
  exit: 'M10 3H3v18h7m-1-9h13m-5-5 5 5-5 5',
};
function Icon({ name }) {
  return (
    <svg
      width="21"
      height="21"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={icons[name]} />
    </svg>
  );
}

function Account({ user, page, navigate }) {
  const initials = user.full_name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join('');
  const content = (
    <>
      <span className="avatar">{initials}</span>
      <span>
        {user.full_name}
        <small>
          {user.role === 'DEPARTMENT_ADMIN'
            ? 'Department admin'
            : user.role === 'SUPERVISOR'
              ? 'Supervisor'
              : 'Student profile'}
        </small>
      </span>
    </>
  );
  return user.role === 'DEPARTMENT_ADMIN' ? (
    <div className="account">{content}</div>
  ) : (
    <button
      className="account"
      aria-label="Profile"
      aria-current={page === 'Profile' ? 'page' : undefined}
      onClick={() => navigate('Profile')}
    >
      {content}
    </button>
  );
}

function Heading({ page, user }) {
  const student = user.role === 'STUDENT';
  const description = {
    Applications: student
      ? 'Track your submissions and read supervisor feedback.'
      : 'Review each team before making a decision.',
    Profile: student
      ? 'Your skills and interests shape your recommendations.'
      : 'Introduce your research to potential teams.',
    Team: 'Review invitations and build your team.',
    Topics: student
      ? 'Explore projects or compare matches for yourself and your team.'
      : 'Publish projects and manage your own topics.',
    Supervisors: 'Explore research interests, open topics and available places.',
  }[page];
  const art = ['Profile', 'Applications'].includes(page);
  return (
    <header className={art ? 'page-head illustrated' : 'page-head'}>
      <div>
        <span className="eyebrow">
          AITU / {student ? 'Student' : user.role === 'SUPERVISOR' ? 'Supervisor' : 'Department'}{' '}
          workspace
        </span>
        <h1>{page === 'Overview' ? 'Welcome, ' + user.full_name.split(' ')[0] : page}</h1>
        {description && <p>{description}</p>}
      </div>
      {art && <img src={'/art/' + page.toLowerCase() + '.svg'} alt="" />}
    </header>
  );
}

export default function App({ initial }) {
  const [session, setSession] = useState(initial.session || null);
  const [pendingLink, setPendingLink] = useState(initial.link);
  const [view, setView] = useState({ page: '', revision: 0 });
  function navigate(page, options = {}) {
    setView({ page, options, revision: 0 });
  }
  const [notice, setNotice] = useState(initial.notice || '');
  function logout(message) {
    setSession(null);
    navigate('');
    setNotice(message);
  }
  const api = useMemo(
    () =>
      createClient(
        session?.token,
        () => {
          setSession((current) => (current === session ? null : current));
          setNotice('Your session expired. Sign in again.');
        },
        (conflict) => {
          setView((current) =>
            current.page === view.page
              ? { ...current, revision: current.revision + 1, conflict }
              : current,
          );
        },
      ),
    [session, view.page],
  );
  if (!session)
    return (
      <Login
        notice={notice}
        pendingLink={pendingLink}
        onLogin={(value) => {
          navigate('');
          setPendingLink(null);
          setSession(value);
        }}
      />
    );
  const { user } = session;
  const menu = menus[user.role];
  const home = { STUDENT: 'Topics', SUPERVISOR: 'Applications', DEPARTMENT_ADMIN: 'Department' };
  const page = menu.includes(view.page) ? view.page : home[user.role];
  const Page = {
    Overview,
    Profile: user.role === 'SUPERVISOR' ? SupervisorProfile : Profile,
    Topics,
    Team,
    Applications,
    Department,
    Accounts,
    Supervisors,
    Catalogs,
    'Import CSV': ImportAccounts,
  }[page];
  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <span className="mark" aria-hidden="true">
            DC
          </span>
          Diploma Connect
        </div>
        <nav aria-label="Workspace">
          {menu
            .filter((name) => name !== 'Profile')
            .map((name) => (
              <button
                key={name}
                aria-current={page === name ? 'page' : undefined}
                onClick={() => navigate(name)}
              >
                <Icon name={name} />
                {name}
              </button>
            ))}
        </nav>
        <div className="sidebar-foot">
          <img src="/art/campus.svg" className="skyline" alt="" />
          <button className="leave" onClick={() => logout('')}>
            <Icon name="exit" />
            Sign out
          </button>
          <Account {...{ user, page, navigate }} />
        </div>
      </aside>
      <main>
        <Heading {...{ page, user }} />
        {view.conflict && (
          <div role="alert" className="conflict">
            {view.conflict.message} Review the latest data before trying again.
            <button className="quiet" onClick={() => setView({ ...view, conflict: null })}>
              Dismiss
            </button>
          </div>
        )}
        <Page
          key={page === 'Applications' ? page : page + view.revision}
          revision={view.revision}
          clearConflict={() => setView((current) => ({ ...current, conflict: null }))}
          api={api}
          user={user}
          navigate={navigate}
          options={view.options || {}}
          conflict={view.conflict}
        />
      </main>
    </div>
  );
}
