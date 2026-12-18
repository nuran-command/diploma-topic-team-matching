import React, { useState } from 'react';
import { Action, Resource, Paged } from './ui';
import { Explanation } from './Matching';

function StudentDetails({ profile }) {
  return (
    <>
      {profile.bio && <p>{profile.bio}</p>}
      <div className="tags">
        {profile.skills.map((skill) => (
          <span key={skill.skill_id}>
            {skill.name} · {skill.proficiency}/5
          </span>
        ))}
        {!profile.skills.length && 'No skills listed'}
      </div>
      <p className="meta">
        Interests · {profile.interests.map((i) => i.name).join(', ') || 'None listed'}
      </p>
    </>
  );
}

function TeamForm({ api, team, count, refresh }) {
  return (
    <Action
      label={team ? 'Save team' : 'Create team'}
      run={async (data) => {
        await api(team ? '/teams/' + team.id : '/teams', {
          method: team ? 'PUT' : 'POST',
          body: { name: data.get('name').trim(), max_team_size: Number(data.get('size')) },
        });
        refresh();
      }}
    >
      <div className="field-grid">
        <label>
          Team name
          <input name="name" required maxLength="200" defaultValue={team?.name} />
        </label>
        <label>
          Maximum members
          <input
            type="number"
            name="size"
            min={count || 1}
            max="3"
            defaultValue={team?.max_team_size ?? 3}
            required
          />
        </label>
      </div>
    </Action>
  );
}

export function Team({ api, user, navigate }) {
  return (
    <Resource load={(signal) => api('/teams/me', { optional: true, signal })}>
      {(team, refresh) => {
        const accepted = team?.members.filter((m) => m.invitation_status === 'ACCEPTED') || [];
        const forming = team?.status === 'FORMING';
        const leader = team?.leader_user_id === user.id;
        const hasRoom = forming && accepted.length < team.max_team_size;
        return (
          <>
            <section>
              <h2>{team?.name || 'Create a team'}</h2>
              {team ? (
                <>
                  <p className="meta">
                    {team.status} · {team.program?.name} · {accepted.length} / {team.max_team_size}{' '}
                    accepted
                  </p>
                  {team.members.map((m) => (
                    <div className="person" key={m.id}>
                      {m.full_name} · {m.role_in_team} · {m.invitation_status}
                      {m.user_id === team.leader_user_id && <strong> · Leader</strong>}
                    </div>
                  ))}
                  {forming && (
                    <button onClick={() => navigate('Topics', { mode: 'team' })}>
                      Topics for my team
                    </button>
                  )}
                  {forming && leader && (
                    <details>
                      <summary>Edit team</summary>
                      <TeamForm {...{ team, api, refresh }} count={accepted.length} />
                    </details>
                  )}
                </>
              ) : (
                <>
                  <p>
                    You can apply on your own or invite students from the same confirmed study
                    program.
                  </p>
                  <TeamForm {...{ api, refresh }} />
                </>
              )}
            </section>
            <h2>Received invitations</h2>
            <Paged api={api} path="/invitations?status=INVITED" empty="No pending invitations.">
              {(inv) => (
                <>
                  <h3>{inv.team_name}</h3>
                  <Action
                    label=""
                    run={async (_, decision) => {
                      await api('/invitations/' + inv.id + '/' + decision, { method: 'POST' });
                      refresh();
                    }}
                  >
                    <button value="accept" disabled={!!team}>
                      Accept
                    </button>
                    <button className="quiet" value="decline">
                      Decline
                    </button>
                  </Action>
                </>
              )}
            </Paged>
            {(!team || hasRoom) && (
              <>
                <h2>Suggested teammates</h2>
                <Paged
                  api={api}
                  path="/recommendations/teammates"
                  empty="No eligible teammates found."
                >
                  {(item) => {
                    const person = item.profile;
                    const previous = team?.members.find((m) => m.user_id === person.user_id);
                    return (
                      <>
                        <h3>{person.full_name}</h3>
                        <p className="meta">
                          {person.primary_role} · {person.program?.name}
                        </p>
                        <details>
                          <summary>Skills and interests</summary>
                          <StudentDetails profile={person} />
                        </details>
                        <Explanation item={item} />
                        {leader &&
                          (previous ? (
                            <p>Invitation status · {previous.invitation_status}</p>
                          ) : (
                            <Action
                              label="Send invitation"
                              run={async () => {
                                await api('/teams/' + team.id + '/invitations', {
                                  method: 'POST',
                                  body: { user_id: person.user_id },
                                });
                                refresh();
                              }}
                            />
                          ))}
                      </>
                    );
                  }}
                </Paged>
              </>
            )}
          </>
        );
      }}
    </Resource>
  );
}

function Review({ api, app, refresh }) {
  return (
    <Resource load={(signal) => api('/applications/' + app.id + '/team', { signal })}>
      {(team) => (
        <>
          <h4>
            Current team · {team.members.length} / {team.max_team_size}
          </h4>
          {team.members.map(({ profile, role_in_team, is_leader }) => (
            <div key={profile.user_id} className="person">
              <strong>{profile.full_name}</strong>
              {is_leader && <span className="leader">Leader</span>}
              <p className="meta">
                {role_in_team} · {profile.program?.name}
              </p>
              <StudentDetails profile={profile} />
            </div>
          ))}
          {app.status === 'PENDING' && (
            <Action
              label=""
              run={async (data, decision) => {
                const feedback = data.get('feedback').trim();
                if (decision === 'reject' && !feedback)
                  throw new Error('Give the team a reason for rejection.');
                await api('/applications/' + app.id + '/' + decision, {
                  method: 'POST',
                  body: { feedback: feedback || null },
                });
                refresh();
              }}
            >
              <label>
                Feedback
                <textarea
                  name="feedback"
                  maxLength="20000"
                  placeholder="Required if you reject this application"
                />
              </label>
              <button value="approve">Approve</button>
              <button className="quiet" value="reject">
                Reject
              </button>
            </Action>
          )}
        </>
      )}
    </Resource>
  );
}

