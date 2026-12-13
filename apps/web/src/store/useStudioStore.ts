import { create } from 'zustand';
import type {
  EvidenceBundle,
  GateEvaluation,
  GateStatus,
  MediaType,
  ProductName,
} from '../api/types';

export type ThemeMode = 'research-light' | 'research-dark';

export type InspectorTab = 'provenance' | 'gates' | 'why-ladder';

export interface AssetQueueItem {
  id: string;
  label: string;
  product: ProductName;
  mediaType: MediaType;
  sha256: string;
  storageUri: string;
  c2paVerified: boolean;
}

export const GOLDEN_ASSETS: AssetQueueItem[] = [
  {
    id: 'asset-spatial-01',
    label: 'Warehouse 24-View Capture',
    product: 'spatial',
    mediaType: 'multi_view',
    sha256: '45724fb388c0f04928debe373d754b4101762f8fd91dd5916def67188d39e8d2',
    storageUri: 'sightline://assets/warehouse-24view.tar',
    c2paVerified: true,
  },
  {
    id: 'asset-studio-01',
    label: 'Hero Product Shot Graph',
    product: 'studio',
    mediaType: 'image',
    sha256: '23d175c310fc1d26df4f8c547dd416d32fe023f50ada0934dac479c281f82e47',
    storageUri: 'sightline://assets/studio-hero-shot.png',
    c2paVerified: true,
  },
  {
    id: 'asset-verify-01',
    label: 'Q4 Operating Margin Sheet',
    product: 'verify',
    mediaType: 'image',
    sha256: '3f869de0afe43f99b80f549f074fbf7ff3382acc2353ba28faca4f55ea43ec7e',
    storageUri: 'sightline://assets/verify-q4-report.png',
    c2paVerified: true,
  },
  {
    id: 'asset-reflex-01',
    label: 'Dual-Speed 50 Hz Arm Stream',
    product: 'reflex',
    mediaType: 'event_stream',
    sha256: '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08',
    storageUri: 'sightline://assets/reflex-arm-50hz.bin',
    c2paVerified: true,
  },
  {
    id: 'asset-edge-01',
    label: 'SAR Backscatter Tile',
    product: 'edge',
    mediaType: 'sar',
    sha256: '02eb71065a98950abeace1f2b98ea55fc19a171baf1028c898e203fc25316776',
    storageUri: 'sightline://assets/edge-sar-tile.tif',
    c2paVerified: true,
  },
  {
    id: 'asset-shield-01',
    label: 'Invoice Scan (Shield Firewall)',
    product: 'shield',
    mediaType: 'image',
    sha256: 'a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0',
    storageUri: 'sightline://assets/shield-invoice-scan.png',
    c2paVerified: true,
  },
  {
    id: 'asset-atlas-01',
    label: 'Sentinel-2 + SAR Change Pair',
    product: 'atlas',
    mediaType: 'sar',
    sha256: '5f4e3d2c1b0a9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c3b2a1f0e9d8c7b6a5f4e',
    storageUri: 'sightline://assets/atlas-eo-pair.tif',
    c2paVerified: true,
  },
];

interface StudioState {
  theme: ThemeMode;
  inspectorOpen: boolean;
  inspectorTab: InspectorTab;
  cmdkOpen: boolean;
  researchDrawerOpen: boolean;
  selectedPillarId: string;
  assets: AssetQueueItem[];
  activeAssetSha: string;
  activeGateStatus: GateStatus;
  activeGateEvaluations: GateEvaluation[];
  activeBundle: EvidenceBundle | null;
  activeClaimId: string | undefined;
  guideLocks: Record<string, boolean>;
  edgeChannelOverrides: Record<string, boolean>;
  atlasChannelOverrides: Record<string, boolean>;

