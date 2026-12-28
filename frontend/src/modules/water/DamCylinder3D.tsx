import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../../components/three/LocalSceneCanvas';
import * as THREE from 'three';
import { Crosshair, Droplets } from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useWaterStore } from './useWaterStore';
import { getDamFillColorHex } from './utils';
import type { DamItem, WaterDamsResponse } from './types';

interface DamCylinderSceneProps {
  fillPct: number;
  colorHex: string;
}

function DamCylinderScene({ fillPct, colorHex }: DamCylinderSceneProps) {
  const waterBodyRef = useRef<THREE.Mesh>(null);
  const waveSurfaceRef = useRef<THREE.Mesh>(null);
  const bubblesRef = useRef<THREE.Points>(null);
  const ringRef = useRef<THREE.Mesh>(null);
  const waterMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const waveMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const lightRef = useRef<THREE.PointLight>(null);

  const targetColor = useMemo(() => new THREE.Color(colorHex), [colorHex]);

  // Subdivided disc (12x12 = 169 verts) for smooth low-overhead 3D water ripples
  const waveGeometry = useMemo(() => {
    const geo = new THREE.PlaneGeometry(1.18, 1.18, 12, 12);
    const pos = geo.attributes.position;
    const radius = 0.58;
    for (let i = 0; i < pos.count; i += 1) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      const r = Math.hypot(x, y);
      if (r > radius) {
        const scale = radius / r;
        pos.setXY(i, x * scale, y * scale);
      }
    }
    geo.computeVertexNormals();
    return geo;
  }, []);

  // Rising micro-bubbles inside the water reservoir
  const bubbleSeeds = useMemo(() => {
    const count = 42;
    const positions = new Float32Array(count * 3);
    const speeds = new Float32Array(count);
    for (let i = 0; i < count; i += 1) {
      const angle = (i * 2.39996) % (Math.PI * 2);
      const r = 0.1 + ((i * 37) % 100) / 100 * 0.4;
      positions[i * 3] = Math.cos(angle) * r;
      positions[i * 3 + 1] = -0.7 + ((i * 19) % 100) / 100 * 1.3;
      positions[i * 3 + 2] = Math.sin(angle) * r;
      speeds[i] = 0.18 + ((i * 13) % 10) * 0.025;
    }
    return { positions, speeds, count };
  }, []);

  const currentLevelRef = useRef(Math.max(0.08, Math.min(0.98, fillPct / 100)));
  const waveFrameRef = useRef(0);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const totalH = 1.54;
    const targetLevel = Math.max(0.06, Math.min(0.98, fillPct / 100));
    currentLevelRef.current = THREE.MathUtils.lerp(
      currentLevelRef.current,
      targetLevel,
      Math.min(1, delta * 3.8),
    );
    const lvl = currentLevelRef.current;
    const bottomY = -totalH / 2;
    const surfaceY = bottomY + totalH * lvl;

    if (waterBodyRef.current) {
      waterBodyRef.current.scale.y = lvl;
      waterBodyRef.current.position.y = bottomY + (totalH * lvl) / 2;
    }

    if (waveSurfaceRef.current) {
      waveSurfaceRef.current.position.y = surfaceY + 0.006;
      waveFrameRef.current += 1;
      // Throttle vertex displacement & normal recomputation to every 3rd frame (~20 Hz)
      if (waveFrameRef.current % 3 === 0) {
        const pos = waveGeometry.attributes.position;
        for (let i = 0; i < pos.count; i += 1) {
          const x = pos.getX(i);
          const y = pos.getY(i);
          const dist = Math.hypot(x, y);
          const edgeFade = Math.max(0, 1 - (dist / 0.6) * 0.75);
          const z =
            (Math.sin(x * 7.5 + t * 2.8) * 0.024 +
              Math.cos(y * 8.2 - t * 2.2) * 0.02 +
              Math.sin(dist * 12 - t * 3.4) * 0.015) *
            edgeFade;
          pos.setZ(i, z);
        }
        pos.needsUpdate = true;
        waveGeometry.computeVertexNormals();
      }
    }

    if (bubblesRef.current) {
      const attr = bubblesRef.current.geometry.attributes.position as THREE.BufferAttribute;
      for (let i = 0; i < bubbleSeeds.count; i += 1) {
        let by = attr.getY(i) + bubbleSeeds.speeds[i] * delta;
        if (by > surfaceY - 0.04) {
          by = bottomY + 0.04;
        }
        attr.setY(i, by);
      }
      attr.needsUpdate = true;
      bubblesRef.current.rotation.y += delta * 0.16;
    }

    if (ringRef.current) {
      ringRef.current.rotation.z += delta * 0.4;
    }

    if (waterMatRef.current) {
      waterMatRef.current.color.lerp(targetColor, Math.min(1, delta * 4));
      waterMatRef.current.emissive.lerp(targetColor, Math.min(1, delta * 4));
    }
    if (waveMatRef.current) {
      waveMatRef.current.color.lerp(targetColor, Math.min(1, delta * 4));
      waveMatRef.current.emissive.lerp(targetColor, Math.min(1, delta * 4));
    }
    if (lightRef.current) {
      lightRef.current.color.lerp(targetColor, Math.min(1, delta * 4));
    }
  });

  return (
    <group position={[0, -0.06, 0]}>
      <ambientLight intensity={0.48} />
      <directionalLight position={[2.8, 5, 3.6]} intensity={1.05} color="#e0f2fe" />
      <pointLight ref={lightRef} position={[0, 0.45, 1.6]} intensity={2.4} distance={6} />

      {/* Base pedestal */}
      <mesh position={[0, -0.84, 0]}>
        <cylinderGeometry args={[0.82, 0.94, 0.13, 36]} />
        <meshStandardMaterial
          color="#0a182d"
          metalness={0.82}
          roughness={0.22}
          emissive="#0c2642"
          emissiveIntensity={0.55}
        />
      </mesh>

      {/* Glowing telemetry base ring */}
      <mesh ref={ringRef} position={[0, -0.77, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.68, 0.84, 36]} />
        <meshBasicMaterial color={colorHex} transparent opacity={0.5} side={THREE.DoubleSide} />
      </mesh>

      {/* Outer translucent glass reservoir vessel */}
      <mesh position={[0, 0, 0]}>
        <cylinderGeometry args={[0.64, 0.64, 1.6, 36, 1, true]} />
        <meshStandardMaterial
          color="#bae6fd"
          transparent
          opacity={0.14}
          roughness={0.1}
          metalness={0.45}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>

      {/* Gauge graduation rings at 25%, 50%, 75%, 100% */}
      {[-0.38, 0, 0.38, 0.78].map((yPos, idx) => (
        <mesh key={idx} position={[0, yPos, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.645, idx === 3 ? 0.018 : 0.008, 8, 48]} />
          <meshBasicMaterial
            color={idx === 3 ? '#38bdf8' : '#7dd3fc'}
            transparent
            opacity={idx === 3 ? 0.75 : 0.25}
          />
        </mesh>
      ))}

      {/* Dynamic glowing water body */}
      <mesh ref={waterBodyRef} position={[0, -0.2, 0]}>
        <cylinderGeometry args={[0.585, 0.585, 1.54, 32]} />
        <meshStandardMaterial
          ref={waterMatRef}
          color={colorHex}
          emissive={colorHex}
          emissiveIntensity={0.55}
          transparent
          opacity={0.78}
          roughness={0.18}
          metalness={0.2}
        />
      </mesh>

      {/* Animated rippling 3D water top surface */}
      <mesh
        ref={waveSurfaceRef}
        geometry={waveGeometry}
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, 0, 0]}
      >
        <meshStandardMaterial
          ref={waveMatRef}
          color={colorHex}
          emissive={colorHex}
          emissiveIntensity={0.85}
          transparent
          opacity={0.92}
          roughness={0.12}
          metalness={0.35}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Rising micro-bubbles */}
      <points ref={bubblesRef}>
        <bufferGeometry>
          <bufferAttribute
            attach="attributes-position"
            args={[bubbleSeeds.positions, 3]}
          />
        </bufferGeometry>
        <pointsMaterial
          color="#e0f2fe"
          size={0.04}
          transparent
          opacity={0.75}
          sizeAttenuation
        />
      </points>
    </group>
  );
}