function Application({ app, api, user, refresh, reopen }) {
  const [open, setOpen] = useState(reopen);
  return (
    <>
      <h3>{app.topic_title}</h3>
      <p className={'meta stage ' + app.status}>
        {app.team_name} · {app.status}
      </p>
      {user.role === 'STUDENT' && (
        <>
          {app.submitted_at && (
            <p className="meta">
              Submitted{' '}
              <time dateTime={app.submitted_at}>
                {new Date(app.submitted_at).toLocaleDateString('en-GB', {
                  day: 'numeric',
                  month: 'short',
                  year: 'numeric',
                })}
              </time>
            </p>
          )}
          {app.status !== 'WITHDRAWN' && (
            <ol className="timeline" aria-label="Application progress">
              <li>Submitted</li>
              <li aria-current={app.status === 'PENDING' ? 'step' : undefined}>
                Supervisor review
              </li>
              <li className={app.status === 'PENDING' ? 'waiting' : ''}>
                {app.status === 'PENDING'
                  ? 'Decision'
                  : app.status === 'APPROVED'
                    ? 'Approved'
                    : 'Rejected'}
              </li>
            </ol>
          )}
          <h4>Your statement</h4>
        </>
      )}
      <p>{app.justification}</p>
      {user.role === 'STUDENT' && app.status === 'PENDING' && (
        <p className="meta">Your team is locked while the supervisor reviews your application.</p>
      )}
      {app.feedback && <p>Supervisor feedback: {app.feedback}</p>}
      {user.role === 'SUPERVISOR' && (
        <>
          <button className="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? 'Hide team' : 'Review team'}
          </button>
          {open && <Review {...{ app, api, refresh }} />}
        </>
      )}
    </>
  );
}

export function Applications({
  api,
  user,
  conflict,
  revision: conflictRevision = 0,
  clearConflict,
}) {
  const [revision, setRevision] = useState(0);
  return (
    <>
      {user.role === 'SUPERVISOR' && (
        <Resource
          key={revision + conflictRevision}
          load={(signal) => api('/supervisors/me', { signal })}
        >
          {(s) => (
            <p className="meta">
              {s.approved_teams} approved · {s.remaining_teams} remaining
            </p>
          )}
        </Resource>
      )}
      <Paged
        revision={conflictRevision}
        api={api}
        path="/applications"
        empty="No applications yet."
      >
        {(app, refresh) => (
          <Application
            {...{ api, user, app }}
            refresh={() => {
              refresh();
              clearConflict?.();
              setRevision((v) => v + 1);
            }}
            reopen={!!conflict?.path.startsWith('/applications/' + app.id + '/')}
          />
        )}
      </Paged>
    </>
  );
}

export function Department({ api }) {
  return (
    <Resource
      load={(signal) =>
        Promise.all([
          api('/admin/allocations/statistics', { signal }),
          api('/admin/supervisors', { signal }),
          api('/programs', { signal }),
        ])
      }
    >
      {([stats, supervisors, programs], refresh) => (
        <>
          <section>
            <h2>Allocation overview</h2>
            <p>
              {stats.allocated_students} allocated · {stats.unallocated_students} awaiting
              allocation · {stats.students_without_team} without a team
            </p>
          </section>
          <section>
            <h2>Confirm a study program</h2>
            <Action
              label="Confirm program"
              run={(data) =>
                api('/admin/students/' + Number(data.get('id')) + '/program', {
                  method: 'PUT',
                  body: { program_id: Number(data.get('program')) },
                })
              }
            >
              <label>
                Student user ID
                <input type="number" name="id" required min="1" max="2147483647" />
              </label>
              <label>
                Study program
                <select name="program" required defaultValue="">
                  <option value="">Choose program</option>
                  {programs.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} · {p.name}
                    </option>
                  ))}
                </select>
              </label>
            </Action>
          </section>
          <h2>Supervisor capacity</h2>
          {supervisors.map((s) => (
            <article key={s.supervisor_id}>
              <h3>{s.full_name}</h3>
              <p>
                {s.approved_teams} approved · {s.pending_applications} pending · {s.remaining_teams}{' '}
                remaining
              </p>
              <progress
                aria-label="Approved teams"
                value={s.approved_teams}
                max={s.max_teams || 1}
              />
              <Action
                label="Save limit"
                run={async (data) => {
                  await api('/admin/supervisors/' + s.supervisor_id + '/quota', {
                    method: 'PUT',
                    body: { max_teams: Number(data.get('limit')) },
                  });
                  refresh();
                }}
              >
                <label>
                  Team limit
                  <input
                    required
                    name="limit"
                    type="number"
                    min={s.approved_teams}
                    max="2147483647"
                    defaultValue={s.max_teams}
                  />
                </label>
              </Action>
            </article>
          ))}
        </>
      )}
    </Resource>
  );
}
