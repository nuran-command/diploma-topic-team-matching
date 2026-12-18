import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { consumeRedirect } from './Entra';

const root = ReactDOM.createRoot(document.getElementById('root'));
function openWorkspace(initial) {
  root.render(
    <React.StrictMode>
      <App initial={initial || {}} />
    </React.StrictMode>,
  );
}
if (location.hash.includes('state='))
  root.render(
    <p className="loading" role="status">
      Checking Microsoft sign-in…
    </p>,
  );
consumeRedirect()
  .then(openWorkspace)
  .catch((error) => openWorkspace({ notice: error.message }));
