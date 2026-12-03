import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StudioShell } from './components/StudioShell';
import { SpatialPage } from './pages/SpatialPage';
import { StudioPage } from './pages/StudioPage';
import { VerifyPage } from './pages/VerifyPage';
import { ReflexPage } from './pages/ReflexPage';
import { EdgePage } from './pages/EdgePage';
import { ShieldPage } from './pages/ShieldPage';
import { AtlasPage } from './pages/AtlasPage';
import { FlywheelPage } from './pages/FlywheelPage';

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
          <Route element={<StudioShell />}>
            <Route path="/" element={<Navigate to="/spatial" replace />} />
            <Route path="/spatial" element={<SpatialPage />} />
            <Route path="/studio" element={<StudioPage />} />
            <Route path="/verify" element={<VerifyPage />} />
            <Route path="/reflex" element={<ReflexPage />} />
            <Route path="/edge" element={<EdgePage />} />
            <Route path="/shield" element={<ShieldPage />} />
            <Route path="/atlas" element={<AtlasPage />} />
            <Route path="/flywheel" element={<FlywheelPage />} />
            <Route path="*" element={<Navigate to="/spatial" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
};

export default App;
