import React, { useState } from 'react';
import { Resource, Action } from './ui';
import { Issue } from './Access';

const catalogs = { programs: 'Study programs', skills: 'Skills', interests: 'Research interests' };

function EntryForm({ api, kind, item, refresh }) {
  const path = '/' + kind + (item ? '/' + item.id : '');
  return (
    <Action
      label={item ? 'Save changes' : 'Add entry'}
      run={async (data) => {
        const body = Object.fromEntries([...data].map(([k, v]) => [k, v.trim()]));
        await api(path, { method: item ? 'PUT' : 'POST', body });
        refresh();
      }}
    >
      <div className="field-grid">
        <label>
          Name
          <input
            name="name"
            defaultValue={item?.name}
            required
            maxLength={kind === 'programs' ? 200 : 100}
          />
        </label>
        {kind === 'programs' && (
          <label>
            Program code
            <input
              name="code"
              defaultValue={item?.code}
              maxLength="20"
              required
              pattern="[A-Za-z0-9][A-Za-z0-9_\-]*"
            />
          </label>
        )}
        {kind === 'skills' && (
          <label>
            Category
            <input name="category" defaultValue={item?.category} required maxLength="100" />
          </label>
        )}
      </div>
    </Action>
  );
}

export function Catalogs({ api }) {
  const [kind, setKind] = useState('programs');
  return (
    <>
      <div className="tabs">
        {Object.entries(catalogs).map(([key, title]) => (
          <button key={key} aria-pressed={key === kind} onClick={() => setKind(key)}>
            {title}
          </button>
        ))}
      </div>
      <Resource key={kind} load={(signal) => api('/' + kind, { signal })}>
        {(items, refresh) => (
          <>
            <section>
              <h2>New entry</h2>
              <EntryForm {...{ api, kind, refresh }} />
            </section>
            <section>
              <h2>
                {catalogs[kind]} · {items.length}
              </h2>
              {items.map((item) => (
                <details key={item.id}>
                  <summary>
                    {item.name}{' '}
                    {item.code || item.category ? '· ' + (item.code || item.category) : ''}
                  </summary>
                  <EntryForm {...{ api, kind, item, refresh }} />
                  {kind !== 'programs' && (
                    <details>
                      <summary>Delete entry</summary>
                      <Action
                        label="Confirm deletion"
                        run={async () => {
                          await api('/' + kind + '/' + item.id, { method: 'DELETE' });
                          refresh();
                        }}
                      >
                        <p>Remove “{item.name}” from this catalog?</p>
                      </Action>
                    </details>
                  )}
                </details>
              ))}
            </section>
          </>
        )}
      </Resource>
    </>
  );
}

function ImportedAccounts({ api, users }) {
  const [account, select] = useState(null);
  if (account) return <Issue api={api} account={account} close={() => select(null)} />;
  return (
    <section>
      <h2>Created {users.length} accounts</h2>
      <p>Verify each owner before sharing their individual activation code.</p>
      {users.map((user) => (
        <div className="person" key={user.id}>
          #{user.id} · {user.full_name} · {user.email}{' '}
          <button className="quiet" onClick={() => select(user)}>
            Activate account
          </button>
        </div>
      ))}
    </section>
  );
}

export function ImportAccounts({ api }) {
  const [role, setRole] = useState('STUDENT');
  const [review, setReview] = useState(null);
  const [users, setUsers] = useState(null);
  if (users)
    return (
      <>
        <ImportedAccounts {...{ api, users }} />
        <button className="quiet" onClick={() => setUsers(null)}>
          New import
        </button>
      </>
    );
  if (review)
    return (
      <section>
        <h2>Review {review.role.toLowerCase()} accounts</h2>
        <p>
          {review.valid_rows} valid · {review.invalid_rows} invalid · {review.total_rows} total
        </p>
        <div className="preview">
          {review.rows.map((row) => (
            <div className="person" key={row.row_number}>
              <strong>Row {row.row_number}</strong>{' '}
              {row.data && Object.values(row.data).filter(Boolean).join(' · ')}
              {row.errors.map((e, index) => (
                <p key={index}>
                  {e.field} · {e.message}
                </p>
              ))}
            </div>
          ))}
        </div>
        {review.can_import && review.confirmation_token ? (
          <Action
            label="Confirm import"
            run={async () => {
              const result = await api('/admin/imports/confirm?role=' + review.role, {
                method: 'POST',
                csv: review.csv,
                confirmation: review.confirmation_token,
              });
              setUsers(result.users);
              setReview(null);
            }}
          />
        ) : (
          <p>Fix the errors and upload a new file. No accounts have been created.</p>
        )}
        <button className="quiet" onClick={() => setReview(null)}>
          Choose another file
        </button>
      </section>
    );
  return (
    <section>
      <h2>Import accounts</h2>
      <Action
        label="Preview import"
        run={async (data) => {
          const file = data.get('file');
          if (!file.size || file.size > 1048576)
            throw new Error('Choose a non-empty CSV file up to 1 MiB.');
          let csv;
          try {
            csv = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
          } catch {
            throw new Error('Save the file as UTF-8 and try again.');
          }
          const preview = await api('/admin/imports/preview?role=' + role, { method: 'POST', csv });
          setReview({ ...preview, csv });
        }}
      >
        <label>
          Account type
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="STUDENT">Student</option>
            <option value="SUPERVISOR">Supervisor</option>
          </select>
        </label>
        <p>Use a UTF-8 CSV file up to 1 MiB and 500 accounts with this header</p>
        <code>
          {role === 'STUDENT'
            ? 'email,full_name,student_id,program_code,primary_role'
            : 'email,full_name,department'}
        </code>
        <label>
          CSV file
          <input type="file" key={role} accept=".csv,text/csv" name="file" required />
        </label>
      </Action>
    </section>
  );
}
