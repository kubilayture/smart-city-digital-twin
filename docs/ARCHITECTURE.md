# Sistem Mimarisi & Teknik Tasarım

**Akıllı Şehir Dijital İkiz (`smart-city-digital-twin`)**, çekirdek koda dokunmadan yeni illerin bağımsız eklenti (`City-Pack`) olarak bağlanabildiği, SOLID prensiplerine uygun modüler monolit yapıda, tamamen Docker üzerinde çalışan 7 konteynerli, gerçek zamanlı coğrafi (GIS) ve simülasyon odaklı bir dijital ikiz platformudur.

---

## 1. Yüksek Seviye Konteyner Topolojisi

```mermaid
flowchart TB
    User["Tarayıcı (MapLibre MSAA 3B + Deck.gl LOD + R3F + ECharts)"]
    Nginx["Nginx Reverse Proxy (:3000)"]

    subgraph Frontend["Frontend Konteyneri (Lazy Code-Split)"]
        Vite["React 19 + TypeScript + MODULE_REGISTRY + Sliced Zustand + TanStack Query"]
    end

    subgraph Backend["Backend & Worker Katmanı (SOLID Modular Monolith)"]
        API["FastAPI Thin Routers + Domain Services + Scoped WS (:8000)"]
        Worker["Async Multi-City Telemetry Worker (5s tick)"]
        Registry["Auto-Discovering CityPack Registry"]
        Pool["SimulationRegistry + Per-City asyncio.Lock + CityEnginePool"]
    end

    subgraph Data["Veri & Karo Katmanı"]
        PG["PostgreSQL 16 + PostGIS + TimescaleDB"]
        Redis["Redis 7 (Pub/Sub + Sim State + Feed Cache)"]
        Martin["Martin PostGIS MVT Tile Server (:3001)"]
    end

    subgraph External["Ücretsiz Canlı Açık Veri Kaynakları"]
        OM["Open-Meteo (Hava, Hava Kalitesi EAQI, 14g Hidroloji)"]
        EMSC["EMSC Seismic Portal (Canlı Bölgesel Depremler)"]
        IBB["Açık Veri Portalları (CKAN)"]
        OFM["OpenFreeMap (3B Vektör Altlık & Bina Katmanı)"]
    end

    User --> Nginx
    Nginx -->|/| Vite
    Nginx -->|/api/v1, /ws/live| API
    Nginx -->|/tiles/| Martin

    API --> Registry
    API --> Pool
    API --> PG
    API --> Redis
    API --> OM
    API --> EMSC
    API --> IBB
    Worker --> PG
    Worker --> Redis
    Martin --> PG
    User --> OFM
```

---

## 2. Backend SOLID Modüler Monolit Mimarisi

Backend (`backend/app/`) tek sorumluluk ilkesine (SRP) göre katmanlandırılmış, bağımsız alan (bounded-context) paketlerinden oluşur:

```text
backend/app/
├── core/                  # SimulationRegistry, CityEnginePool, per-city asyncio.Lock,
│                          # geo_math, geometry_lod (zoom/bbox), redis/ws/config altyapısı
├── cities/                # Otomatik keşfedilen izole il eklentileri (CityPack)
│   ├── base.py            # CityPack, CameraConfig, CityKpiProfile, CityGeographyPolicy
│   ├── registry.py        # Açılışta cities/*/pack.py tarama ve PostGIS ADM2 senkronizasyonu
│   ├── istanbul/          # 39 ilçe ADM2, 38 landmark, pilotlar, demo_presets, seeder paketi
│   └── ankara/            # 25 ilçe ADM2, 12 landmark, pilotlar, demo_presets, seeder paketi
├── modules/               # Her altyapı alanı için bağımsız paket
│   ├── water/             # engine/ (graph, solver, impact, state) + service.py + router.py
│   ├── traffic/           # engine/ (bpr, routing, incidents, impact) + service.py + router.py
│   ├── energy/            # engine/ (grid, transfer, impact) + service.py + router.py
│   ├── health/            # engine/ (isochrone, surge, diversion) + service.py + router.py
│   ├── education/         # engine/ (placement, relief, rush_hour) + service.py + router.py
│   ├── cascade/           # orchestrator, comparator, presets, models + service.py + router.py
│   └── copilot/           # parser, actions, briefing + service.py + router.py
├── services/
│   ├── geo/               # ADM2 PostGIS sınırları, LOD sadeleştirme, ETag & GZip servisi
│   └── telemetry/         # TimescaleDB 4D zaman makinesi, KPI profili & canlı besleme
└── ingestion/             # Open-Meteo (hava/EAQI/hidroloji), EMSC deprem, CKAN bağlayıcıları
```

