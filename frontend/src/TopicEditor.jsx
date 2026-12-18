import React from 'react';
import { Resource, Action } from './ui';
import { SkillFields, InterestFields, levels, roles } from './Criteria';

export function TopicEditor({ api, topic, finish, cancel }) {
  return (
    <Resource
      load={(signal) => Promise.all([api('/skills', { signal }), api('/interests', { signal })])}
    >
      {([skills, interests]) => (
        <Action
          label={topic ? 'Save changes' : 'Publish'}
          run={async (data) => {
            const body = {
              title: data.get('title').trim(),
              description: data.get('description').trim(),
              expected_deliverables: data.get('deliverables').trim(),
              max_team_size: Number(data.get('size')),
              required_roles: data.getAll('role'),
              prerequisites: levels(data, skills, 'min_proficiency'),
              interest_ids: data.getAll('interest').map(Number),
            };
            if (!body.title || !body.description || !body.expected_deliverables)
              throw new Error('Enter a title, description and deliverables.');
            const saved = await api(topic ? '/topics/' + topic.id : '/topics', {
              method: topic ? 'PUT' : 'POST',
              body,
            });
            finish(saved);
          }}
        >
          <div className="field-grid">
            <label>
              Title
              <input name="title" required maxLength="300" defaultValue={topic?.title} />
            </label>
            <label>
              Maximum team size
              <input
                name="size"
                type="number"
                min="1"
                max="3"
                defaultValue={topic?.max_team_size ?? 3}
                required
              />
            </label>
          </div>
          <label>
            Project description
            <textarea
              name="description"
              rows="3"
              required
              maxLength="20000"
              defaultValue={topic?.description}
            />
          </label>
          <label>
            Expected deliverables
            <textarea
              name="deliverables"
              rows="3"
              required
              maxLength="20000"
              defaultValue={topic?.expected_deliverables}
            />
          </label>
          <fieldset>
            <legend>Required roles</legend>
            <div className="choices">
              {roles.map((r) => (
                <label key={r}>
                  <input
                    type="checkbox"
                    name="role"
                    value={r}
                    defaultChecked={topic?.required_roles.includes(r)}
                  />{' '}
                  {r}
                </label>
              ))}
            </div>
          </fieldset>
          <SkillFields skills={skills} selected={topic?.prerequisites} minimum />
          <InterestFields interests={interests} selected={topic?.interests} />
          <button type="button" className="quiet" onClick={cancel}>
            Cancel
          </button>
        </Action>
      )}
    </Resource>
  );
}
