import React, { useState, useMemo } from 'react';
import { createClient } from './api';
import { Login, Accounts } from './Access';
import { Profile, Topics } from './Discovery';
import { Team, Applications, Department } from './Workflow';
import './style.css';

const menus = {
  STUDENT: ['Topics', 'Profile', 'Team', 'Applications'],
  SUPERVISOR: ['Applications', 'Topics'],
  DEPARTMENT_ADMIN: ['Department', 'Accounts'],
};

export default function App() {
  const [session, setSession] = useState(null);
  const [active, navigate] = useState('');
  const [notice, setNotice] = useState('');
  function logout(message) {
    setSession(null);
    navigate('');
    setNotice(message);
  }
  const api = useMemo(
    () =>
      createClient(session?.token, () => {
        setSession((current) => (current === session ? null : current));
        setNotice('Your session expired. Sign in again.');
      }),
    [session],
  );
  if (!session)
    return (
      <Login
        notice={notice}
        onLogin={(value) => {
          navigate('');
          setSession(value);
        }}
      />
    );
  const { user } = session;
  const menu = menus[user.role];
  const page = menu.includes(active) ? active : menu[0];
  const Page = { Profile, Topics, Team, Applications, Department, Accounts }[
    page
  ];
  return (
    <div className="shell">
      <aside>
        <strong>AITU / Diploma projects</strong>
        <nav aria-label="Workspace">
          {menu.map((name) => (
            <button
              key={name}
              aria-current={page === name ? 'page' : undefined}
              onClick={() => navigate(name)}
            >
              {name}
            </button>
          ))}
        </nav>
        <button onClick={() => logout('')}>Sign out</button>
      </aside>
      <main>
        <header>
          {user.full_name} · {user.role.toLowerCase().replaceAll('_', ' ')}
        </header>
        <h1>{page}</h1>
        <Page key={page} api={api} user={user} navigate={navigate} />
      </main>
    </div>
  );
}
