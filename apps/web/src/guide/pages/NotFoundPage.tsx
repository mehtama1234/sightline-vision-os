import React from 'react';
import { Link } from 'react-router-dom';
import { useDocumentTitle } from '../hooks';

export const NotFoundPage: React.FC = () => {
  useDocumentTitle('Not found · Sightline Vision OS');
  return (
    <section className="sec">
      <div className="wrap">
        <p className="eyebrow">404 · sheet not found</p>
        <h1 style={{ marginTop: 10, maxWidth: '22ch' }}>
          This sheet is not in the set. <em>The drawing was never made.</em>
        </h1>
        <div className="card ghostcard" style={{ maxWidth: 320, margin: '24px 0' }} data-testid="guide-notfound">
          <p className="on-hatch mono" style={{ fontSize: 20 }}>
            —
          </p>
          <p className="src on-hatch">ghost tag · source: no such page</p>
        </div>
        <p className="cap">FIG. 0 — A ghost sheet: dashed and hatched because it does not exist.</p>
        <p style={{ marginTop: 20 }}>
          <Link className="cta" to="/guide">
            Back to the model
          </Link>
        </p>
      </div>
    </section>
  );
};