### 4 Katmanlı Çoklu İl (`City-Pack`) İzolasyonu

1. **Veritabanı İzolasyonu:** `cities` kayıt tablosu + `districts`, `neighborhoods`, `infra_nodes`, `infra_edges`, `facilities`, `scenarios`, `alerts` tablolarında indekslenmiş `city_slug` ayrımı ve `telemetry_ts` TimescaleDB hipertablosunda `entity_id = city_slug`.
2. **Otomatik Eklenti Keşfi (`app/cities/registry.py`):** Açılışta `backend/app/cities/*/pack.py` modüllerini tarar, `CITY_PACK` manifestini senkronize eder, seed fonksiyonunu çalıştırır ve paket içindeki gerçek `districts.geojson` (`geoBoundaries-TUR-ADM2`) sınırlarını PostGIS'e yazar.
3. **Eşzamanlılık Güvenli Motor Havuzu (`SimulationRegistry` + `CityEnginePool`):** Her il kendi 6 motor örneğini izole çalıştırır; eşzamanlı simülasyon mutasyonları il bazlı `asyncio.Lock` ve veritabanı rollback korumasıyla yönetilir. Redis anahtarları `twin:sim:{city}:{domain}:state` olarak ayrılır.
4. **Şehir-Kapsamlı WebSocket & Manifest İstemci İzolasyonu:** İstemci bağlandığında ve il değiştirdiğinde `/ws/live` kanalına `{"type": "subscribe", "city": "<slug>"}` gönderir. `CityManifest` üzerinden `landmarks`, `demo_presets` ve kurum markaları (`Su (İSKİ)` / `Su (ASKİ)`) dinamik yüklenir.

---

## 3. Frontend Modüler Mimari & 60 FPS LOD Motoru

Frontend (`frontend/src/`) büyük monolitik bileşenlerden arındırılarak yüksek performanslı, lazy-loaded modüler yapıya dönüştürülmüştür:

- **Deklaratif Modül Kaydı (`modules/registry.ts`):** `MODULE_REGISTRY`, her domain modülünün `AnalyticsPanel`, `MapBridge`, `ControlPopover` ve `BottomBar` bileşenlerini `React.lazy` ile dinamik yükler; ana paket (`index.js`) **~83 kB gzip** seviyesindedir.
- **Parçalı Durum Yönetimi (`store/slices/`):** `useCommandStore`, `citySlice`, `mapSlice`, `hudSlice` ve `telemetrySlice` dilimlerinden oluşur. `registerCityResetCallback` mekanizması ile şehir değişiminde 6 modül store'unun tüm seçili öğeleri, popover ve pin modları otomatik temizlenir.
- **Harita Motoru, Prosedürel 3B Cepheler & İkonik Yapılar (`map/`):**
  - `IstanbulMap.tsx` ince orkestratördür (~150 satır); mantık `map/hooks/{useMapLibreInstance, useNativeBoundaryLayers, useBaseDeckLayers, useDeckAnimationLoop}.ts` kancalarına ayrılmıştır.
  - **Gerçek 3B Arazi Topoğrafyası & Deck.gl Kot Adaptörü (`map/terrainManager.ts`, `map/terrainElevation.ts`):** AWS Open Data Terrarium DEM karoları (`raster-dem`) + tema uyumlu kabartma gölgelendirme (`hillshade`) + ufuk atmosferi (`setSky`) + `3B Arazi` aç/kapa anahtarı; merkezi `liftLayersForTerrain` adaptörü tüm Deck.gl katmanlarını (`PathLayer`, `TripsLayer`, `ScatterplotLayer`, `ColumnLayer`, `TextLayer`, `ArcLayer`, `GeoJsonLayer`) hem İstanbul yamaçlarına hem Ankara (~900–1.050 m) platosuna sıfır paralaksla oturtur.
  - **Mimari 3B Bina Gölgelendirmesi & Dinamik Atmosfer (`map/proceduralFacades.ts`):** Sahte pencere dokusu yerine yükseklik kademeli, dikey ortam gölgeli mimari 3B bloklar (`buildings-3d-body`), net çatı kapağı (`buildings-3d-roofs`), yol üstü katman sırası ve 1 tıkla **`Gece Işığı` / `Gün Batımı` / `Gündüz`** dinamik ışık/su/zemin paleti (60 FPS, sıfır dış API maliyeti).
  - İlçe ve mahalle sınır poligonları (`twin-districts-*`, `twin-neighborhoods-*`) doğrudan **MapLibre native MSAA fill/line katmanlarıyla** çizilir; böylece sürükleme (pan) sırasında kırılma ve titreme sıfırlanır.
  - **Oyun Tarzı Zoom LOD (`LOD 0 Makro`, `LOD 1 Bölge`, `LOD 2 Sokak`)** ve `bbox` uzamsal kırpma (culling), `WeakMap` sıfır-tahsisli (zero-alloc) Deck.gl tamponları ve GPU uniform animasyon döngüsü ile 59–60 FPS korunur.
  - Ortak Deck.gl fabrikaları (`map/deckPrimitives.ts`) ve şehir-bağımsız 3B silüet motoru (`map/istanbulSkyline3D.ts`) tüm katmanlarda tekrar kullanım sağlar.
