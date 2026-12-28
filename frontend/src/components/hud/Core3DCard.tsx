import type { ReactNode } from 'react';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../three/LocalSceneCanvas';
import { cn } from '../../lib/utils';

export interface Core3DCardProps {
  kickerIcon: ReactNode;
  kickerText: string;
  kickerClassName?: string;
  subtitle: string;
  badgeText?: string;
  badgeColorHex?: string;
  badgeSlot?: ReactNode;
  cardClassName?: string;
  cameraPosition?: [number, number, number];
  cameraFov?: number;
  autoRotateSpeed?: number;
  canvasWidthClass?: string;
  canvasHeightClass?: string;
  minPolarAngle?: number;
  maxPolarAngle?: number;
  scene: ReactNode;
  metrics: ReactNode;
  footer?: ReactNode;
}

export function Core3DCard({
  kickerIcon,
  kickerText,
  kickerClassName = 'text-cyan-300/85',
  subtitle,
  badgeText,
  badgeColorHex,
  badgeSlot,
  cardClassName,
  cameraPosition = [0, 0.2, 2.75],
  cameraFov = 38,
  autoRotateSpeed = 0.9,
  canvasWidthClass = 'w-[124px]',
  canvasHeightClass = 'h-[132px]',
  minPolarAngle,
  maxPolarAngle,
  scene,
  metrics,
  footer,
}: Core3DCardProps) {
  return (
    <div
      className={cn(
        'hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3 transition-all',
        cardClassName,
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div
            className={cn(
              'flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em]',
              kickerClassName,
            )}
          >
            {kickerIcon}
            {kickerText}
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">{subtitle}</div>
        </div>

        {badgeSlot ??
          (badgeText && badgeColorHex ? (
            <span
              className="shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[11px] font-bold tabular-nums"
              style={{
                borderColor: `${badgeColorHex}55`,
                backgroundColor: `${badgeColorHex}1c`,
                color: badgeColorHex,
              }}
            >
              {badgeText}
            </span>
          ) : null)}
      </div>

      <div className="mt-1.5 grid grid-cols-[auto_1fr] items-center gap-3">
        <div
          className={cn(
            'relative cursor-grab active:cursor-grabbing',
            canvasWidthClass,
            canvasHeightClass,
          )}
        >
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={cameraPosition} fov={cameraFov} />
            {scene}
            <OrbitControls
              enableZoom={false}
              enablePan={false}
              autoRotate
              autoRotateSpeed={autoRotateSpeed}
              minPolarAngle={minPolarAngle}
              maxPolarAngle={maxPolarAngle}
            />
          </LocalSceneCanvas>
        </div>

        <div className="space-y-2 pr-0.5">{metrics}</div>
      </div>

      {footer}
    </div>
  );
}