  toggleTheme: () => void;
  setTheme: (theme: ThemeMode) => void;
  setInspectorOpen: (open: boolean) => void;
  setInspectorTab: (tab: InspectorTab) => void;
  setCmdkOpen: (open: boolean) => void;
  setResearchDrawerOpen: (open: boolean) => void;
  setSelectedPillarId: (pillarId: string) => void;
  openResearchPillar: (pillarId: string) => void;
  selectAssetSha: (sha256: string) => void;
  addAsset: (asset: AssetQueueItem) => void;
  setTelemetryContext: (ctx: {
    gateStatus: GateStatus;
    gateEvaluations?: GateEvaluation[];
    bundle?: EvidenceBundle | null;
    assetSha?: string;
  }) => void;
  setActiveClaimId: (claimId: string | undefined) => void;
  toggleGuideLock: (guideId: string, currentLocked: boolean) => void;
  toggleEdgeChannel: (channelId: string) => void;
  toggleAtlasChannel: (channelId: string) => void;
}

function applyDocumentTheme(theme: ThemeMode) {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = theme;
  }
}

export const useStudioStore = create<StudioState>((set) => ({
  theme: 'research-light',
  inspectorOpen: false,
  inspectorTab: 'provenance',
  cmdkOpen: false,
  researchDrawerOpen: false,
  selectedPillarId: 'pillar-09',
  assets: GOLDEN_ASSETS,
  activeAssetSha: GOLDEN_ASSETS[0].sha256,
  activeGateStatus: 'PASS',
  activeGateEvaluations: [],
  activeBundle: null,
  activeClaimId: undefined,
  guideLocks: {},
  edgeChannelOverrides: {},
  atlasChannelOverrides: {},

  toggleTheme: () =>
    set((state) => {
      const next: ThemeMode =
        state.theme === 'research-light' ? 'research-dark' : 'research-light';
      applyDocumentTheme(next);
      return { theme: next };
    }),

  setTheme: (theme) =>
    set(() => {
      applyDocumentTheme(theme);
      return { theme };
    }),

  setInspectorOpen: (open) => set({ inspectorOpen: open }),
  setInspectorTab: (tab) => set({ inspectorTab: tab }),
  setCmdkOpen: (open) => set({ cmdkOpen: open }),
  setResearchDrawerOpen: (open) => set({ researchDrawerOpen: open }),
  setSelectedPillarId: (pillarId) => set({ selectedPillarId: pillarId }),
  openResearchPillar: (pillarId) =>
    set({ selectedPillarId: pillarId, researchDrawerOpen: true, cmdkOpen: false }),

  selectAssetSha: (sha256) => set({ activeAssetSha: sha256 }),

  addAsset: (asset) =>
    set((state) => {
      const exists = state.assets.some((item) => item.sha256 === asset.sha256);
      const nextAssets = exists ? state.assets : [asset, ...state.assets];
      return {
        assets: nextAssets,
        activeAssetSha: asset.sha256,
      };
    }),

  setTelemetryContext: ({ gateStatus, gateEvaluations, bundle, assetSha }) =>
    set((state) => ({
      activeGateStatus: gateStatus,
      activeGateEvaluations: gateEvaluations ?? state.activeGateEvaluations,
      activeBundle: bundle !== undefined ? bundle : state.activeBundle,
      activeAssetSha: assetSha ?? state.activeAssetSha,
    })),

  setActiveClaimId: (claimId) => set({ activeClaimId: claimId }),

  toggleGuideLock: (guideId, currentLocked) =>
    set((state) => ({
      guideLocks: {
        ...state.guideLocks,
        [guideId]: !currentLocked,
      },
    })),

  toggleEdgeChannel: (channelId) =>
    set((state) => ({
      edgeChannelOverrides: {
        ...state.edgeChannelOverrides,
        [channelId]: !(state.edgeChannelOverrides[channelId] ?? true),
      },
    })),

  toggleAtlasChannel: (channelId) =>
    set((state) => ({
      atlasChannelOverrides: {
        ...state.atlasChannelOverrides,
        [channelId]: !(state.atlasChannelOverrides[channelId] ?? true),
      },
    })),
}));