- **Ortak Analitik UI Kiti & Kancalar:** `components/analytics/{EntityDataTable, ScenarioActionRow, DemandPresetSliderCard}.tsx`, `components/hud/Core3DCard.tsx` ve `hooks/{useDistrictFilterSync, useSaveScenarioAction, useSafeFlyTo}.ts` tüm analitik panellerde ortak kullanılır.

---

## 4. 6 Altyapı Simülasyon Motoru (Mühendislik Özeti)

| Modül | Model / Algoritma | Temel Çıktılar & Çapraz Bağlantı |
|---|---|---|
| **Su (`water`)** | NetworkX yönlü hidrolik DAG + basınç düşümü + yedek ring çekvalfi + memba basıncına bağlı boru patlağı debisi | Kapatılan vanaya göre susuz/düşük basınçlı mahalleler, sokaklar, kritik tesisler (hastane/okul) |
| **Ulaşım (`traffic`)** | FHWA BPR hacim-gecikme formülü ($\alpha=0.15, \beta=4.0$) + kapalı kesim için `k=3` en kısa alternatif güzergah yönlendirmesi | Kilitlenen sokaklar, ortalama hız, yönlendirilen araç/saat, eğitim servis piki (`+8%`) bağlantısı |
| **Enerji (`energy`)** | 154 kV → 34.5 kV besleme ağacı + 34.5 kV yedek ring kablo termal kapasite ve $\cos\varphi = 0.92$ yük aktarım optimizasyonu | Kesilen MW, yedek aktarım arkları, jeneratörle çalışan hastaneler |
| **Sağlık (`health`)** | Trafik-bağımlı 112 ambulans hız modeli + 5/10/15 dk izokron poligonları (1.2 dk çıkış süresi dahil) + %96 taşma otomatik hasta sevki | 3B erişim halkaları, kapsanan nüfus, en yakın 6 hastane ETA ve sevk arkları |
| **Eğitim (`education`)** | 800 m / 1.1 km yürüme + 2.2x servis erişim halkaları + yeni tesis yerleştirmede 2.6 km içindeki yoğun okullara öğrenci aktarımı | Derslik başı öğrenci düşüşü, sabah/akşam servis trafik zonları |
| **Çapraz Kriz (`cascade`)** | 5 motoru tek orkestratörde koordine eden çok-alanlı kaskad motoru + mahalle bazlı nüfus tekilleştirme (`max`) + **Bütçe ROI Yatırım Optimizatörü** | 0–100 birleşik risk skoru, 5 eksenli radar, 3B zincir arkları, zaman çizelgesi ve bütçe tavanına göre Öncesi/Sonrası ROI yatırım paketi |
| **Deprem & Enkaz (`earthquake`)** | GMPE yer ivmesi azalımı (PGA) + ilçe `Vs30` zemin büyütmesi + MMI şiddet + log-normal hasar kırılganlığı + en yakın **AFAD Toplanma Alanı** tahsisi | 3B sismik dalga, MMI haritası, ağır hasarlı bina tahmini, toplanma alanı doluluk/açık raporu ve 4-motor otomatik kuplajı |
| **Kentsel Sel (`flood`)** | **USDA SCS-CN** yüzey akışı + geçirimsiz yüzey oranı + dere yatağı / alt geçit drenaj kapasitesi + canlı Open-Meteo yağış aktarımı | 3B su derinlik sütunları (`m`), kapanan alt geçitler (`Traffic` kuplajı) ve su basan trafo riski (`Energy` kuplajı) |
| **Kuraklık / Raylı Çökme / UHI-GES** | 30–365g günlük su kütle dengesi + 4 politika şalteri; raylı/BRT yolcu kapasitesi × modal kayma → BPR; UHI yüzey sıcaklığı + Park/Soğuk Çatı/Çatı GES | Baraj Sıfır Günü & kazanılan gün sayısı, gereken ek ring otobüsü, `-MW` pik yük rahatlaması ve yıllık `CO₂`/TL tasarrufu |
| **Gerçek Olay Alarm İzleyici (`worker/alert_watcher.py`)** | EMSC deprem (`M>=3.0/4.0`), Open-Meteo EAQI (`>=60/80`), sıcak/don/fırtına/yağış ve 14g hidroloji eşik kontrolü + Redis dedup | `[GERÇEK VERİ]` vs `[SİMÜLASYON]` kaynak rozetli, haritada tek tıkla odaklanabilen otomatik operasyon alarmları |

