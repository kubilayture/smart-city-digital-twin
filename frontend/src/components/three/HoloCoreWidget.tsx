import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from './LocalSceneCanvas';
import * as THREE from 'three';

interface HoloCoreMeshProps {
  colorHex: string;
  level: number; // 0..1
}

function HoloCoreMesh({ colorHex, level }: HoloCoreMeshProps) {
  const outerRingRef = useRef<THREE.Mesh>(null);
  const innerRingRef = useRef<THREE.Mesh>(null);
  const coreFillRef = useRef<THREE.Mesh>(null);
  const particlesRef = useRef<THREE.Points>(null);

  const targetColor = useMemo(() => new THREE.Color(colorHex), [colorHex]);
  const fillMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const ringMatRef = useRef<THREE.MeshBasicMaterial>(null);
  const pointLightRef = useRef<THREE.PointLight>(null);

  const particlePositions = useMemo(() => {
    const count = 48;
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i += 1) {
      const angle = (i / count) * Math.PI * 2 * 3;
      const radius = 0.85 + (i % 5) * 0.14;
      arr[i * 3] = Math.cos(angle) * radius;
      arr[i * 3 + 1] = ((i / count) - 0.5) * 1.9;
      arr[i * 3 + 2] = Math.sin(angle) * radius;
    }
    return arr;
  }, []);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const clampedLevel = Math.max(0.12, Math.min(0.95, level));

    if (outerRingRef.current) {
      outerRingRef.current.rotation.z += delta * 0.55;
      outerRingRef.current.rotation.x = Math.PI / 2 + Math.sin(t * 0.7) * 0.14;
    }

    if (innerRingRef.current) {
      innerRingRef.current.rotation.z -= delta * 0.85;
      innerRingRef.current.rotation.y = Math.cos(t * 0.9) * 0.25;
    }

    if (coreFillRef.current) {
      const targetScaleY = clampedLevel;
      coreFillRef.current.scale.y = THREE.MathUtils.lerp(
        coreFillRef.current.scale.y,
        targetScaleY,
        Math.min(1, delta * 4.5),
      );
      const totalH = 1.5;
      coreFillRef.current.position.y = -totalH / 2 + (totalH * coreFillRef.current.scale.y) / 2;
      coreFillRef.current.rotation.y += delta * 0.35;
    }

    if (particlesRef.current) {
      particlesRef.current.rotation.y += delta * 0.22;
    }

    if (fillMatRef.current) {
      fillMatRef.current.color.lerp(targetColor, Math.min(1, delta * 4));
      fillMatRef.current.emissive.lerp(targetColor, Math.min(1, delta * 4));
    }

    if (ringMatRef.current) {
      ringMatRef.current.color.lerp(targetColor, Math.min(1, delta * 4));
    }

    if (pointLightRef.current) {
      pointLightRef.current.color.lerp(targetColor, Math.min(1, delta * 4));
    }
  });

  return (
    <group position={[0, -0.08, 0]}>
      <ambientLight intensity={0.45} />
      <directionalLight position={[3, 5, 4]} intensity={0.9} color="#e0f2fe" />
      <pointLight ref={pointLightRef} position={[0, 0.4, 1.5]} intensity={2.6} distance={6} />

      {/* Pedestal emitter base */}
      <mesh position={[0, -0.84, 0]}>
        <cylinderGeometry args={[0.92, 1.05, 0.12, 32]} />
        <meshStandardMaterial
          color="#0b1a30"
          metalness={0.8}
          roughness={0.25}
          emissive="#0c2847"
          emissiveIntensity={0.6}
        />
      </mesh>
      <mesh position={[0, -0.77, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.72, 0.94, 32]} />
        <meshBasicMaterial ref={ringMatRef} color={colorHex} transparent opacity={0.55} side={THREE.DoubleSide} />
      </mesh>

      {/* Outer translucent glass containment cylinder */}
      <mesh position={[0, 0, 0]}>
        <cylinderGeometry args={[0.66, 0.66, 1.58, 32, 1, true]} />
        <meshStandardMaterial
          color="#7dd3fc"
          transparent
          opacity={0.14}
          roughness={0.15}
          metalness={0.5}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>

      {/* Outer subtle wireframe tech cage */}
      <mesh position={[0, 0, 0]}>
        <cylinderGeometry args={[0.68, 0.68, 1.58, 16, 4, true]} />
        <meshBasicMaterial color="#38bdf8" wireframe transparent opacity={0.16} />
      </mesh>

      {/* Top containment cap ring */}
      <mesh position={[0, 0.79, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.66, 0.022, 12, 48]} />
        <meshStandardMaterial color="#38bdf8" emissive="#38bdf8" emissiveIntensity={0.7} />
      </mesh>

      {/* Dynamic glowing holographic level core */}
      <mesh ref={coreFillRef} position={[0, -0.25, 0]} scale={[1, Math.max(0.15, level), 1]}>
        <cylinderGeometry args={[0.56, 0.56, 1.5, 28]} />
        <meshStandardMaterial
          ref={fillMatRef}
          color={colorHex}
          emissive={colorHex}
          emissiveIntensity={0.75}
          transparent
          opacity={0.82}
          roughness={0.22}
          metalness={0.35}
        />
      </mesh>

      {/* Orbiting holographic data rings */}
      <mesh ref={outerRingRef} position={[0, 0.05, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.98, 0.015, 10, 64]} />
        <meshBasicMaterial color={colorHex} transparent opacity={0.62} />
      </mesh>

      <mesh ref={innerRingRef} position={[0, -0.1, 0]} rotation={[Math.PI / 2.6, 0.3, 0]}>
        <torusGeometry args={[0.84, 0.012, 10, 48]} />
        <meshBasicMaterial color="#7dd3fc" transparent opacity={0.4} />
      </mesh>

      {/* Ambient telemetry data points */}
      <points ref={particlesRef}>
        <bufferGeometry>
          <bufferAttribute
            attach="attributes-position"
            args={[particlePositions, 3]}
          />
        </bufferGeometry>
        <pointsMaterial
          color="#bae6fd"
          size={0.045}
          transparent
          opacity={0.75}
          sizeAttenuation
        />
      </points>
    </group>
  );
}

