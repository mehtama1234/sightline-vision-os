import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useStudioStore } from '../store/useStudioStore';

interface CommandItem {
  id: string;
  group: 'Workspaces' | 'Research & Labs' | 'Studio Actions';
  label: string;
  description: string;
  keywords: string;
  shortcut?: string;
  run: () => void;
}

export const CommandPaletteModal: React.FC = () => {
  const navigate = useNavigate();
  const { cmdkOpen, setCmdkOpen, theme, toggleTheme, openResearchPillar } = useStudioStore();
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const items: CommandItem[] = useMemo(
    () => [
      {
        id: 'nav-spatial',
        group: 'Workspaces',
        label: 'Spatial — Feed-Forward 3DGS + SAM 2',
        description: 'Jump to /spatial metric reconstruction & calibration gate',
        keywords: 'spatial 3dgs splat sam2 invariant 4',
        run: () => navigate('/spatial'),
      },
      {
        id: 'nav-studio',
        group: 'Workspaces',
        label: 'Studio — 4-Step Rectified Flow + Control Graph',
        description: 'Jump to /studio controllable generation & C2PA signing',
        keywords: 'studio generation flow control c2pa',
        run: () => navigate('/studio'),
      },
      {
        id: 'nav-verify',
        group: 'Workspaces',
        label: 'Verify — Coordinate-Pinned VLM SSE',
        description: 'Jump to /verify counterfactual crop-mask swap & meaning review',
        keywords: 'verify vlm sse grounding hallucination',
        run: () => navigate('/verify'),
      },
      {
        id: 'nav-reflex',
        group: 'Workspaces',
        label: 'Reflex — 50 Hz Telemetry + SAFE_HOLD',
        description: 'Jump to /reflex dual-speed VLA control loop & safety interlock',
        keywords: 'reflex 50hz safe hold robotics websocket',
        run: () => navigate('/reflex'),
      },
      {
        id: 'nav-edge',
        group: 'Workspaces',
        label: 'Edge — Non-RGB TTA + INT4 Guard',
        description: 'Jump to /edge event/SAR spectrum viewer & drift rollback',
        keywords: 'edge tta int4 sar event camera',
        run: () => navigate('/edge'),
      },
      {
        id: 'nav-shield',
        group: 'Workspaces',
        label: 'Shield — Prompt-Injection Firewall',
        description: 'Jump to /shield Invariant 7 tamper & hidden-text quarantine',
        keywords: 'shield security firewall prompt injection invariant 7',
        run: () => navigate('/shield'),
      },
      {
        id: 'nav-atlas',
        group: 'Workspaces',
        label: 'Atlas — Earth Obs & Instrument AI',
        description: 'Jump to /atlas Invariant 8 multispectral & SAR change detection',
        keywords: 'atlas earth observation sar multispectral invariant 8',
        run: () => navigate('/atlas'),
      },
      {
        id: 'nav-flywheel',
        group: 'Workspaces',
        label: 'Flywheel — Merkle Provenance Lineage',
        description: 'Jump to /flywheel 4-stage & 9-stage Merkle chain explorer',
        keywords: 'flywheel merkle lineage chain lumen cas upload',
        run: () => navigate('/flywheel'),
      },
      {
        id: 'nav-agentic',
        group: 'Workspaces',
        label: 'Agentic ADR-005 — Procedure Search & SAFE_HOLD Distillation',
        description: 'Jump to /agentic AST sandbox, Invariant 4 & Zero-GPU Lab 09 toy',
        keywords: 'agentic adr-005 procedure search ast sandbox distillation lab09 survey 09',
        shortcut: 'ADR-005',
        run: () => navigate('/agentic'),
      },
      {
        id: 'open-research-drawer',
        group: 'Research & Labs',
        label: 'CVPR 2026 Research Drawer (All 9 Pillars)',
        description: 'Inspect all 9 SHA-256 pinned pillars, Why-Ladders & Zero-GPU receipts',
        keywords: 'cvpr research drawer 9 pillars why ladder sha256',
        shortcut: '9 Pillars',
        run: () => openResearchPillar('pillar-01'),
      },
      {
        id: 'open-survey-09',
        group: 'Research & Labs',
        label: 'Survey 09 — Agentic Test-Time Procedure Search',
        description: 'Open CVPR 2026 Pillar 09 (Lab 09: 28.44x vs fixed, 7.71x vs oracle)',
        keywords: 'survey 09 pillar 09 reflection homography oracle lab09',
        shortcut: 'Pillar 09',
        run: () => openResearchPillar('pillar-09'),
      },
      {
        id: 'toggle-theme',
        group: 'Studio Actions',
        label: theme === 'research-light' ? 'Switch to Research Dark Theme' : 'Switch to Research Light Theme',
        description: 'Toggle WCAG 2.2 AA Signal Desk light/dark color tokens',
        keywords: 'theme dark light appearance contrast',
        run: () => toggleTheme(),
      },
    ],
    [navigate, openResearchPillar, theme, toggleTheme],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.keywords.toLowerCase().includes(q),
    );
  }, [items, query]);

  useEffect(() => {
    const onGlobalKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setCmdkOpen(!useStudioStore.getState().cmdkOpen);
      } else if (event.key === 'Escape' && useStudioStore.getState().cmdkOpen) {
        event.preventDefault();
        setCmdkOpen(false);
      }
    };
    window.addEventListener('keydown', onGlobalKeyDown);
    return () => window.removeEventListener('keydown', onGlobalKeyDown);
  }, [setCmdkOpen]);

  useEffect(() => {
    if (cmdkOpen) {
      setQuery('');
      setActiveIndex(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [cmdkOpen]);

  useEffect(() => {
    if (activeIndex >= filtered.length) {
      setActiveIndex(0);
    }
  }, [activeIndex, filtered.length]);

  if (!cmdkOpen) {
    return null;
  }

  const executeItem = (item: CommandItem) => {
    setCmdkOpen(false);
    item.run();
  };

  const handleInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setActiveIndex((idx) => (filtered.length > 0 ? (idx + 1) % filtered.length : 0));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActiveIndex((idx) =>
        filtered.length > 0 ? (idx - 1 + filtered.length) % filtered.length : 0,
      );
    } else if (event.key === 'Enter' && filtered[activeIndex]) {
      event.preventDefault();
      executeItem(filtered[activeIndex]);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      setCmdkOpen(false);
    }
  };

  return (
    <div
      className="sl-modal-backdrop"
      onClick={() => setCmdkOpen(false)}
      data-testid="cmdk-backdrop"
    >
      <div
        className="sl-cmdk-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sl-cmdk-title"
        onClick={(e) => e.stopPropagation()}
        data-testid="cmdk-dialog"
      >
        <div className="sl-cmdk-header">
          <div>
            <span className="sd-vision-eyebrow">Global Command Palette</span>
            <h2 id="sl-cmdk-title" className="sl-modal-title">
              Jump to Product, ADR-005 Workbench, or CVPR 2026 Pillar
            </h2>
          </div>
          <button
            type="button"
            className="sd-btn"
            onClick={() => setCmdkOpen(false)}
            data-testid="cmdk-close"
          >
            Esc
          </button>
        </div>

        <div className="sl-cmdk-search-wrap">
          <label htmlFor="sl-cmdk-search" className="sl-sr-only">
            Filter Sightline commands and destinations
          </label>
          <input
            ref={inputRef}
            id="sl-cmdk-search"
            type="text"
            className="sl-text-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder="Type a product (Spatial, Shield, Agentic), Flywheel, Survey 09, or Theme..."
            data-testid="cmdk-search-input"
          />
        </div>

        <ul
          className="sl-cmdk-list"
          aria-label="Command palette destinations"
          data-testid="cmdk-results"
        >
          {filtered.length === 0 ? (
            <li className="sl-cmdk-empty">No matching workspace or action for "{query}".</li>
          ) : (
            filtered.map((item, idx) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={`sl-cmdk-item ${idx === activeIndex ? 'sl-cmdk-item--active' : ''}`}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={() => executeItem(item)}
                  data-testid={`cmdk-item-${item.id}`}
                >
                  <div className="sl-cmdk-item-top">
                    <span className="sl-cmdk-item-label">{item.label}</span>
                    <span className="sd-pill">{item.shortcut ?? item.group}</span>
                  </div>
                  <span className="sl-cmdk-item-desc">{item.description}</span>
                </button>
              </li>
            ))
          )}
        </ul>
      </div>
    </div>
  );
};
