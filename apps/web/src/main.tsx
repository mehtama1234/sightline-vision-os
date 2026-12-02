import React from 'react';
import ReactDOM from 'react-dom/client';
import '@mehtama1234/signal-vision-ui/tokens.css';
import '@mehtama1234/signal-vision-ui/styles.css';
import './styles/app.css';
import { App } from './App';

if (!document.documentElement.dataset.theme) {
  document.documentElement.dataset.theme = 'research-light';
}

const rootEl = document.getElementById('root');
if (!rootEl) {
  throw new Error('Root element #root not found');
}

ReactDOM.createRoot(rootEl).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
