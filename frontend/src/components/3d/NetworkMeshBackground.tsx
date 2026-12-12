import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';

interface NetworkMeshBackgroundProps {
  particleCount?: number;
  maxDistance?: number;
  opacity?: number;
  className?: string;
}

/**
 * Dark-theme Three.js BufferGeometry drawRange network mesh background
 * inspired by threejs.org/examples/#webgl_buffergeometry_drawrange.
 */
export const NetworkMeshBackground: React.FC<NetworkMeshBackgroundProps> = ({
  particleCount = 110,
  maxDistance = 145,
  opacity = 0.55,
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return;
    }

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'low-power',
      });
    } catch {
      return;
    }

    const width = container.clientWidth || window.innerWidth;
    const height = container.clientHeight || window.innerHeight;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.setClearColor(0x000000, 0);
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, width / height, 1, 4000);
    camera.position.z = 620;

    const group = new THREE.Group();
    scene.add(group);

    const r = 540;
    const rHalf = r / 2;
    const maxSegments = (particleCount * (particleCount - 1)) / 2;

    const particlePositions = new Float32Array(particleCount * 3);
    const particlesData: Array<{ velocity: THREE.Vector3; numConnections: number }> = [];

    for (let i = 0; i < particleCount; i++) {
      particlePositions[i * 3] = Math.random() * r - rHalf;
      particlePositions[i * 3 + 1] = Math.random() * (r * 0.7) - (r * 0.7) / 2;
      particlePositions[i * 3 + 2] = Math.random() * r - rHalf;

      particlesData.push({
        velocity: new THREE.Vector3(
          (-1 + Math.random() * 2) * 0.45,
          (-1 + Math.random() * 2) * 0.45,
          (-1 + Math.random() * 2) * 0.45
        ),
        numConnections: 0,
      });
    }

    const particlesGeo = new THREE.BufferGeometry();
    particlesGeo.setDrawRange(0, particleCount);
    particlesGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(particlePositions, 3).setUsage(THREE.DynamicDrawUsage)
    );

    const pMaterial = new THREE.PointsMaterial({
      color: 0x22d3ee,
      size: 3.0,
      blending: THREE.AdditiveBlending,
      transparent: true,
      opacity: Math.min(1, opacity + 0.2),
      sizeAttenuation: false,
    });
    const pointCloud = new THREE.Points(particlesGeo, pMaterial);
    group.add(pointCloud);

    const positions = new Float32Array(maxSegments * 6);
    const colors = new Float32Array(maxSegments * 6);

    const linesGeo = new THREE.BufferGeometry();
    linesGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(positions, 3).setUsage(THREE.DynamicDrawUsage)
    );
    linesGeo.setAttribute(
      'color',
      new THREE.BufferAttribute(colors, 3).setUsage(THREE.DynamicDrawUsage)
    );
    linesGeo.computeBoundingSphere();
    linesGeo.setDrawRange(0, 0);

    const lMaterial = new THREE.LineBasicMaterial({
      vertexColors: true,
      blending: THREE.AdditiveBlending,
      transparent: true,
      opacity,
    });
    const linesMesh = new THREE.LineSegments(linesGeo, lMaterial);
    group.add(linesMesh);

    let targetRotX = 0;
    let targetRotY = 0;
    const onMouseMove = (e: MouseEvent) => {
      const nx = e.clientX / window.innerWidth - 0.5;
      const ny = e.clientY / window.innerHeight - 0.5;
      targetRotY = nx * 0.22;
      targetRotX = ny * 0.14;
    };
    window.addEventListener('mousemove', onMouseMove, { passive: true });

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || window.innerWidth;
      const h = container.clientHeight || window.innerHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', onResize, { passive: true });

    let animId = 0;
    const maxConnections = 14;
    const cR = 0.13; // cyan #22d3ee
    const cG = 0.83;
    const cB = 0.93;

    const animate = () => {
      animId = requestAnimationFrame(animate);

      let vertexpos = 0;
      let colorpos = 0;
      let numConnected = 0;

      for (let i = 0; i < particleCount; i++) {
        particlesData[i].numConnections = 0;
      }

      for (let i = 0; i < particleCount; i++) {
        const pData = particlesData[i];

        particlePositions[i * 3] += pData.velocity.x;
        particlePositions[i * 3 + 1] += pData.velocity.y;
        particlePositions[i * 3 + 2] += pData.velocity.z;

        if (particlePositions[i * 3] < -rHalf || particlePositions[i * 3] > rHalf)
          pData.velocity.x = -pData.velocity.x;
        if (particlePositions[i * 3 + 1] < -(r * 0.35) || particlePositions[i * 3 + 1] > r * 0.35)
          pData.velocity.y = -pData.velocity.y;
        if (particlePositions[i * 3 + 2] < -rHalf || particlePositions[i * 3 + 2] > rHalf)
          pData.velocity.z = -pData.velocity.z;

        if (pData.numConnections >= maxConnections) continue;

        for (let j = i + 1; j < particleCount; j++) {
          const pDataB = particlesData[j];
          if (pDataB.numConnections >= maxConnections) continue;

          const dx = particlePositions[i * 3] - particlePositions[j * 3];
          const dy = particlePositions[i * 3 + 1] - particlePositions[j * 3 + 1];
          const dz = particlePositions[i * 3 + 2] - particlePositions[j * 3 + 2];
          const dist = Math.sqrt(dx * dx + dy * dy + dz * dz);

          if (dist < maxDistance) {
            pData.numConnections++;
            pDataB.numConnections++;

            const alpha = (1.0 - dist / maxDistance) * 0.9;

            positions[vertexpos++] = particlePositions[i * 3];
            positions[vertexpos++] = particlePositions[i * 3 + 1];
            positions[vertexpos++] = particlePositions[i * 3 + 2];

            positions[vertexpos++] = particlePositions[j * 3];
            positions[vertexpos++] = particlePositions[j * 3 + 1];
            positions[vertexpos++] = particlePositions[j * 3 + 2];

            colors[colorpos++] = cR * alpha;
            colors[colorpos++] = cG * alpha;
            colors[colorpos++] = cB * alpha;

            colors[colorpos++] = cR * alpha;
            colors[colorpos++] = cG * alpha;
            colors[colorpos++] = cB * alpha;

            numConnected++;
          }
        }
      }

      linesGeo.setDrawRange(0, numConnected * 2);
      linesGeo.attributes.position.needsUpdate = true;
      linesGeo.attributes.color.needsUpdate = true;
      particlesGeo.attributes.position.needsUpdate = true;

      group.rotation.y += (targetRotY - group.rotation.y) * 0.03 + 0.001;
      group.rotation.x += (targetRotX - group.rotation.x) * 0.03;

      renderer.render(scene, camera);
    };

    animate();

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('resize', onResize);
      particlesGeo.dispose();
      pMaterial.dispose();
      linesGeo.dispose();
      lMaterial.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [particleCount, maxDistance, opacity]);

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
    />
  );
};
