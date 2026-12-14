import React from 'react';
import { Action, Resource, Paged } from './ui';
import { Explanation } from './Discovery';

export function Team({ api, user }) {
  return <Resource load={signal => api('/teams/me', { optional:true, signal })}>{(team, refresh) => <>
    <section><h2>{team?.name || 'Create a team'}</h2>{team ? <>
      <p>{team.status} · {team.program?.name} · {team.members.filter(m => m.invitation_status === 'ACCEPTED').length} / {team.max_team_size} accepted</p>
      <ul>{team.members.map(m => <li key={m.id}>{m.full_name} · {m.role_in_team} · {m.invitation_status}</li>)}</ul>
    </> : <Action label="Create team" run={async data => {
      await api('/teams', { method:'POST', body:{ name:data.get('name').trim(), max_team_size:Number(data.get('size')) } }); refresh();
    }}><p>A team may apply with one accepted student. Members need the same department-confirmed program.</p>
      <label>Team name<input name="name" required maxLength="200"/></label><label>Maximum members<input type="number" name="size" min="1" max="3" defaultValue="3" required/></label></Action>}</section>
    <h2>Received invitations</h2><Paged api={api} path="/invitations?status=INVITED" empty="No pending invitations.">{inv => <>
      <h3>{inv.team_name}</h3><Action label="" run={async (_, decision) => {
        await api('/invitations/'+inv.id+'/'+decision, { method:'POST' }); refresh();
      }}><button value="accept">Accept</button><button className="quiet" value="decline">Decline</button></Action></>}</Paged>
    {(!team || (team.status === 'FORMING' && team.members.filter(m => m.invitation_status === 'ACCEPTED').length < team.max_team_size)) && <>
      <h2>Suggested teammates</h2><Paged api={api} path="/recommendations/teammates" empty="No eligible teammates found.">{item => <>
        <h3>{item.profile.full_name}</h3><p>{item.profile.primary_role} · {item.profile.program?.name}</p><Explanation item={item}/>
        {team?.leader_user_id === user.id && <Action label="Send invitation" run={async () => {
          await api('/teams/'+team.id+'/invitations', { method:'POST', body:{ user_id:item.profile.user_id } }); refresh();
        }}/>}</>}</Paged></>}
  </>}</Resource>;
}

export function Applications({ api, user }) {
  return <Paged api={api} path="/applications" empty="No applications yet.">{(app, refresh) => <>
    <h3>{app.topic_title}</h3><p>{app.team_name} · {app.status}</p><p>{app.justification}</p>
    {app.feedback && <p>Supervisor feedback: {app.feedback}</p>}
    {app.status === 'PENDING' && user.role === 'SUPERVISOR' && <Action label="" run={async (data, decision) => {
      const feedback = data.get('feedback').trim();
      if (decision === 'reject' && !feedback) throw new Error('Give the team a reason for rejection.');
      await api('/applications/'+app.id+'/'+decision, { method:'POST', body:{ feedback:feedback || null } }); refresh();
    }}><label>Feedback<textarea name="feedback" maxLength="20000"/></label><button value="approve">Approve</button><button className="quiet" value="reject">Reject</button></Action>}</>}</Paged>;
}

export function Department({ api }) {
  return <Resource load={signal => Promise.all([
    api('/admin/allocations/statistics', { signal }), api('/admin/supervisors', { signal }), api('/programs', { signal })
  ])}>{([stats, supervisors, programs], refresh) => <>
    <section><h2>Allocation overview</h2><p>{stats.allocated_students} allocated · {stats.unallocated_students} awaiting allocation · {stats.students_without_team} without a team</p></section>
    <section><h2>Confirm a study program</h2><Action label="Confirm program" run={data =>
      api('/admin/students/'+Number(data.get('id'))+'/program', { method:'PUT', body:{ program_id:Number(data.get('program')) } })
    }><label>Student user ID<input type="number" name="id" required min="1" max="2147483647"/></label>
    <label>Study program<select name="program" required defaultValue=""><option value="">Choose program</option>{programs.map(p => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</select></label></Action></section>
    <h2>Supervisor capacity</h2>{supervisors.map(s => <article key={s.supervisor_id}><h3>{s.full_name}</h3>
      <p>{s.approved_teams} approved · {s.pending_applications} pending · {s.remaining_teams} remaining</p>
      <Action label="Save limit" run={async data => {
        await api('/admin/supervisors/'+s.supervisor_id+'/quota', { method:'PUT', body:{ max_teams:Number(data.get('limit')) } }); refresh();
      }}><label>Team limit<input required name="limit" type="number" min={s.approved_teams} max="2147483647" defaultValue={s.max_teams}/></label></Action></article>)}
  </>}</Resource>;
}