---

## 5. Otomatik SOLID Mimari Kapıları & Test Altyapısı

Mimari bozulmayı önlemek için `backend/tests/unit/test_architecture_gates.py` ve `pyproject.toml` (Ruff) otomatik kontrol kapıları uygular:
- `app/modules/` içinde sabit il ismi veya sabit koordinat sızıntısı yasaktır.
- Router dosyaları ince delegasyon sınırında tutulur; iş mantığı `service.py` ve `engine/` içinde yer alır.
- Toplam **100 otomatik backend testi** (81 unit & mimari kapı testi, 9 API sözleşme/izolasyon testi, 10 simülasyon karakterizasyon testi) ve frontend `tsc -b && vite build` doğrulaması sürekli çalışır.

---

## 6. Veri Şeffaflığı Matrisi (Gerçek vs. Hibrit Simülasyon)

| Veri Katmanı | Kaynak | Tür |
|---|---|---|
| 3B Harita Altlığı & Binalar (Tüm İlçeler) | OpenFreeMap / OpenStreetMap | **%100 Gerçek** |
| 64 İlçe İdari Sınır Poligonları (39 İstanbul + 25 Ankara) | geoBoundaries TUR ADM2 (CC-BY 4.0) → PostGIS & Martin MVT | **%100 Gerçek** |
| Anlık Hava Durumu & Enerji Yük Eşleşmesi | Open-Meteo Forecast API (Canlı, anahtarsız) | **%100 Gerçek** |
| Anlık Hava Kalitesi (EAQI, PM2.5, PM10, NO2, O3) | Open-Meteo Air Quality API (Canlı, anahtarsız) | **%100 Gerçek** |
| 14 Günlük Baraj Havzası Yağış & Buharlaşma | Open-Meteo Daily Hydrology (Canlı, anahtarsız) | **%100 Gerçek** |
| Bölgesel Deprem Akışı | EMSC Seismic Portal FDSNWS (Canlı, anahtarsız) | **%100 Gerçek** |
| Açık Veri Kataloğu Keşfi | İBB Açık Veri Portalı CKAN API (298 veri seti) | **%100 Gerçek** |
| İlçe Nüfus, Baraj Kapasiteleri, Hastane/Raylı Hat İsimleri | TÜİK / İSKİ / ASKİ / Metro İstanbul / EGO referans verileri | **Gerçek Referans** |
| Vana/Trafo/Cadde Topolojisi & Anlık 5 sn Sensör Akışı | Mühendislik graf modeli + TimescaleDB mean-reverting worker | **Hibrit Simülasyon** |
