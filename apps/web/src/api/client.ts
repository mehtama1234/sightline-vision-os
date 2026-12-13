import type {
  AdaptiveRouteRequest,
  AdaptiveRouteResponse,
  AgenticSpatialSearchRequest,
  AgenticSpatialSearchResponse,
  AssetCreateRequest,
  AssetRecord,
  AssetUploadResponse,
  AtlasAnalyzeRequest,
  AtlasAnalyzeResponse,
  EdgeTtaHeartbeatRequest,
  EdgeTtaHeartbeatResponse,
  EvidenceBundle,
  FlywheelChainRequest,
  FlywheelChainResponse,
  GraphicsChainResponse,
  HealthResponse,
  MediaType,
  MeaningReviewRequest,
  MeaningReviewResponse,
  OnlineStreamChunkRequest,
  OnlineStreamChunkResponse,
  ProductName,
  ResearchTraceResponse,
  RunDetail,
  RunsListResponse,
  SafeHoldDistillRequest,
  SafeHoldDistillResponse,
  ShieldInspectRequest,
  ShieldInspectResponse,
  SkillBankResponse,
  SpatialReconstructRequest,
  SpatialReconstructResponse,
  StudioGenerateRequest,
  StudioGenerateResponse,
  VerifyGroundedClaim,
  VerifyQueryRequest,
} from './types';

export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') ||
  'http://127.0.0.1:8000';

export function getReflexWsUrl(): string {
  const wsBase = API_BASE_URL.replace(/^http:\/\//i, 'ws://').replace(/^https:\/\//i, 'wss://');
  return `${wsBase}/v1/reflex/stream`;
}

export function getSpatialStreamWsUrl(): string {
  const wsBase = API_BASE_URL.replace(/^http:\/\//i, 'ws://').replace(/^https:\/\//i, 'wss://');
  return `${wsBase}/v1/spatial/stream`;
}

async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => response.statusText);
    throw new Error(`API ${response.status} on ${path}: ${detail}`);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiJson<HealthResponse>('/v1/health');
}

