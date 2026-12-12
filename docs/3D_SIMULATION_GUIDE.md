# 3D Simulation Guide

## Shared 3D Architecture
- `frontend/src/components/3d/NetworkScene.tsx`: Landing page hero network visualization.
- `frontend/src/components/3d/CampusNetwork3D.tsx` & `Network3DCard.tsx`: Reusable multi-mode 3D cards (`health`, `vlan`, `security`, `incident`, `remediation`, `integration`) integrated across NOC pages.
- `frontend/src/components/3d/EnterpriseNetworkScene.tsx`: Multi-layer enterprise 3D topology with layer filtering, conceptual packet-flow animation, failure/recovery node highlighting, camera reset, and fullscreen mode.

## Performance & Accessibility
- All Three.js / React Three Fiber components are loaded via `React.lazy` and `Suspense`.
- `useWebGL()` detects WebGL support and renders a 2D SVG fallback when unavailable.
- `useReducedMotion()` respects `prefers-reduced-motion: reduce` and disables continuous 3D animations.
