import React, { useState } from 'react';
import { MicrosoftButton, sessionFromToken } from './Entra';
import { createClient } from './api';
import { Action, Resource } from './ui';

function Password({ label, name, current = false }) {
  const [visible, show] = useState(false);
  return (
    <div className="secret">
      <label htmlFor={name}>{label}</label>
      <div>
        <input
          id={name}
          name={name}
          type={visible ? 'text' : 'password'}
          required
          minLength={8}
          maxLength={72}
          autoComplete={current ? 'current-password' : 'new-password'}
        />
        <button
          type="button"
          className="link"
          aria-label={(visible ? 'Hide ' : 'Show ') + label.toLowerCase()}
          onClick={() => show(!visible)}
        >
          {visible ? 'Hide' : 'Show'}
        </button>
      </div>
    </div>
  );
}

export function Login({ onLogin, notice, pendingLink }) {
  const [link, setLink] = useState(pendingLink);
  const [first, setFirst] = useState(false);
  const [message, setMessage] = useState(notice);
  const api = createClient();
  async function submit(data) {
    const password = data.get('password');
    if (new TextEncoder().encode(password).length > 72)
      throw new Error('Use at most 72 UTF-8 bytes for your password.');
    if (first) {
      if (password !== data.get('repeat')) throw new Error('The passwords do not match.');
      const token = data.get('code').trim();
      if (!/^[A-Za-z0-9_-]{43}$/.test(token))
        throw new Error('Paste the full 43-character code from your department.');
      if (token === password) throw new Error('Choose a password different from your code.');
      await api('/auth/activate', {
        method: 'POST',
        body: { token, password },
      });
      setMessage('Password set. Sign in with your university email and new password.');
      setFirst(false);
      return;
    }
    const email = data.get('email').trim();
    const { access_token } = await api(link ? '/auth/entra/link' : '/auth/login', {
      method: 'POST',
      body: { email, password, ...(link && { proof: link.proof }) },
    });
    onLogin(await sessionFromToken(access_token));
  }
  return (
    <main className="entry">
      <div className="campus">
        <div className="brand">
          <span className="mark" aria-hidden="true">
            DC
          </span>{' '}
          Diploma Connect
        </div>
        <div className="project-title">
          Your diploma
          <br />
          project starts here.
        </div>
        <p>Explore topics, form your team and follow your application at Astana IT University.</p>
        <img className="campus-art" src="/art/aitu-campus.jpg" alt="" fetchpriority="high" />
      </div>
      <div className="entry-panel">
        <div className="credentials">
          <small className="eyebrow">ASTANA IT UNIVERSITY</small>
          <h1>{first ? 'Set your password' : link ? 'Link your account' : 'Sign in'}</h1>
          {first ? (
            <p>Paste the code your department sent you. It expires after 30 minutes.</p>
          ) : link ? (
            <p>
              Connect <strong>{link.account}</strong> to your activated Diploma Connect account.
              Confirm your university email and Diploma Connect password once.
            </p>
          ) : (
            <MicrosoftButton />
          )}
          {message && (
            <p className="note" role="status">
              {message}
            </p>
          )}
          <Action
            key={link ? 'link' : String(first)}
            run={submit}
            label={first ? 'Set password' : link ? 'Link and sign in' : 'Sign in'}
          >
            {first ? (
              <label>
                One-time code
                <input
                  name="code"
                  required
                  autoComplete="one-time-code"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder="Paste your code"
                />
              </label>
            ) : (
              <label>
                University email
                <input
                  name="email"
                  type="email"
                  required
                  autoComplete="username"
                  placeholder="name@astanait.edu.kz"
                />
              </label>
            )}
            <Password
              label={first ? 'New password' : 'Password'}
              name="password"
              current={!first}
            />
            {first && (
              <>
                <small>8–72 characters, up to 72 UTF-8 bytes.</small>
                <Password label="Confirm password" name="repeat" />
              </>
            )}
          </Action>
          <div className="first-link">
            {!first && !link && 'First time here? '}
            <button
              className="link"
              onClick={() => {
                setMessage('');
                if (link) setLink(null);
                else setFirst(!first);
              }}
            >
              {first || link ? 'Back to sign in' : 'Use a one-time code'}
            </button>
          </div>
          <details>
            <summary>Need help signing in?</summary>
            <p>
              Activate your account before connecting Microsoft Entra ID. Contact your department if
              your code expired, you lost your password or your account shows the wrong role.
            </p>
          </details>
        </div>
      </div>
    </main>
  );
}

