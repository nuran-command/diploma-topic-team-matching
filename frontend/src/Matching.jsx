import React from 'react';

const points = new Intl.NumberFormat('en', { maximumFractionDigits: 2 });
function TeamEvidence({ why, team, topic }) {
  const names = new Map(
    team.members
      .filter((m) => m.invitation_status === 'ACCEPTED')
      .map((m) => [m.user_id, m.full_name]),
  );
  const skills = new Map(topic.prerequisites.map((s) => [s.skill_id, s.name]));
  return (
    <div className="evidence">
      <p>Covered roles · {why.covered_roles.join(', ') || 'None'}</p>
      <p>Missing roles · {why.missing_roles.join(', ') || 'None'}</p>
      <p>Skill gaps · {why.prerequisite_gaps.join(', ') || 'None'}</p>
      <strong>Highest skill levels on this team</strong>
      {why.skill_sources.length ? (
        <ul>
          {why.skill_sources.map((s) => (
            <li key={s.skill_id}>
              {skills.get(s.skill_id) || 'Skill #' + s.skill_id} · {s.proficiency}/5 ·{' '}
              {s.user_ids.map((id) => names.get(id) || 'Member #' + id).join(', ')}
            </li>
          ))}
        </ul>
      ) : (
        <p>No matching skills yet.</p>
      )}
    </div>
  );
}

export function Explanation({ item, team }) {
  const why = item.explainability;
  const criteria = [
    ['Skills', 'skill_score'],
    ['Interests', 'interest_score'],
    ['Roles', 'role_balance_score'],
  ];
  return (
    <details>
      <summary>Match score · {points.format(item.score)} / 100</summary>
      <div className="scores">
        {criteria.map(([name, key]) => (
          <div key={key}>
            {name} {why.weights && <small>({Math.round(why.weights[key] * 100)}%)</small>}
            <strong>{points.format(why.contributions[key])} pts</strong>
          </div>
        ))}
      </div>
      {why.matched_skills?.length > 0 && <p>Matched skills · {why.matched_skills.join(', ')}</p>}
      {why.matched_interests?.length > 0 && (
        <p>Shared interests · {why.matched_interests.join(', ')}</p>
      )}
      {why.newly_covered_roles?.length > 0 && (
        <p>Additional roles · {why.newly_covered_roles.join(', ')}</p>
      )}
      {team ? (
        <TeamEvidence why={why} team={team} topic={item.topic} />
      ) : (
        why.prerequisite_gaps.length > 0 && (
          <p>Skills to develop · {why.prerequisite_gaps.join(', ')}</p>
        )
      )}
      {[...why.reasons, ...why.warnings].map((v, i) => (
        <p key={i}>{v}</p>
      ))}
    </details>
  );
}
