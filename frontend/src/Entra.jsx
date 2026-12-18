import React, { useState } from 'react';
import { createClient } from './api';

const key = 'dc.entra';
const api = createClient();

export async function sessionFromToken(token) {
  const user = await createClient(token)('/auth/me');
  return { token, user };
}

// Consume the redirect once, before React StrictMode mounts the login form.
export async function consumeRedirect() {
  const params = new URLSearchParams(window.location.hash.slice(1));
  if (!params.has('state') || (!params.has('code') && !params.has('error'))) return null;
  history.replaceState(null, '', location.pathname + location.search);
  const transaction = sessionStorage.getItem(key);
  sessionStorage.removeItem(key);
  if (!transaction || params.has('error'))
    throw new Error('Microsoft sign-in was cancelled or expired. Please try again.');
  const result = await api('/auth/entra/exchange', {
    method: 'POST',
    body: { transaction, state: params.get('state'), code: params.get('code') },
  });
  return result.proof ? { link: result } : { session: await sessionFromToken(result.access_token) };
}

export function MicrosoftButton() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function start() {
    setBusy(true);
    setMessage('');
    try {
      const { url, transaction } = await api('/auth/entra/start', { method: 'POST' });
      if (new URL(url).origin !== 'https://login.microsoftonline.com')
        throw new Error('Invalid Microsoft sign-in address.');
      sessionStorage.setItem(key, transaction);
      location.assign(url);
    } catch (error) {
      setBusy(false);
      setMessage(error.message);
    }
  }
  return (
    <>
      <button type="button" className="microsoft" disabled={busy} onClick={start}>
        <svg width="19" height="19" viewBox="0 0 19 19" aria-hidden="true">
          <path fill="#f25022" d="M0 0h9v9H0z" />
          <path fill="#7fba00" d="M10 0h9v9h-9z" />
          <path fill="#00a4ef" d="M0 10h9v9H0z" />
          <path fill="#ffb900" d="M10 10h9v9h-9z" />
        </svg>
        {busy ? 'Opening Microsoft…' : 'Continue with Microsoft'}
      </button>
      {message && <p role="alert">{message}</p>}
      <div className="divider">or use your university email</div>
    </>
  );
}