interface HoloCoreWidgetProps {
  title: string;
  valueText: string;
  unit: string;
  subtitle: string;
  colorHex: string;
  level: number;
}

export function HoloCoreWidget({
  title,
  valueText,
  unit,
  subtitle,
  colorHex,
  level,
}: HoloCoreWidgetProps) {
  const pct = Math.round(Math.max(0, Math.min(1, level)) * 100);

  return (
    <div className="hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-cyan-300/80">
            3B Holografik Çekirdek
          </div>
          <div className="mt-0.5 text-xs font-medium text-slate-200">{title}</div>
        </div>
        <span
          className="rounded-md border px-1.5 py-0.5 font-mono text-[11px] font-semibold"
          style={{
            borderColor: `${colorHex}55`,
            backgroundColor: `${colorHex}18`,
            color: colorHex,
          }}
        >
          %{pct}
        </span>
      </div>

      <div className="mt-1 grid grid-cols-[124px_1fr] items-center gap-3">
        <div className="relative h-[132px] w-[124px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.75, 3.25]} fov={36} />
            <HoloCoreMesh colorHex={colorHex} level={level} />
            <OrbitControls
              enableZoom={false}
              enablePan={false}
              autoRotate
              autoRotateSpeed={1.25}
              maxPolarAngle={Math.PI / 1.85}
              minPolarAngle={Math.PI / 4}
            />
          </LocalSceneCanvas>
        </div>

        <div className="space-y-2 pr-1">
          <div>
            <div
              className="font-mono text-2xl font-bold tracking-tight"
              style={{ color: colorHex }}
            >
              {valueText}
            </div>
            <div className="text-[11px] text-slate-400">{unit}</div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${pct}%`,
                background: `linear-gradient(90deg, ${colorHex}88, ${colorHex})`,
                boxShadow: `0 0 12px ${colorHex}`,
              }}
            />
          </div>

          <p className="text-[11px] leading-snug text-slate-400">{subtitle}</p>
        </div>
      </div>
    </div>
  );
}
