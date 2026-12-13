import React, { useEffect, useState } from 'react';
import { NavLink, Route, Routes, useLocation } from 'react-router-dom';
import './tokens.css';
import './s2s.css';
import { HomePage } from './pages/HomePage';
import { HowPage } from './pages/HowPage';
import { EvidencePage } from './pages/EvidencePage';
import { GateBoardPage } from './pages/GateBoardPage';
import { DeckPage } from './pages/DeckPage';
import { NotFoundPage } from './pages/NotFoundPage';

export const S2S_NAV: Array<{ to: string; label: string; id: string; end?: boolean }> = [
  { to: '/s2s', label: 'Home', id: 'home', end: true },
  { to: '/s2s/how', label: 'How it works', id: 'how' },
  { to: '/s2s/evidence', label: 'Evidence', id: 'evidence' },
  { to: '/s2s/board', label: 'Gate board', id: 'board' },
  { to: '/s2s/deck', label: 'Deck', id: 'deck' },
];

const Header: React.FC = () => {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  return (
    <header className="hd dk">
      <div className="wrap">
        <NavLink className="brand" to="/s2s" end>
          SIGHTLINE VISION OS
        </NavLink>
        <button
          className="menu-btn"
          type="button"
          aria-expanded={open}
          aria-controls="s2s-nav"
          onClick={() => setOpen((o) => !o)}
          data-testid="s2s-menu-btn"
        >
          {open ? 'Close' : 'Menu'}
        </button>
        <nav aria-label="Primary">
          <ul className={`nav${open ? ' open' : ''}`} id="s2s-nav">
            {S2S_NAV.map((n) => (
              <li key={n.id}>
                <NavLink to={n.to} end={n.end} data-testid={`s2s-nav-${n.id}`}>
                  {n.label}
                </NavLink>
              </li>
            ))}
            <li>
              <NavLink to="/spatial">Studio</NavLink>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
};

const Footer: React.FC = () => (
  <footer className="ft dk">
    <div className="wrap">
      <div>
        <p className="eyebrow">Sightline Vision OS · scale model</p>
        <p style={{ margin: '8px 0 0', maxWidth: '52ch' }}>
          Every image is fingerprinted before any model sees it. Every result leaves a sealed receipt. A person signs off
          before a claim counts.
        </p>
        <p className="mono" style={{ margin: '8px 0 0', fontSize: 13 }}>
          Every number on these pages cites a file and line in this repository. Fixtures are synthetic; no personal or
          patient data.
        </p>
      </div>
      <nav aria-label="Footer">
        <ul>
          {S2S_NAV.map((n) => (
            <li key={n.id}>
              <NavLink to={n.to} end={n.end}>
                {n.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  </footer>
);

/** Root of the /s2s routes. Mounted lazily from App.tsx so it never touches the Studio bundle. */
const S2SApp: React.FC = () => (
  <div className="s2s" data-testid="s2s-root">
    <a className="skip" href="#s2s-main">
      Skip to content
    </a>
    <Header />
    <main id="s2s-main" tabIndex={-1}>
      <Routes>
        <Route index element={<HomePage />} />
        <Route path="how" element={<HowPage />} />
        <Route path="evidence" element={<EvidencePage />} />
        <Route path="board" element={<GateBoardPage />} />
        <Route path="deck" element={<DeckPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </main>
    <Footer />
  </div>
);

export default S2SApp;
