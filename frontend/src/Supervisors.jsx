import React, { useState } from 'react';
import { Resource, Action, Paged } from './ui';
import { InterestFields } from './Criteria';

function SupervisorInfo({ person }) {
  return (
    <>
      <h3>{person.full_name}</h3>
      {person.department && <p className="meta">{person.department}</p>}
      {person.bio && <p>{person.bio}</p>}
      <div className="tags">
        {person.interests.map((i) => (
          <span key={i.id}>{i.name}</span>
        ))}
      </div>
      <p>
        {person.remaining_teams} of {person.max_teams} team places available ·{' '}
        {person.available_topics} open topics
      </p>
    </>
  );
}

export function SupervisorDetails({ api, id }) {
  return (
    <Resource load={(signal) => api('/supervisors/' + id, { signal })}>
      {(person) => (
        <div className="person">
          <SupervisorInfo person={person} />
        </div>
      )}
    </Resource>
  );
}

export function Supervisors({ api, navigate }) {
  const [query, setQuery] = useState('');
  const path = '/supervisors?' + query;
  return (
    <>
      <form
        className="search"
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          setQuery(new URLSearchParams(data).toString());
        }}
      >
        <label>
          Search supervisors
          <input type="search" maxLength="200" name="q" placeholder="Name or department" />
        </label>
        <label>
          <input type="checkbox" name="has_capacity" value="true" /> With capacity
        </label>
        <button>Search</button>
      </form>
      <Paged api={api} key={path} path={path} empty="No supervisors match this search.">
        {(person) => (
          <>
            <SupervisorInfo person={person} />
            <button className="quiet" onClick={() => navigate('Topics', { supervisor: person })}>
              View topics
            </button>
          </>
        )}
      </Paged>
    </>
  );
}

export function SupervisorProfile({ api }) {
  return (
    <Resource
      load={(signal) =>
        Promise.all([api('/supervisors/me', { signal }), api('/interests', { signal })])
      }
    >
      {([person, interests]) => (
        <section>
          <h2>Public profile</h2>
          <p>
            {person.approved_teams} of {person.max_teams} teams approved · {person.available_topics}{' '}
            open topics
          </p>
          <Action
            label="Save profile"
            run={(data) =>
              api('/supervisors/me', {
                method: 'PUT',
                body: {
                  department: data.get('department').trim() || null,
                  bio: data.get('bio').trim() || null,
                  interest_ids: data.getAll('interest').map(Number),
                },
              })
            }
          >
            <label>
              Department
              <input name="department" maxLength="200" defaultValue={person.department} />
            </label>
            <label>
              Bio
              <textarea name="bio" rows="5" maxLength="5000" defaultValue={person.bio} />
            </label>
            <InterestFields interests={interests} selected={person.interests} />
          </Action>
        </section>
      )}
    </Resource>
  );
}
