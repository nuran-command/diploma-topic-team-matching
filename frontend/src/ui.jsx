import React, { useEffect, useRef, useState } from 'react';

export function Resource({ load, children }) {
  const [version, retry] = useState(0);
  const [result, set] = useState({});
  useEffect(() => {
    const controller = new AbortController();
    set({});
    load(controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) set({ value });
      })
      .catch((error) => {
        if (!controller.signal.aborted) set({ error });
      });
    return () => controller.abort();
  }, [version]); // A new query remounts this view. Retry reloads the same query.
  if (result.error)
    return (
      <section role="alert">
        {result.error.message} <button onClick={() => retry(version + 1)}>Retry</button>
      </section>
    );
  if (!('value' in result)) return <p role="status">Loading…</p>;
  return children(result.value, () => retry((v) => v + 1));
}

export function Action({ run, children, done, label = 'Save' }) {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function submit(event) {
    event.preventDefault();
    if (lock.current) return;
    const data = new FormData(event.currentTarget);
    lock.current = true;
    setBusy(true);
    setMessage('');
    try {
      await run(data, event.nativeEvent.submitter?.value);
      setMessage(done || 'Saved.');
    } catch (error) {
      setMessage(error.message);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit}>
      <fieldset disabled={busy}>
        {children}
        {label && <button>{label}</button>}
      </fieldset>
      <span role="status">{busy ? 'Working…' : message}</span>
    </form>
  );
}

export function Paged({ api, path, children, empty = 'No results.', revision = 0 }) {
  const [offset, setOffset] = useState(0);
  const limit = 10;
  const query = path + (path.includes('?') ? '&' : '?') + new URLSearchParams({ offset, limit });
  return (
    <Resource key={query + '#' + revision} load={(signal) => api(query, { signal })}>
      {(page, refresh) => (
        <>
          {page.items.length ? (
            page.items.map((item) => (
              <article
                key={item.id ?? item.supervisor_id ?? item.topic?.id ?? item.profile?.user_id}
              >
                {children(item, refresh)}
              </article>
            ))
          ) : (
            <p>{empty}</p>
          )}
          {(offset > 0 || page.total > limit) && (
            <footer>
              <button disabled={!offset} onClick={() => setOffset(offset - limit)}>
                Previous
              </button>
              <span>
                {page.items.length
                  ? offset + 1 + '–' + Math.min(offset + limit, page.total) + ' of ' + page.total
                  : 'End of results'}
              </span>
              <button
                disabled={offset + limit >= page.total}
                onClick={() => setOffset(offset + limit)}
              >
                Next
              </button>
            </footer>
          )}
        </>
      )}
    </Resource>
  );
}