export function registerAsset(payload: AssetCreateRequest): Promise<AssetRecord> {
  return apiJson<AssetRecord>('/v1/assets', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * Multipart binary upload to `POST /v1/assets/upload`.
 * Deliberately omits `Content-Type` so the browser sets the multipart boundary.
 */
export async function uploadAsset(
  file: File,
  mediaType: MediaType = 'image',
  c2paVerified = true,
): Promise<AssetUploadResponse> {
  const form = new FormData();
  form.append('file', file);
  form.append('media_type', mediaType);
  form.append('c2pa_verified', String(c2paVerified));

  const response = await fetch(`${API_BASE_URL}/v1/assets/upload`, {
    method: 'POST',
    body: form,
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => response.statusText);
    throw new Error(`API ${response.status} on /v1/assets/upload: ${detail}`);
  }
  return (await response.json()) as AssetUploadResponse;
}

export function fetchRuns(params?: {
  product?: ProductName;
  limit?: number;
  offset?: number;
}): Promise<RunsListResponse> {
  const search = new URLSearchParams();
  if (params?.product) search.set('product', params.product);
  if (params?.limit !== undefined) search.set('limit', String(params.limit));
  if (params?.offset !== undefined) search.set('offset', String(params.offset));
  const query = search.toString();
  return apiJson<RunsListResponse>(`/v1/runs${query ? `?${query}` : ''}`);
}

export function fetchRun(runId: string): Promise<RunDetail> {
  return apiJson<RunDetail>(`/v1/runs/${encodeURIComponent(runId)}`);
}

export function createMeaningReview(
  runId: string,
  payload: MeaningReviewRequest,
  reviewerToken: string,
  idempotencyKey: string,
): Promise<MeaningReviewResponse> {
  return apiJson<MeaningReviewResponse>(
    `/v1/runs/${encodeURIComponent(runId)}/meaning-review`,
    {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${reviewerToken}`,
        'Idempotency-Key': idempotencyKey,
      },
      body: JSON.stringify(payload),
    },
  );
}

export function reconstructSpatial(
  payload: SpatialReconstructRequest,
): Promise<SpatialReconstructResponse> {
  return apiJson<SpatialReconstructResponse>('/v1/spatial/reconstruct', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function streamSpatialChunk(
  payload: OnlineStreamChunkRequest,
): Promise<OnlineStreamChunkResponse> {
  return apiJson<OnlineStreamChunkResponse>('/v1/spatial/stream-chunk', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function generateStudio(
  payload: StudioGenerateRequest,
): Promise<StudioGenerateResponse> {
  return apiJson<StudioGenerateResponse>('/v1/studio/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function sendEdgeHeartbeat(
  payload: EdgeTtaHeartbeatRequest,
): Promise<EdgeTtaHeartbeatResponse> {
  return apiJson<EdgeTtaHeartbeatResponse>('/v1/edge/tta-heartbeat', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function inspectShield(payload: ShieldInspectRequest): Promise<ShieldInspectResponse> {
  return apiJson<ShieldInspectResponse>('/v1/shield/inspect', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function analyzeAtlas(payload: AtlasAnalyzeRequest): Promise<AtlasAnalyzeResponse> {
  return apiJson<AtlasAnalyzeResponse>('/v1/atlas/analyze', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function runFlywheelChain(payload: FlywheelChainRequest): Promise<FlywheelChainResponse> {
  return apiJson<FlywheelChainResponse>('/v1/flywheel/chain', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function runGraphicsFlywheelChain(
  payload: FlywheelChainRequest,
): Promise<GraphicsChainResponse> {
  return apiJson<GraphicsChainResponse>('/v1/flywheel/graphics-chain', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchResearchTrace(product: ProductName): Promise<ResearchTraceResponse> {
  return apiJson<ResearchTraceResponse>(`/v1/research/trace/${product}`);
}

export function runAgenticSpatialSearch(
  payload: AgenticSpatialSearchRequest,
): Promise<AgenticSpatialSearchResponse> {
  return apiJson<AgenticSpatialSearchResponse>('/v1/spatial/agentic-search', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function routeAdaptiveSurgeon(
  payload: AdaptiveRouteRequest,
): Promise<AdaptiveRouteResponse> {
  return apiJson<AdaptiveRouteResponse>('/v1/spatial/adaptive-route', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchSkillBank(): Promise<SkillBankResponse> {
  return apiJson<SkillBankResponse>('/v1/spatial/skill-bank');
}

export function distillSafeHoldTrace(
  payload: SafeHoldDistillRequest,
): Promise<SafeHoldDistillResponse> {
  return apiJson<SafeHoldDistillResponse>('/v1/reflex/distill-safehold', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export interface VerifyStreamCallbacks {
  onClaim: (claim: VerifyGroundedClaim) => void;
  onBundle: (bundle: EvidenceBundle) => void;
}

/**
 * Streams `POST /v1/verify/query` (`text/event-stream`) using `fetch()` + `ReadableStream`
 * SSE frame parser for `event: claim` and `event: bundle` events.
 */
export async function streamVerifyQuery(
  payload: VerifyQueryRequest,
  callbacks: VerifyStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/v1/verify/query`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    const detail = await response.text().catch(() => response.statusText);
    throw new Error(`API ${response.status} on /v1/verify/query: ${detail}`);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error('Verify stream response did not expose a ReadableStream body.');
  }

  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const dispatchFrame = (rawFrame: string) => {
    const lines = rawFrame.split(/\r?\n/);
    let eventName = 'message';
    const dataParts: string[] = [];

    for (const line of lines) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataParts.push(line.slice(5).trim());
      }
    }

    if (dataParts.length === 0) {
      return;
    }

    const parsed = JSON.parse(dataParts.join('\n')) as unknown;
    if (eventName === 'claim') {
      callbacks.onClaim(parsed as VerifyGroundedClaim);
    } else if (eventName === 'bundle') {
      callbacks.onBundle(parsed as EvidenceBundle);
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });

      let delimiterIdx = buffer.indexOf('\n\n');
      while (delimiterIdx !== -1) {
        const frame = buffer.slice(0, delimiterIdx);
        buffer = buffer.slice(delimiterIdx + 2);
        if (frame.trim().length > 0) {
          dispatchFrame(frame);
        }
        delimiterIdx = buffer.indexOf('\n\n');
      }
    }

    buffer += decoder.decode();
    if (buffer.trim().length > 0) {
      dispatchFrame(buffer);
    }
  } finally {
    reader.releaseLock();
  }
}
