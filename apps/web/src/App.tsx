import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StudioShell } from './components/StudioShell';

const SpatialPage = lazy(() =>
  import('./pages/SpatialPage').then((m) => ({ default: m.SpatialPage })),
);
const StudioPage = lazy(() =>
  import('./pages/StudioPage').then((m) => ({ default: m.StudioPage })),
);
const VerifyPage = lazy(() =>
  import('./pages/VerifyPage').then((m) => ({ default: m.VerifyPage })),
);
const ReflexPage = lazy(() =>
  import('./pages/ReflexPage').then((m) => ({ default: m.ReflexPage })),
);
const EdgePage = lazy(() => import('./pages/EdgePage').then((m) => ({ default: m.EdgePage })));
const ShieldPage = lazy(() =>
  import('./pages/ShieldPage').then((m) => ({ default: m.ShieldPage })),
);
const AtlasPage = lazy(() => import('./pages/AtlasPage').then((m) => ({ default: m.AtlasPage })));
const FlywheelPage = lazy(() =>
  import('./pages/FlywheelPage').then((m) => ({ default: m.FlywheelPage })),
);
const AgenticPage = lazy(() => import('./pages/AgenticPage'));
const ConferencePage = lazy(() => import('./pages/ConferencePage'));

const RouteFallback: React.FC<{ label: string }> = ({ label }) => (
  <div className="sl-status-banner">Loading {label}...</div>
);

// scale-model routes load on demand so they never add to the Studio's initial bundle.
const GuideApp = lazy(() => import('./guide/GuideApp'));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter basename={import.meta.env.BASE_URL}>
        <Routes>
          <Route
            path="/guide/*"
            element={
              <Suspense fallback={<p role="status">Loading…</p>}>
                <GuideApp />
              </Suspense>
            }
          />
          <Route element={<StudioShell />}>
            <Route path="/" element={<Navigate to="/spatial" replace />} />
            <Route
              path="/spatial"
              element={
                <Suspense fallback={<RouteFallback label="Spatial" />}>
                  <SpatialPage />
                </Suspense>
              }
            />
            <Route
              path="/studio"
              element={
                <Suspense fallback={<RouteFallback label="Studio" />}>
                  <StudioPage />
                </Suspense>
              }
            />
            <Route
              path="/verify"
              element={
                <Suspense fallback={<RouteFallback label="Verify" />}>
                  <VerifyPage />
                </Suspense>
              }
            />
            <Route
              path="/reflex"
              element={
                <Suspense fallback={<RouteFallback label="Reflex" />}>
                  <ReflexPage />
                </Suspense>
              }
            />
            <Route
              path="/edge"
              element={
                <Suspense fallback={<RouteFallback label="Edge" />}>
                  <EdgePage />
                </Suspense>
              }
            />
            <Route
              path="/shield"
              element={
                <Suspense fallback={<RouteFallback label="Shield" />}>
                  <ShieldPage />
                </Suspense>
              }
            />
            <Route
              path="/atlas"
              element={
                <Suspense fallback={<RouteFallback label="Atlas" />}>
                  <AtlasPage />
                </Suspense>
              }
            />
            <Route
              path="/flywheel"
              element={
                <Suspense fallback={<RouteFallback label="Flywheel" />}>
                  <FlywheelPage />
                </Suspense>
              }
            />
            <Route
              path="/agentic"
              element={
                <Suspense fallback={<RouteFallback label="Agentic ADR-005 Workbench" />}>
                  <AgenticPage />
                </Suspense>
              }
            />
            <Route
              path="/conference"
              element={
                <Suspense fallback={<RouteFallback label="Conference 2026 Suite" />}>
                  <ConferencePage />
                </Suspense>
              }
            />
            <Route path="*" element={<Navigate to="/spatial" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
};

export default App;