export function Issue({ api, account, close }) {
  const [issued, setIssued] = useState(null);
  const [hint, setHint] = useState('');
  if (issued)
    return (
      <section>
        <h2>One-time code</h2>
        <p>
          {account.email || 'User #' + issued.user_id} · Expires{' '}
          {new Date(issued.expires_at).toLocaleString()}
        </p>
        <label>
          Share privately with the verified account owner
          <input readOnly value={issued.activation_token} onFocus={(e) => e.target.select()} />
        </label>
        <button
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(issued.activation_token);
              setHint('Copied.');
            } catch {
              setHint('Select the code and copy it manually.');
            }
          }}
        >
          Copy code
        </button>
        <button className="quiet" onClick={close}>
          Done
        </button>
        <span role="status">{hint}</span>
      </section>
    );
  return (
    <section>
      <h2>{account.id ? 'Account created' : 'Issue a replacement code'}</h2>
      {account.id && (
        <p>
          {account.full_name} · {account.email} · User #{account.id}
        </p>
      )}
      {account.role === 'SUPERVISOR' && (
        <p>Set the new supervisor’s team limit in Department before accepting applications.</p>
      )}
      <p>Once you issue a new code, the previous one stops working.</p>
      <Action
        label="Issue one-time code"
        run={async (data) => {
          const id = account.id || Number(data.get('id'));
          setIssued(
            await api('/admin/users/' + id + '/activation', {
              method: 'POST',
              body: { identity_confirmed: data.has('verified') },
            }),
          );
        }}
      >
        {!account.id && (
          <label>
            Pending user ID
            <input type="number" required name="id" min="1" max="2147483647" />
          </label>
        )}
        <label>
          <input type="checkbox" name="verified" required /> I checked the owner’s identity and
          confirmed where to send the code privately.
        </label>
      </Action>
      <button className="quiet" onClick={close}>
        Back to accounts
      </button>
    </section>
  );
}

function accountCsv(data) {
  const entries = Array.from(data.entries());
  const values = entries.map(([, value]) => '"' + value.trim().replaceAll('"', '""') + '"');
  return entries.map(([key]) => key).join(',') + '\r\n' + values.join(',') + '\r\n';
}

export function Accounts({ api }) {
  const [role, setRole] = useState('STUDENT');
  const [account, setAccount] = useState(null);
  const [review, setReview] = useState(null);
  if (account) return <Issue api={api} account={account} close={() => setAccount(null)} />;
  if (review)
    return (
      <section>
        <h2>Review {role.toLowerCase()} account</h2>
        <dl>
          {Object.entries(review.data).map(([key, value]) => (
            <div key={key}>
              <dt>{key.replaceAll('_', ' ')}</dt>
              <dd>{value || '—'}</dd>
            </div>
          ))}
        </dl>
        <Action
          label="Create account"
          run={async () => {
            const result = await api('/admin/imports/confirm?role=' + role, {
              method: 'POST',
              csv: review.csv,
              confirmation: review.token,
            });
            setAccount(result.users[0]);
            setReview(null);
          }}
        />
        <button className="quiet" onClick={() => setReview(null)}>
          Start over
        </button>
      </section>
    );
  return (
    <>
      <section>
        <h2>Add an account</h2>
        <p>Choose the person’s role. You can review the details before creating the account.</p>
        <label>
          Account type
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="STUDENT">Student</option>
            <option value="SUPERVISOR">Supervisor</option>
          </select>
        </label>
        <Action
          key={role}
          label="Review account"
          run={async (data) => {
            if (role === 'STUDENT' && !data.get('program_code'))
              throw new Error('Select a study program first.');
            const csv = accountCsv(data);
            const result = await api('/admin/imports/preview?role=' + role, {
              method: 'POST',
              csv,
            });
            if (!result.can_import)
              throw new Error(
                result.rows
                  .flatMap((row) =>
                    row.errors.map((e) => e.field.replaceAll('_', ' ') + ': ' + e.message),
                  )
                  .join(' · '),
              );
            setReview({
              csv,
              token: result.confirmation_token,
              data: result.rows[0].data,
            });
          }}
        >
          <label>
            Full name
            <input name="full_name" required maxLength="200" />
          </label>
          <label>
            University email
            <input type="email" name="email" required />
          </label>
          {role === 'STUDENT' ? (
            <>
              <label>
                Student ID
                <input name="student_id" required maxLength="100" />
              </label>
              <Resource load={(signal) => api('/programs', { signal })}>
                {(programs) => (
                  <label>
                    Study program
                    <select name="program_code" required defaultValue="">
                      <option value="">Choose program</option>
                      {programs.map((p) => (
                        <option key={p.id} value={p.code}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </Resource>
              <label>
                Development role
                <select name="primary_role" required defaultValue="">
                  <option value="">Choose role</option>
                  {['FRONTEND', 'BACKEND', 'FULLSTACK', 'ML', 'MOBILE'].map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </label>
            </>
          ) : (
            <label>
              Department (optional)
              <input name="department" maxLength="200" />
            </label>
          )}
        </Action>
      </section>
      <button className="quiet" onClick={() => setAccount({})}>
        Issue a code for a pending account
      </button>
    </>
  );
}
