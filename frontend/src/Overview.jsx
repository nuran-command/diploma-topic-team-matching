import React from 'react';
import { Resource } from './ui';

function Metrics({ items, navigate }) {
  return (
    <div className="overview-grid">
      {items.map(([label, value, page, options]) => (
        <button key={label} onClick={() => navigate(page, options)}>
          {label}
          <strong>{value}</strong>
        </button>
      ))}
    </div>
  );
}

function StudentOverview({ api, navigate }) {
  async function load(signal) {
    const [profile, team, applications] = await Promise.all([
      api('/profiles/me', { optional: true, signal }),
      api('/teams/me', { optional: true, signal }),
      api('/applications?limit=1', { signal }),
    ]);
    const matches = profile ? await api('/recommendations/topics?limit=2', { signal }) : null;
    return { profile, team, applications, matches };
  }
  return (
    <Resource load={load}>
      {({ profile, team, applications, matches }) => {
        const count = team?.members.filter((m) => m.invitation_status === 'ACCEPTED').length;
        const [next, action, page, options] = !profile
          ? ['Tell us about your skills and interests', 'Set up profile', 'Profile']
          : !team
            ? ['Start a team or accept an invitation', 'Find teammates', 'Team']
            : team.status === 'FORMING'
              ? ['See which topics fit your team', 'Compare matches', 'Topics', { mode: 'team' }]
              : ['Check the status of your application', 'View applications', 'Applications'];
        return (
          <>
            <Metrics
              navigate={navigate}
              items={[
                [
                  'Study program',
                  profile?.program?.code || profile?.program?.name || 'Pending',
                  'Profile',
                ],
                ['Recommended topics', matches?.total ?? '—', 'Topics', { mode: 'personal' }],
                ['Team members', team ? count + ' / ' + team.max_team_size : 'No team', 'Team'],
                ['Applications', applications.total, 'Applications'],
              ]}
            />
            <section className="next-step">
              <div>
                <span className="eyebrow">Next step</span>
                <h2>{next}</h2>
              </div>
              <img src="/art/applications.svg" alt="" />
              <button onClick={() => navigate(page, options)}>{action}</button>
            </section>
            <div className="toolbar">
              <h2>Recommended for you</h2>
              <button className="link" onClick={() => navigate('Topics')}>
                Explore all topics →
              </button>
            </div>
            {!matches?.items.length && (
              <p>
                {profile
                  ? 'No matches yet. Check the catalog for open topics.'
                  : 'Complete your profile to get recommendations.'}
              </p>
            )}
            <div className="recommendations">
              {matches?.items.map(({ topic, score }) => (
                <article key={topic.id}>
                  <div className="tags">
                    <span>{Math.round(score)}% match</span>
                  </div>
                  <h3>{topic.title}</h3>
                  <p className="meta">{topic.supervisor.full_name}</p>
                  <p>{topic.description}</p>
                  <button className="link" onClick={() => navigate('Topics', { topic })}>
                    View topic →
                  </button>
                </article>
              ))}
            </div>
          </>
        );
      }}
    </Resource>
  );
}

function SupervisorOverview({ api, navigate }) {
  return (
    <Resource
      load={(signal) =>
        Promise.all([
          api('/supervisors/me', { signal }),
          api('/applications?status=PENDING&limit=3', { signal }),
        ])
      }
    >
      {([person, pending]) => (
        <>
          <Metrics
            navigate={navigate}
            items={[
              ['Open topics', person.available_topics, 'Topics'],
              ['Pending reviews', pending.total, 'Applications'],
              ['Teams approved', person.approved_teams, 'Profile'],
              ['Remaining places', person.remaining_teams, 'Profile'],
            ]}
          />
          <section>
            <div className="toolbar">
              <h2>Supervision capacity</h2>
              <button onClick={() => navigate('Topics', { create: true })}>Publish a topic</button>
            </div>
            <p>
              {person.approved_teams} of {person.max_teams} team places filled
            </p>
            <progress
              aria-label="Team places filled"
              value={person.approved_teams}
              max={person.max_teams || 1}
            />
          </section>
          <h2>Pending applications</h2>
          {!pending.total && <p>Your review queue is empty.</p>}
          {pending.items.map((app) => (
            <article key={app.id}>
              <h3>{app.topic_title}</h3>
              <p>{app.team_name}</p>
            </article>
          ))}
          <button onClick={() => navigate('Applications')}>Review applications</button>
        </>
      )}
    </Resource>
  );
}

export function Overview(props) {
  return props.user.role === 'STUDENT' ? (
    <StudentOverview {...props} />
  ) : (
    <SupervisorOverview {...props} />
  );
}
