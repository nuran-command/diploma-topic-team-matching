import React, { useState } from 'react';
import { Action, Paged, Resource } from './ui';

const roles = ['FRONTEND', 'BACKEND', 'FULLSTACK', 'ML', 'MOBILE'];

export function Profile({ api }) {
  return <Resource load={signal => Promise.all([
    api('/profiles/me', { optional: true, signal }), api('/skills', { signal }), api('/interests', { signal })
  ])}>{([profile, skills, interests]) => <section><h2>Student profile</h2>
    <p>Study program: {profile?.program?.name || 'Awaiting department confirmation'}</p>
    <Action run={data => api('/profiles/me', { method: 'PUT', body: {
      student_id: data.get('student_id').trim(), primary_role: data.get('role'),
      bio: data.get('bio'), gpa: profile?.gpa ?? null, preferred_methodologies: profile?.preferred_methodologies ?? null,
      skills: skills.filter(s => data.get('skill'+s.id)).map(s => ({ skill_id:s.id, proficiency:Number(data.get('skill'+s.id)) })),
      interest_ids: data.getAll('interest').map(Number),
    } })}><label>Student ID<input name="student_id" required maxLength="100" defaultValue={profile?.student_id}/></label>
    <label>Development role<select name="role" defaultValue={profile?.primary_role}>{roles.map(r => <option key={r}>{r}</option>)}</select></label>
    <label>Bio<textarea name="bio" maxLength="5000" defaultValue={profile?.bio}/></label>
    <details open><summary>Skills and proficiency</summary>{skills.map(s => <label key={s.id}>{s.name}<select name={'skill'+s.id} defaultValue={profile?.skills.find(v => v.skill_id === s.id)?.proficiency || ''}>
      <option value="">Not selected</option>{[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}</select></label>)}</details>
    <details open><summary>Research interests</summary>{interests.map(i => <label key={i.id}><input type="checkbox" name="interest" value={i.id} defaultChecked={profile?.interests.some(v => v.id === i.id)}/> {i.name}</label>)}</details>
    </Action></section>}</Resource>;
}

export function Explanation({ item }) {
  const why = item.explainability;
  return <details><summary>Match score · {item.score} / 100</summary>
    <p>Score contributions: skills {why.contributions.skill_score}, interests {why.contributions.interest_score}, role coverage {why.contributions.role_balance_score}.</p>
    {[...why.reasons, ...why.warnings].map((value,i) => <p key={i}>{value}</p>)}
    {why.prerequisite_gaps.length > 0 && <p>Suggested skills to develop: {why.prerequisite_gaps.join(', ')}</p>}
  </details>;
}

function Apply({ topic, api, user, navigate }) {
  return <Resource load={signal => api('/teams/me', { optional:true, signal })}>{team => {
    if (!team) return <button onClick={() => navigate('Team')}>Create a team to apply</button>;
    if (team.status !== 'FORMING' || team.leader_user_id !== user.id) return <p>Only the leader of a forming team can submit.</p>;
    return <Action label="Submit application" run={async data => {
      await api('/teams/'+team.id+'/applications', { method:'POST', body:{ topic_id:topic.id, justification:data.get('reason').trim() } });
      navigate('Applications');
    }}><p>Applying as {team.name}. Submission locks your roster during review.</p><label>Why is this topic suitable?<textarea name="reason" required maxLength="20000"/></label></Action>;
  }}</Resource>;
}

function TopicCard({ item, api, user, navigate }) {
  const topic = item.topic || item;
  const [open, setOpen] = useState(false);
  return <><h3>{topic.title}</h3><p>{topic.supervisor.full_name} · {topic.status.toLowerCase()}</p>
    <p>{topic.description}</p>{item.topic && <Explanation item={item}/>}
    <details onToggle={e => setOpen(e.currentTarget.open)}><summary>Project details</summary>
    <h4>Expected deliverables</h4><p>{topic.expected_deliverables}</p>
    <p>Team size: 1–{topic.max_team_size}. Supervisor capacity remaining: {topic.supervisor.remaining_teams}.</p>
    <p>Suggested skills: {topic.prerequisites.map(s => s.name+' ('+s.min_proficiency+'/5)').join(', ') || 'None listed'}</p>
    <p>Roles: {topic.required_roles.join(', ') || 'Any'}</p>
    {open && user.role === 'STUDENT' && <Apply {...{topic,api,user,navigate}}/>}</details></>;
}

function CreateTopic({ api, refresh }) {
  return <details><summary>Publish a topic</summary><Action label="Publish" run={async data => {
    await api('/topics', { method:'POST', body:{
      title:data.get('title'), description:data.get('description'), expected_deliverables:data.get('deliverables'),
      max_team_size:Number(data.get('size')), required_roles:data.getAll('role'),
    } }); refresh();
  }}><label>Title<input name="title" required maxLength="300"/></label>
    <label>Project description<textarea required name="description" maxLength="20000"/></label>
    <label>Expected deliverables<textarea required name="deliverables" maxLength="20000"/></label>
    <label>Maximum team size<input type="number" name="size" min="1" max="3" defaultValue="3" required/></label>
    {roles.map(r => <label key={r}><input type="checkbox" name="role" value={r}/> {r}</label>)}</Action></details>;
}

export function Topics({ api, user, navigate }) {
  const [query, search] = useState('');
  const [ranked, rank] = useState(false);
  const [version, setVersion] = useState(0);
  const path = ranked ? '/recommendations/topics' : '/topics?q='+encodeURIComponent(query);
  return <>{user.role === 'SUPERVISOR' && <CreateTopic key={version} api={api} refresh={() => setVersion(version+1)}/>}
    {user.role === 'STUDENT' && <label><input type="checkbox" checked={ranked} onChange={e => rank(e.target.checked)}/> Show my ranked matches</label>}
    {!ranked && <form onSubmit={e => { e.preventDefault(); search(new FormData(e.currentTarget).get('query').trim()); }}><label>Search available topics<input type="search" name="query"/></label><button>Search</button></form>}
    <Paged key={path+version} api={api} path={path} empty="No topics found.">{item => <TopicCard {...{item,api,user,navigate}}/>}</Paged></>;
}
