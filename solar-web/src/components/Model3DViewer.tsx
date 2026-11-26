import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Download, RotateCcw } from 'lucide-react';

interface Model3DViewerProps {
  glbBuffer: ArrayBuffer | null;
}

export const Model3DViewer: React.FC<Model3DViewerProps> = ({ glbBuffer }) => {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const resetFnRef = useRef<(() => void) | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container || !glbBuffer) return;
    setLoadError(null);

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 440;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#eef2f6');

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.5, 1000);
    camera.position.set(35, 32, 35);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch {
      setLoadError('WebGL is not available in this browser.');
      return;
    }

    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;

    const hemi = new THREE.HemisphereLight('#ffffff', '#94a3b8', 0.9);
    scene.add(hemi);
    const sun = new THREE.DirectionalLight('#fffbeb', 1.4);
    sun.position.set(40, 70, 35);
    scene.add(sun);

    const grid = new THREE.GridHelper(120, 24, '#cbd5e1', '#e2e8f0');
    scene.add(grid);

    let disposed = false;
    let rafId = 0;

    const loader = new GLTFLoader();
    loader.parse(
      glbBuffer.slice(0),
      '',
      (gltf) => {
        if (disposed) return;
        const root = gltf.scene;
        // Convert Z-up (trimesh) to Y-up (Three.js)
        root.rotation.x = -Math.PI / 2;
        scene.add(root);

        const box = new THREE.Box3().setFromObject(root);
        const center = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        const maxDim = Math.max(size.x, size.y, size.z, 20);

        const fitCamera = () => {
          controls.target.copy(center);
          camera.position.set(center.x + maxDim * 0.9, center.y + maxDim * 0.75, center.z + maxDim * 0.9);
          controls.update();
        };
        fitCamera();
        resetFnRef.current = fitCamera;
      },
      () => {
        if (!disposed) setLoadError('Could not parse 3D .glb scene.');
      },
    );

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 440;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', onResize);

    const animate = () => {
      if (disposed) return;
      rafId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      disposed = true;
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', onResize);
      controls.dispose();
      renderer.dispose();
      container.innerHTML = '';
    };
  }, [glbBuffer]);

  function handleDownload() {
    if (!glbBuffer) return;
    const blob = new Blob([glbBuffer], { type: 'model/gltf-binary' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'solar-site.glb';
    a.click();
    URL.revokeObjectURL(url);
  }

  if (!glbBuffer) {
    return (
      <div style={{ height: 440, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
        3D model not available for this site.
      </div>
    );
  }

  return (
    <div style={{ position: 'relative', width: '100%', height: 440 }}>
      <div ref={mountRef} style={{ width: '100%', height: '100%', borderRadius: '0 0 10px 10px' }} />

      <div style={{ position: 'absolute', top: 10, right: 10, display: 'flex', gap: 6 }}>
        <button type="button" className="btn" onClick={() => resetFnRef.current?.()} style={{ fontSize: 12, padding: '5px 10px' }}>
          <RotateCcw size={13} />
          Reset View
        </button>
        <button type="button" className="btn" onClick={handleDownload} style={{ fontSize: 12, padding: '5px 10px' }}>
          <Download size={13} />
          Download .glb
        </button>
      </div>

      {loadError && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'rgba(244,246,249,0.92)',
            color: 'var(--accent-red)',
            fontWeight: 600,
          }}
        >
          {loadError}
        </div>
      )}
    </div>
  );
};
