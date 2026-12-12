import React, { lazy, Suspense } from 'react';
import { Outlet } from 'react-router-dom';
import { Navbar } from './Navbar';
import { Sidebar } from './Sidebar';

const NetworkMeshBackground = lazy(() =>
  import('../3d/NetworkMeshBackground').then((m) => ({ default: m.NetworkMeshBackground }))
);

export const MainLayout: React.FC = () => {
  return (
    <div className="flex flex-col h-screen overflow-hidden bg-slate-950 text-slate-100">
      <Navbar />
      <div className="flex flex-1 overflow-hidden">
        <Sidebar />
        <main className="relative flex-1 overflow-y-auto bg-slate-950 p-6">
          <Suspense fallback={null}>
            <NetworkMeshBackground
              particleCount={75}
              maxDistance={130}
              opacity={0.28}
              className="fixed inset-0 z-0"
            />
          </Suspense>
          <div className="relative z-10">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
};
