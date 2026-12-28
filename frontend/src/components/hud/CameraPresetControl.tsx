import { Landmark, MapPin } from 'lucide-react';
import { getDistrictNameTr } from '../../lib/districts';
import { cn } from '../../lib/utils';
import type { CityManifest, SkylineLandmark } from '../../types';

interface CameraPresetControlProps {
  activeCity?: CityManifest;
  cameraPresetId?: string;
  selectedDistrictSlug: string | null;
  onSelectPreset: (presetId: string) => void;
  onSelectLandmark?: (lm: SkylineLandmark) => void;
}

export function CameraPresetControl({
  activeCity,
  cameraPresetId,
  selectedDistrictSlug,
  onSelectPreset,
  onSelectLandmark,
}: CameraPresetControlProps) {
  if (!activeCity) return null;

  const dynamicPresets = [
    { id: activeCity.slug, label: `${activeCity.name} Geneli`, isPilot: false },
    ...activeCity.pilots.map((p) => ({ id: p.slug, label: p.name, isPilot: true })),
  ];
  const iconicLandmarks = (activeCity.landmarks ?? []).filter(
    (lm) => lm.iconic && Number.isFinite(lm.lng) && Number.isFinite(lm.lat),
  );

  if (dynamicPresets.length === 0) return null;

  const presetIdSet = new Set(dynamicPresets.map((p) => p.id));
  const hasCustomSelectedDistrict =
    Boolean(selectedDistrictSlug) && !presetIdSet.has(selectedDistrictSlug!);
  const compactPresetValue =
    cameraPresetId && (presetIdSet.has(cameraPresetId) || cameraPresetId.startsWith('lm:'))
      ? cameraPresetId
      : hasCustomSelectedDistrict && selectedDistrictSlug
        ? selectedDistrictSlug
        : activeCity.slug;

  return (
    <div className="hidden shrink-0 items-center gap-1.5 md:flex">
      <div className="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border border-cyan-500/20 bg-slate-950/70 px-2.5 py-1.5 2xl:hidden">
        <MapPin className="h-3.5 w-3.5 shrink-0 text-cyan-300" />
        <span className="shrink-0 whitespace-nowrap text-[11px] font-medium text-slate-400">
          Odak:
        </span>
        <select
          aria-label="Hızlı Kamera Görünümü"
          value={compactPresetValue}
          onChange={(e) => {
            const next = e.target.value;
            if (next.startsWith('lm:') && onSelectLandmark) {
              const targetName = next.slice(3);
              const found = iconicLandmarks.find((lm) => lm.name === targetName);
              if (found) onSelectLandmark(found);
              return;
            }
            if (presetIdSet.has(next)) {
              onSelectPreset(next);
            }
          }}
          className="cursor-pointer whitespace-nowrap bg-transparent pr-1 text-xs font-semibold text-cyan-100 outline-none"
        >
          <optgroup label="İl & Pilot Bölgeler" className="bg-slate-950 text-slate-400">
            {dynamicPresets.map((preset) => (
              <option
                key={preset.id}
                value={preset.id}
                className="bg-slate-950 text-slate-100"
              >
                {preset.label}
              </option>
            ))}
            {hasCustomSelectedDistrict && selectedDistrictSlug && (
              <option value={selectedDistrictSlug} className="bg-slate-950 text-cyan-200">
                {getDistrictNameTr(selectedDistrictSlug)}
              </option>
            )}
          </optgroup>
          {iconicLandmarks.length > 0 && onSelectLandmark && (
            <optgroup label="İkonik 3B Yapılar" className="bg-slate-950 text-amber-300">
              {iconicLandmarks.map((lm) => (
                <option
                  key={lm.name}
                  value={`lm:${lm.name}`}
                  className="bg-slate-950 text-amber-200"
                >
                  {lm.name}
                </option>
              ))}
            </optgroup>
          )}
        </select>
      </div>

      <nav
        aria-label="Hızlı Kamera Görünümleri"
        className="hidden shrink-0 items-center gap-1 rounded-xl border border-cyan-500/15 bg-slate-950/60 p-1 2xl:flex"
      >
        {dynamicPresets.map((preset) => {
          const active = cameraPresetId === preset.id;
          return (
            <button
              key={preset.id}
              type="button"
              onClick={() => onSelectPreset(preset.id)}
              className={cn(
                'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all duration-200 cursor-pointer',
                active
                  ? 'bg-cyan-500/20 text-cyan-200 shadow-[inset_0_0_0_1px_rgba(56,189,248,0.45)]'
                  : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
              )}
            >
              <MapPin
                className={cn(
                  'h-3.5 w-3.5 shrink-0',
                  active ? 'text-cyan-300' : 'text-slate-500',
                )}
              />
              <span className="whitespace-nowrap">{preset.label}</span>
              {preset.isPilot && (
                <span
                  className={cn(
                    'shrink-0 whitespace-nowrap rounded px-1 py-0.5 text-[9px] font-semibold tracking-wider',
                    active
                      ? 'bg-cyan-400/25 text-cyan-200'
                      : 'bg-slate-800 text-cyan-400/80',
                  )}
                >
                  PİLOT
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {iconicLandmarks.length > 0 && onSelectLandmark && (
        <div className="hidden shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border border-amber-400/25 bg-slate-950/70 px-2.5 py-1.5 2xl:flex">
          <Landmark className="h-3.5 w-3.5 shrink-0 text-amber-300" />
          <select
            aria-label="İkonik 3B Yapıya Odaklan"
            value={cameraPresetId?.startsWith('lm:') ? cameraPresetId : ''}
            onChange={(e) => {
              const val = e.target.value;
              if (!val.startsWith('lm:')) return;
              const found = iconicLandmarks.find((lm) => lm.name === val.slice(3));
              if (found) onSelectLandmark(found);
            }}
            className="cursor-pointer whitespace-nowrap bg-transparent pr-1 text-xs font-semibold text-amber-200 outline-none"
          >
            <option value="" className="bg-slate-950 text-slate-400">
              İkonik 3B Yapılar
            </option>
            {iconicLandmarks.map((lm) => (
              <option key={lm.name} value={`lm:${lm.name}`} className="bg-slate-950 text-amber-100">
                {lm.name}
              </option>
            ))}
          </select>
        </div>
      )}
    </div>
  );
}
