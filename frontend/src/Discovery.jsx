import React, { useState } from 'react';
import { Action, Paged, Resource } from './ui';
import { SkillFields, InterestFields, roles, levels } from './Criteria';
import { Explanation } from './Matching';
import { TopicEditor } from './TopicEditor';
import { SupervisorDetails } from './Supervisors';

export function Profile({ api, user }) {
  return (
    <Resource
      load={(signal) =>
        Promise.all([
          api('/profiles/me', { optional: true, signal }),
          api('/skills', { signal }),
          api('/interests', { signal }),
        ])
      }
    >
      {([profile, skills, interests]) => (
        <section className="profile-form">
          <h2>{user.full_name}</h2>
          <p>Study program: {profile?.program?.name || 'Awaiting department confirmation'}</p>
          <Action
            run={(data) =>
              api('/profiles/me', {
                method: 'PUT',
                body: {
                  student_id: data.get('student_id').trim(),
                  primary_role: data.get('role'),
                  bio: data.get('bio'),
                  gpa: profile?.gpa ?? null,
                  preferred_methodologies: data.get('methods').trim() || null,
                  skills: levels(data, skills, 'proficiency'),
                  interest_ids: data.getAll('interest').map(Number),
                },
              })
            }
          >
            <div className="field-grid">
              <label>
                Student ID
                <input
                  name="student_id"
                  required
                  maxLength="100"
                  defaultValue={profile?.student_id}
                />
              </label>
              <label>
                Development role
                <select name="role" defaultValue={profile?.primary_role}>
                  {roles.map((r) => (
                    <option key={r} value={r}>
                      {r === 'FULLSTACK' ? 'Full-stack developer' : r}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label>
              Bio
              <textarea name="bio" maxLength="5000" defaultValue={profile?.bio} />
            </label>
            <label>
              Preferred methodologies
              <input
                name="methods"
                maxLength="2000"
                defaultValue={profile?.preferred_methodologies}
              />
            </label>
            <SkillFields skills={skills} selected={profile?.skills} />
            <InterestFields interests={interests} selected={profile?.interests} />
          </Action>
        </section>
      )}
    </Resource>
  );
}

function Apply({ topic, team, api, user, navigate }) {
  if (!team) return <button onClick={() => navigate('Team')}>Create a team to apply</button>;
  if (team.status !== 'FORMING')
    return <p>Your team already has a pending or approved application.</p>;
  if (team.leader_user_id !== user.id)
    return <p>Only your team leader can submit an application.</p>;
  if (team.members.filter((m) => m.invitation_status === 'ACCEPTED').length > topic.max_team_size)
    return <p>This topic cannot accommodate your full team.</p>;
  return (
    <Action
      label="Submit application"
      run={async (data) => {
        const justification = data.get('reason').trim();
        if (!justification) throw new Error('Explain why this project suits your team.');
        await api('/teams/' + team.id + '/applications', {
          method: 'POST',
          body: { topic_id: topic.id, justification },
        });
        navigate('Applications');
      }}
    >
      <p>
        Applying as <strong>{team.name}</strong>. Submission locks your roster during review.
      </p>
      <label>
        Why is this topic suitable?
        <textarea name="reason" required maxLength="20000" />
      </label>
    </Action>
  );
}

function ManageTopic({ topic, api, refresh }) {
  const [action, setAction] = useState('');
  const cancel = () => setAction('');
  if (action === 'edit') return <TopicEditor {...{ api, topic, cancel }} finish={refresh} />;
  if (action === 'archive')
    return (
      <Action
        label="Confirm archive"
        run={async () => {
          await api('/topics/' + topic.id + '/archive', { method: 'POST' });
          refresh();
        }}
      >
        <p>
          Archive this topic? It will disappear from the available catalog. This cannot be undone.
        </p>
        <button type="button" className="quiet" onClick={cancel}>
          Cancel
        </button>
      </Action>
    );
  return (
    <>
      <button onClick={() => setAction('edit')}>Edit topic</button>
      <button className="quiet" onClick={() => setAction('archive')}>
        Archive
      </button>
    </>
  );
}

function TopicCard({ item, api, user, navigate, team, refresh, expanded = false }) {
  const topic = item.topic || item;
  const [open, setOpen] = useState(expanded);
  const [showPerson, setShowPerson] = useState(false);
  const student = user.role === 'STUDENT';
  const props = { topic, api, user, navigate };
  return (
    <>
      <div className="topic-emblem" aria-hidden="true">
        <svg
          viewBox="0 0 32 32"
          width="28"
          height="28"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.1"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path
            d={
              [
                'M3 10l13-6 13 6-13 6zM3 16l13 6 13-6M3 22l13 6 13-6',
                'M11 9l-7 7 7 7m10-14 7 7-7 7M18 5l-4 22',
                'M4 27h24M7 22V12m9 10V5m9 17v-7',
              ][topic.id % 3]
            }
          />
        </svg>
      </div>
      <h3>{topic.title}</h3>
      <p className="meta">
        {topic.supervisor.full_name} · {topic.status.toLowerCase()} · Up to {topic.max_team_size}{' '}
        students
      </p>
      <p>{topic.description}</p>
      <div className="tags">
        {topic.interests.map((i) => (
          <span key={i.id}>{i.name}</span>
        ))}
      </div>
      {item.topic && <Explanation item={item} team={team} />}
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary>Project details</summary>
        <h4>Expected deliverables</h4>
        <p>{topic.expected_deliverables}</p>
        <p>
          Required skills ·{' '}
          {topic.prerequisites.map((s) => s.name + ' (' + s.min_proficiency + '/5)').join(', ') ||
            'None listed'}
        </p>
        <p>Roles · {topic.required_roles.join(', ') || 'Any'}</p>
        <p>Supervisor capacity remaining · {topic.supervisor.remaining_teams}</p>
        {student && (
          <>
            <button
              className="link"
              aria-expanded={showPerson}
              onClick={() => setShowPerson(!showPerson)}
            >
              {showPerson ? 'Hide supervisor' : 'About supervisor'}
            </button>
            {showPerson && <SupervisorDetails api={api} id={topic.supervisor_id} />}
            {open &&
              topic.status === 'AVAILABLE' &&
              (team ? (
                <Apply {...props} team={team} />
              ) : (
                <Resource load={(signal) => api('/teams/me', { optional: true, signal })}>
                  {(current) => <Apply {...props} team={current} />}
                </Resource>
              ))}
          </>
        )}
      </details>
      {!student && topic.supervisor_id === user.id && topic.status === 'AVAILABLE' && (
        <ManageTopic {...{ api, topic, refresh }} />
      )}
    </>
  );
}

function TeamTopics({ api, user, navigate }) {
  return (
    <Resource load={(signal) => api('/teams/me', { optional: true, signal })}>
      {(team) => {
        if (!team)
          return (
            <section>
              <p>Create a team or accept an invitation to see team matches.</p>
              <button onClick={() => navigate('Team')}>Go to team</button>
            </section>
          );
        if (team.status !== 'FORMING')
          return (
            <section>
              Team matches are available while your team is forming. Current status · {team.status}
            </section>
          );
        const members = team.members.filter((m) => m.invitation_status === 'ACCEPTED');
        if (!members.some((m) => m.user_id === user.id))
          return <p>Only accepted team members can see matches.</p>;
        return (
          <>
            <p>
              <strong>{team.name}</strong> · Ranked for {members.map((m) => m.full_name).join(', ')}
            </p>
            <Paged
              api={api}
              path={'/recommendations/teams/' + team.id + '/topics'}
              empty="No topics match this team."
            >
              {(item) => <TopicCard {...{ api, user, navigate, item, team }} />}
            </Paged>
          </>
        );
      }}
    </Resource>
  );
}

export function Topics({ api, user, navigate, options = {}, conflict }) {
  const staff = user.role === 'SUPERVISOR';
  const [mode, setMode] = useState(staff ? 'mine' : options.mode || 'catalog');
  const [supervisor, setSupervisor] = useState(options.supervisor);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('AVAILABLE');
  const [creating, setCreating] = useState(staff && !!options.create);
  const [selected, setSelected] = useState(options.topic?.id);
  const [filters, setFilters] = useState({});
  const [showFilters, setShowFilters] = useState(false);
  const [published, setPublished] = useState(null);
  const mine = mode === 'mine';
  const modes = staff
    ? [
        ['mine', 'My topics'],
        ['catalog', 'All topics'],
      ]
    : [
        ['catalog', 'All topics'],
        ['personal', 'My matches'],
        ['team', 'Topics for my team'],
      ];
  function switchMode(value) {
    setMode(value);
    setSelected(null);
    setFilters({});
    setShowFilters(false);
    setQuery('');
    setStatus('AVAILABLE');
    setSupervisor(null);
    setPublished(null);
    setCreating(false);
  }
  if (creating)
    return (
      <section>
        <h2>Publish a topic</h2>
        <TopicEditor
          api={api}
          cancel={() => setCreating(false)}
          finish={(saved) => {
            switchMode('mine');
            setPublished(saved);
          }}
        />
      </section>
    );
  if (selected)
    return (
      <>
        <button className="link" onClick={() => setSelected(null)}>
          ← Back to topics
        </button>
        <Resource load={(signal) => api('/topics/' + selected, { signal })}>
          {(item) => (
            <article>
              <TopicCard {...{ api, user, navigate, item }} expanded />
            </article>
          )}
        </Resource>
      </>
    );
  const params = new URLSearchParams({ q: query, status, ...filters });
  if (mine || supervisor) params.set('supervisor_id', mine ? user.id : supervisor.supervisor_id);
  const path = mode === 'personal' ? '/recommendations/topics' : '/topics?' + params;
  return (
    <>
      {conflict?.topicId && (
        <Resource
          load={(signal) =>
            Promise.all([
              api('/teams/me', { optional: true, signal }),
              api('/applications?status=PENDING', { signal }),
              api('/topics/' + conflict.topicId, { signal }),
            ])
          }
        >
          {([team, apps, topic]) => (
            <section>
              <h2>{topic.title}</h2>
              <p>
                {team?.name || 'No team'} · {team?.status} · {topic.supervisor.remaining_teams} team
                places remaining
              </p>
              {apps.items.map((app) => (
                <p key={app.id}>
                  {app.topic_title} · {app.status}
                </p>
              ))}
              <button onClick={() => navigate('Applications')}>View applications</button>
            </section>
          )}
        </Resource>
      )}
      <div className="toolbar">
        <div className="tabs" role="group" aria-label="Topic view">
          {modes.map(([value, label]) => (
            <button key={value} aria-pressed={mode === value} onClick={() => switchMode(value)}>
              {label}
            </button>
          ))}
        </div>
        {staff && <button onClick={() => setCreating(true)}>Publish a topic</button>}
      </div>
      {published && <p role="status">Published “{published.title}”.</p>}
      {supervisor && (
        <p>
          Topics by <strong>{supervisor.full_name}</strong>{' '}
          <button className="quiet" onClick={() => switchMode('catalog')}>
            Clear supervisor
          </button>
        </p>
      )}
      {(mine || mode === 'catalog') && (
        <form
          key={mode + supervisor?.supervisor_id}
          className="search"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(new FormData(e.currentTarget).get('query').trim());
            setPublished(null);
          }}
        >
          <label>
            Search topics
            <input name="query" type="search" maxLength="300" placeholder="Title or description" />
          </label>
          {mine && (
            <label>
              Topic status
              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPublished(null);
                }}
              >
                <option value="AVAILABLE">Available</option>
                <option value="ALLOCATED">Allocated</option>
                <option value="ARCHIVED">Archived</option>
              </select>
            </label>
          )}
          <button>Search</button>
          <button
            type="button"
            className="quiet"
            aria-expanded={showFilters}
            onClick={() => setShowFilters(!showFilters)}
          >
            Filters {Object.keys(filters).length || ''}
          </button>
        </form>
      )}
      {showFilters && (
        <Resource
          load={(signal) =>
            Promise.all([api('/skills', { signal }), api('/interests', { signal })])
          }
        >
          {([skills, interests]) => (
            <div className="search">
              {[
                ['skill_ids', 'Skill', skills],
                ['interest_ids', 'Interest', interests],
                ['required_roles', 'Role', roles.map((name) => ({ name, id: name }))],
              ].map(([key, label, list]) => (
                <label key={key}>
                  {label}
                  <select
                    value={filters[key] || ''}
                    onChange={(e) => {
                      const next = { ...filters };
                      if (e.target.value) next[key] = e.target.value;
                      else delete next[key];
                      setFilters(next);
                    }}
                  >
                    <option value="">Any</option>
                    {list.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
              <button className="quiet" onClick={() => setFilters({})}>
                Clear filters
              </button>
            </div>
          )}
        </Resource>
      )}
      {mode === 'team' ? (
        <TeamTopics {...{ api, user, navigate }} />
      ) : (
        <Paged key={path} api={api} path={path} empty="No topics found.">
          {(item, refresh) => <TopicCard {...{ api, user, navigate, item, refresh }} />}
        </Paged>
      )}
    </>
  );
}
