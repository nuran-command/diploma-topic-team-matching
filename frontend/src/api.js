export function createClient(token, expire = () => {}, conflict = () => {}) {
  return async function request(
    path,
    { method = 'GET', body, optional = false, signal, csv, confirmation } = {},
  ) {
    const response = await fetch('/api/v1' + path, {
      method,
      signal,
      headers: {
        ...(token && { Authorization: 'Bearer ' + token }),
        ...(csv !== undefined && { 'Content-Type': 'text/csv' }),
        ...(confirmation && { 'X-Import-Preview-Token': confirmation }),
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
      },
      body: csv ?? JSON.stringify(body),
    }).catch((error) => {
      if (error.name === 'AbortError') throw error;
      throw new Error('Unable to reach the server. Check your connection and try again.');
    });
    if (response.status === 401 && token) expire();
    if (response.status === 404 && optional) return null;
    if (response.status === 204) return;
    if (response.status === 503 && path.startsWith('/auth/entra/'))
      throw new Error(
        'Microsoft sign-in is not configured yet. Use your university email and password.',
      );
    if (response.status >= 500)
      throw new Error('Service unavailable. Refresh before trying again.');
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const detail = data?.detail;
      const message = Array.isArray(detail)
        ? detail.map((issue) => issue.loc.slice(1).join('.') + ': ' + issue.msg).join(' · ')
        : detail?.message || detail;
      if (
        response.status === 409 &&
        method !== 'GET' &&
        /^\/(teams|invitations|applications|topics|admin\/supervisors)\//.test(path + '/')
      ) {
        conflict({ message: message || 'The record has changed.', path, topicId: body?.topic_id });
      }
      throw new Error(
        message || 'Request failed (' + response.status + '). Refresh to check the current state.',
      );
    }
    return data;
  };
}
