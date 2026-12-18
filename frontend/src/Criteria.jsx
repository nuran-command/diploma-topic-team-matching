import React from 'react';

export const roles = ['FRONTEND', 'BACKEND', 'FULLSTACK', 'ML', 'MOBILE'];

export function InterestFields({ interests, selected = [] }) {
  return (
    <fieldset>
      <legend>Research interests</legend>
      <div className="choices">
        {interests.map((i) => (
          <label key={i.id}>
            <input
              type="checkbox"
              name="interest"
              value={i.id}
              defaultChecked={selected.some((v) => v.id === i.id)}
            />{' '}
            {i.name}
          </label>
        ))}
      </div>
      {!interests.length && <p>No interests in the catalog.</p>}
    </fieldset>
  );
}

export function SkillFields({ skills, selected = [], minimum = false }) {
  const [values, setValues] = React.useState({});
  return (
    <fieldset>
      <legend>{minimum ? 'Prerequisites · minimum level' : 'Skills and proficiency'}</legend>
      <div className="levels">
        {skills.map((s) => {
          const skill = selected.find((v) => v.skill_id === s.id);
          const value = values[s.id] ?? skill?.min_proficiency ?? skill?.proficiency ?? '';
          return (
            <label key={s.id}>
              {s.name}
              <span className="level-meter" aria-hidden="true">
                {[1, 2, 3, 4, 5].map((n) => (
                  <i key={n} className={value >= n ? 'filled' : ''} />
                ))}
              </span>
              <select
                name={'skill' + s.id}
                value={value}
                onChange={(e) => setValues({ ...values, [s.id]: e.target.value })}
              >
                <option value="">{minimum ? 'Optional' : '—'}</option>
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n}/5
                  </option>
                ))}
              </select>
            </label>
          );
        })}
      </div>
      {!skills.length && <p>No skills in the catalog.</p>}
    </fieldset>
  );
}

export function levels(data, skills, key) {
  return skills
    .filter((s) => data.get('skill' + s.id))
    .map((s) => ({ skill_id: s.id, [key]: Number(data.get('skill' + s.id)) }));
}
