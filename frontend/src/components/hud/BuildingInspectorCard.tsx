import { useState } from 'react';
import { Building2, Check, Copy, Layers, MapPin, Mountain, Ruler, X } from 'lucide-react';
import type { InspectedBuilding } from '../../map/hooks/useBuildingInspector';

interface BuildingInspectorCardProps {
  building: InspectedBuilding | null;
  onClose: () => void;
}

export function BuildingInspectorCard({ building, onClose }: BuildingInspectorCardProps) {
  const [copied, setCopied] = useState(false);

  if (!building) return null;

  const addr = building.address;
  const roadLine = addr?.road
    ? addr.house_number
      ? `${addr.road} No: ${addr.house_number}`
      : addr.road
    : null;

  const title = addr?.building_name || roadLine || 'Seçili 3B Yapı Bloğu';
  const subLocation = [addr?.neighbourhood, addr?.district, addr?.city]
    .filter(Boolean)
    .join(' · ');

  const coordsText = `${building.lat.toFixed(5)}, ${building.lng.toFixed(5)}`;

  const handleCopy = () => {
    try {
      navigator.clipboard?.writeText(coordsText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <div
      role="dialog"
      aria-label="3B Bina Bilgi Kartı"
      className="hud-glass pointer-events-auto fixed bottom-20 left-1/2 z-30 w-[min(92vw,370px)] -translate-x-1/2 rounded-2xl border border-cyan-400/35 bg-slate-950/92 p-3.5 text-slate-100 shadow-[0_14px_45px_rgba(2,6,23,0.78)] backdrop-blur-xl sm:left-48 sm:translate-x-0"
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2.5">
          <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-cyan-400/35 bg-cyan-500/15 text-cyan-300">
            <Building2 className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-cyan-300/90">
                3B Bina Bilgisi
              </span>
              {addr?.available && (
                <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[9px] font-semibold text-emerald-300">
                  {addr.cached ? 'OSM · Önbellek' : 'OSM · Canlı'}
                </span>
              )}
            </div>
            <h3 className="truncate text-sm font-bold text-white" title={title}>
              {building.loading ? 'Adres sorgulanıyor...' : title}
            </h3>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Bina bilgi kartını kapat"
          className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-white cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Address details */}
      <div className="mt-2.5 rounded-xl border border-slate-800/90 bg-slate-900/70 px-3 py-2 text-xs">
        {building.loading ? (
          <div className="space-y-1.5 py-0.5">
            <div className="h-3 w-4/5 animate-pulse rounded bg-slate-800" />
            <div className="h-2.5 w-3/5 animate-pulse rounded bg-slate-800/80" />
          </div>
        ) : addr?.available ? (
          <div className="space-y-1">
            {addr.building_name && roadLine && (
              <div className="flex items-center gap-1.5 text-slate-200">
                <MapPin className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                <span className="font-medium">{roadLine}</span>
              </div>
            )}
            {!addr.building_name && roadLine && !addr.house_number && (
              <div className="text-[11px] text-amber-300/85">
                Kapı no OSM kaydında bulunmuyor (en yakın cadde/sokak gösteriliyor)
              </div>
            )}
            {addr.building_name && addr.road && !addr.house_number && (
              <div className="text-[10.5px] text-slate-400">
                Kapı no OSM kaydında bulunmuyor
              </div>
            )}
            {subLocation && (
              <div className="text-[11.5px] text-slate-300">
                {subLocation}
                {addr.postcode ? ` · ${addr.postcode}` : ''}
              </div>
            )}
            {!roadLine && addr.display_name && (
              <div className="line-clamp-2 text-[11px] text-slate-300">{addr.display_name}</div>
            )}
          </div>
        ) : (
          <div className="text-[11px] text-slate-400">
            Adres servisi yanıt vermedi — haritadan okunan yapı ve topoğrafya metrikleri aşağıdadır.
          </div>
        )}
      </div>

      {/* Structural & topographic telemetry */}
      <div className="mt-2.5 grid grid-cols-3 gap-1.5">
        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 px-2.5 py-1.5">
          <div className="flex items-center gap-1 text-[10px] text-slate-400">
            <Ruler className="h-3 w-3 text-cyan-400" />
            <span>Yükseklik</span>
          </div>
          <div className="mt-0.5 font-mono text-xs font-bold text-slate-100">
            {building.heightM} m
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 px-2.5 py-1.5">
          <div className="flex items-center gap-1 text-[10px] text-slate-400">
            <Layers className="h-3 w-3 text-sky-400" />
            <span>Tahmini Kat</span>
          </div>
          <div className="mt-0.5 font-mono text-xs font-bold text-slate-100">
            ~{building.estimatedFloors} kat
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 px-2.5 py-1.5">
          <div className="flex items-center gap-1 text-[10px] text-slate-400">
            <Mountain className="h-3 w-3 text-emerald-400" />
            <span>Rakım</span>
          </div>
          <div className="mt-0.5 font-mono text-xs font-bold text-slate-100">
            {building.groundElevationM !== null ? `${building.groundElevationM} m` : '—'}
          </div>
        </div>
      </div>

      {/* Footer coordinates */}
      <div className="mt-2.5 flex items-center justify-between gap-2 text-[10.5px] text-slate-400">
        <span className="font-mono tabular-nums text-slate-400">{coordsText}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="flex items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300 transition hover:border-cyan-400/40 hover:text-cyan-200 cursor-pointer"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-emerald-400" />
              <span>Kopyalandı</span>
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" />
              <span>Koordinat</span>
            </>
          )}
        </button>
      </div>
    </div>
  );
}