interface DamCylinder3DProps {
  damsData?: WaterDamsResponse;
}

export function DamCylinder3D({ damsData }: DamCylinder3DProps) {
  const selectedDamId = useWaterStore((s) => s.selectedDamId);
  const selectDam = useWaterStore((s) => s.selectDam);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const dams = damsData?.dams ?? [];
  const selectedDam: DamItem | null = useMemo(
    () => (selectedDamId ? dams.find((d) => d.id === selectedDamId) ?? null : null),
    [dams, selectedDamId],
  );

  const displayName = selectedDam
    ? selectedDam.name.toLowerCase().includes('baraj')
      ? selectedDam.name
      : `${selectedDam.name} Barajı`
    : 'Baraj Geneli';
  const fillPct = selectedDam
    ? selectedDam.fill_pct
    : damsData?.weighted_fill_pct ?? 64.2;
  const currentMcm = selectedDam
    ? selectedDam.current_mcm
    : damsData?.current_volume_mcm ?? 0;
  const capacityMcm = selectedDam
    ? selectedDam.capacity_mcm
    : damsData?.total_capacity_mcm ?? 0;
  const dailySupply = selectedDam
    ? selectedDam.daily_supply_m3
    : damsData?.daily_supply_m3 ?? 0;

  const colorHex = getDamFillColorHex(fillPct);

  const handleFlyToDam = () => {
    if (!selectedDam) return;
    flyToTarget({
      lng: selectedDam.lng,
      lat: selectedDam.lat,
      zoom: 12.2,
      pitch: 54,
      bearing: -15,
      duration: 1500,
      presetId: 'custom',
    });
  };

  return (
    <div className="hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-cyan-300/85">
            <Droplets className="h-3 w-3 text-cyan-400" />
            3B Baraj Doluluk Silindiri
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">
            {displayName}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {selectedDam && (
            <button
              type="button"
              onClick={handleFlyToDam}
              title="Baraja Kamerayı Odakla"
              className="rounded-md border border-cyan-500/30 bg-cyan-500/10 p-1 text-cyan-300 transition hover:bg-cyan-500/25 hover:text-white cursor-pointer"
            >
              <Crosshair className="h-3 w-3" />
            </button>
          )}
          <span
            className="rounded-md border px-1.5 py-0.5 font-mono text-[11px] font-bold tabular-nums"
            style={{
              borderColor: `${colorHex}55`,
              backgroundColor: `${colorHex}1a`,
              color: colorHex,
            }}
          >
            %{fillPct.toFixed(1)}
          </span>
        </div>
      </div>

      {/* 3D R3F View + Live Dam Telemetry */}
      <div className="mt-1.5 grid grid-cols-[124px_1fr] items-center gap-3">
        <div className="relative h-[136px] w-[124px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.8, 3.15]} fov={36} />
            <DamCylinderScene fillPct={fillPct} colorHex={colorHex} />
            <OrbitControls
              enableZoom={false}
              enablePan={false}
              autoRotate
              autoRotateSpeed={1.1}
              maxPolarAngle={Math.PI / 1.9}
              minPolarAngle={Math.PI / 4.5}
            />
          </LocalSceneCanvas>
        </div>

        <div className="space-y-2 pr-0.5">
          <div>
            <div
              className="font-mono text-2xl font-bold leading-none tabular-nums"
              style={{ color: colorHex }}
            >
              %{fillPct.toFixed(1)}
            </div>
            <div className="mt-1 text-[10px] text-slate-400">
              {selectedDam
                ? `${selectedDam.side === 'europe' ? 'Avrupa' : selectedDam.side === 'asia' ? 'Anadolu' : selectedDam.side} Yakası`
                : `${dams.length || 0} Baraj Ağırlıklı Ortalama`}
            </div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${Math.max(0, Math.min(100, fillPct))}%`,
                background: `linear-gradient(90deg, ${colorHex}88, ${colorHex})`,
                boxShadow: `0 0 12px ${colorHex}`,
              }}
            />
          </div>

          <div className="grid grid-cols-2 gap-1.5 text-[10px]">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Hacim</div>
              <div className="font-mono font-semibold text-slate-100 tabular-nums">
                {formatNumber(currentMcm, 1)} / {formatNumber(capacityMcm, 0)}
                <span className="ml-0.5 text-[9px] text-slate-400">hm³</span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Günlük Arz</div>
              <div className="font-mono font-semibold text-cyan-300 tabular-nums">
                {formatCompact(dailySupply)}
                <span className="ml-0.5 text-[9px] text-slate-400">m³</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Quick Dam Selector Pills */}
      <div className="mt-2.5 flex flex-wrap gap-1 border-t border-cyan-500/12 pt-2">
        <button
          type="button"
          onClick={() => selectDam(null)}
          className={cn(
            'rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer',
            selectedDamId === null
              ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-100'
              : 'border-slate-700/70 bg-slate-900/60 text-slate-400 hover:border-cyan-500/30 hover:text-slate-200',
          )}
        >
          Genel
        </button>
        {dams.map((dam) => {
          const active = selectedDamId === dam.id;
          return (
            <button
              key={dam.id}
              type="button"
              onClick={() => selectDam(dam.id)}
              className={cn(
                'rounded-md border px-2 py-0.5 text-[10px] font-medium transition cursor-pointer',
                active
                  ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-100'
                  : 'border-slate-700/70 bg-slate-900/60 text-slate-400 hover:border-cyan-500/30 hover:text-slate-200',
              )}
            >
              {dam.name}
            </button>
          );
        })}
      </div>
    </div>
  );
}
