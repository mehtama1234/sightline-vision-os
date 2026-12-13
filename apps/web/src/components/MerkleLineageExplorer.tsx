import React from 'react';
import type { GateStatus } from '../api/types';

export interface MerkleStepNode {
  id: string;
  label: string;
  product: string;
  gateStatus: GateStatus;
  bundleSha256: string;
  parentBundleSha256: string | null;
}

export interface MerkleLineageExplorerProps {
  title: string;
  chainId: string;
  lineageVerified: boolean;
  nodes: MerkleStepNode[];
  selectedIndex: number;
  onSelectNode: (index: number) => void;
}

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export const MerkleLineageExplorer: React.FC<MerkleLineageExplorerProps> = ({
  title,
  chainId,
  lineageVerified,
  nodes,
  selectedIndex,
  onSelectNode,
}) => {
  if (nodes.length === 0) {
    return null;
  }

  return (
    <section
      className="sl-gate-card sl-merkle-card"
      aria-label="Interactive Merkle Flywheel Lineage Explorer"
      data-testid="merkle-lineage-explorer"
    >
      <div className="sl-gate-top">
        <div>
          <span className="sd-vision-eyebrow">{title}</span>
          <div className="sl-claim-coords">
            Chain {chainId} · Click any cryptographic node to inspect parent_bundle_sha256 in
            ProvenanceDrawer
          </div>
        </div>
        <span
          className={lineageVerified ? 'sd-pill sd-pill--ok' : 'sd-pill sd-pill--danger'}
          data-testid="merkle-integrity-badge"
        >
          {lineageVerified ? 'MERKLE DAG VERIFIED' : 'LINEAGE TAMPERED'}
        </span>
      </div>

      <div className="sl-merkle-track" role="group" aria-label="Merkle lineage nodes">
        {nodes.map((node, idx) => {
          const prev = idx > 0 ? nodes[idx - 1] : null;
          const linkMatches =
            idx === 0
              ? node.parentBundleSha256 === null
              : prev !== null && node.parentBundleSha256 === prev.bundleSha256;
          const isSelected = idx === selectedIndex;

          return (
            <React.Fragment key={node.id}>
              {idx > 0 && (
                <div className="sl-merkle-edge" aria-hidden="true">
                  <svg
                    viewBox="0 0 36 20"
                    className="sl-merkle-arrow-svg"
                    focusable="false"
                  >
                    <line
                      x1="2"
                      y1="10"
                      x2="28"
                      y2="10"
                      className={
                        linkMatches ? 'sl-merkle-line sl-merkle-line--ok' : 'sl-merkle-line'
                      }
                    />
                    <polygon
                      points="26,5 34,10 26,15"
                      className={
                        linkMatches ? 'sl-merkle-head sl-merkle-head--ok' : 'sl-merkle-head'
                      }
                    />
                  </svg>
                  <span className="sl-merkle-edge-label">
                    {linkMatches ? 'SHA LINK OK' : 'MISMATCH'}
                  </span>
                </div>
              )}

              <button
                type="button"
                className={`sl-merkle-node ${isSelected ? 'sl-merkle-node--active' : ''}`}
                onClick={() => onSelectNode(idx)}
                aria-pressed={isSelected}
                data-testid={`merkle-node-${idx}`}
              >
                <div className="sl-run-meta">
                  <span className="sl-flywheel-arrow">{node.label}</span>
                  <span className={gatePillClass(node.gateStatus)}>{node.gateStatus}</span>
                </div>
                <span className="sl-claim-coords">
                  self: {node.bundleSha256.slice(0, 14)}...
                </span>
                <span className="sl-claim-coords">
                  prev:{' '}
                  {node.parentBundleSha256 ? `${node.parentBundleSha256.slice(0, 14)}...` : 'ROOT'}
                </span>
              </button>
            </React.Fragment>
          );
        })}
      </div>
    </section>
  );
};
