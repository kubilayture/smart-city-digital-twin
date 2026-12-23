# Sistem Mimarisi & Teknik Tasarım

**Akıllı Şehir Dijital İkiz (`smart-city-digital-twin`)**, çekirdek koda dokunmadan yeni illerin bağımsız eklenti (`City-Pack`) olarak bağlanabildiği, tamamen Docker üzerinde çalışan 7 konteynerli, gerçek zamanlı coğrafi (GIS) ve simülasyon odaklı bir dijital ikiz platformudur.

---

## 1. Yüksek Seviye Konteyner Topolojisi

```mermaid
flowchart TB
    User["Tarayıcı (MapLibre 3B + Deck.gl + R3F + ECharts)"]
    Nginx["Nginx Reverse Proxy (:3000)"]

    subgraph Frontend["Frontend Konteyneri"]
        Vite["React 19 + TypeScript + Zustand + TanStack Query/Table"]
    end

    subgraph Backend["Backend & Worker Katmanı"]
        API["FastAPI REST + WebSocket (:8000)"]
        Worker["Async Multi-City Telemetry Worker (5s tick)"]
        Registry["Auto-Discovering CityPack Registry"]
        Pool["CityEnginePool (İzole 6-Modül Motor Havuzu)"]
    end

    subgraph Data["Veri & Karo Katmanı"]
        PG["PostgreSQL 16 + PostGIS + TimescaleDB"]
        Redis["Redis 7 (Pub/Sub + Sim State + Feed Cache)"]
        Martin["Martin PostGIS MVT Tile Server (:3001)"]
    end

    subgraph External["Ücretsiz Canlı Açık Veri Kaynakları"]
        OM["Open-Meteo (Hava, Hava Kalitesi EAQI, 14g Hidroloji)"]
        EMSC["EMSC Seismic Portal (Canlı Bölgesel Depremler)"]
        IBB["İBB Açık Veri Portalı (CKAN)"]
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

## 2. Modüler Çoklu İl (`City-Pack`) İzolasyon Mimarisi

Platform, çekirdek koda dokunmadan yeni illerin bağımsız eklenti olarak eklenebilmesi için 4 katmanlı izolasyon uygular:

1. **Veritabanı İzolasyonu:** `cities` kayıt tablosu + `districts`, `neighborhoods`, `infra_nodes`, `infra_edges`, `facilities`, `scenarios`, `alerts` tablolarında indekslenmiş `city_slug` ayrımı ve `telemetry_ts` TimescaleDB hipertablosunda `entity_id = city_slug`.
2. **Otomatik Eklenti Keşfi (`app/cities/registry.py`):** Açılışta `backend/app/cities/*/pack.py` modüllerini tarar, `CITY_PACK` manifestini senkronize eder, seed fonksiyonunu çalıştırır ve varsa paket içindeki gerçek `districts.geojson` (`geoBoundaries-TUR-ADM2`) sınırlarını PostGIS'e uygular.
3. **İzole Motor Havuzu (`app/core/city_pool.py`):** `CityEnginePool[T]`, her kayıtlı il için ayrı `Water`, `Traffic`, `Energy`, `Health`, `Education` ve `Cascade` motor örnekleri tutar. Redis durum anahtarları `twin:sim:{city}:{domain}:state` şeklinde ayrılmıştır.
4. **İstemci & WebSocket İzolasyonu:** `useCommandStore.activeCitySlug` değiştiğinde tüm React Query anahtarları, API istekleri (`?city=...`), 3B kamera hedefleri, alt bar demo senaryoları, pilot filtreleri ve WebSocket `telemetry.tick` / `alerts.new` akışları yalnızca aktif ile göre işlenir.

---

## 3. 6 Altyapı Simülasyon Motoru (Mühendislik Özeti)

| Modül | Model / Algoritma | Temel Çıktılar & Çapraz Bağlantı |
|---|---|---|
| **Su (`water`)** | NetworkX yönlü hidrolik DAG + basınç düşümü + yedek ring çekvalfi + memba basıncına bağlı boru patlağı debisi | Kapatılan vanaya göre susuz/düşük basınçlı mahalleler, sokaklar, kritik tesisler (hastane/okul) |
| **Ulaşım (`traffic`)** | FHWA BPR hacim-gecikme formülü ($\alpha=0.15, \beta=4.0$) + kapalı kesim için `k=3` en kısa alternatif güzergah yönlendirmesi | Kilitlenen sokaklar, ortalama hız, yönlendirilen araç/saat, eğitim servis piki (`+8%`) bağlantısı |
| **Enerji (`energy`)** | 154 kV → 34.5 kV besleme ağacı + 34.5 kV yedek ring kablo termal kapasite ve $\cos\varphi = 0.92$ yük aktarım optimizasyonu | Kesilen MW, yedek aktarım arkları, jeneratörle çalışan hastaneler |
| **Sağlık (`health`)** | Trafik-bağımlı 112 ambulans hız modeli + 5/10/15 dk izokron poligonları (1.2 dk çıkış süresi dahil) + %96 taşma otomatik hasta sevki | 3B erişim halkaları, kapsanan nüfus, en yakın 6 hastane ETA ve sevk arkları |
| **Eğitim (`education`)** | 800 m / 1.1 km yürüme + 2.2x servis erişim halkaları + yeni tesis yerleştirmede 2.6 km içindeki yoğun okullara öğrenci aktarımı | Derslik başı öğrenci düşüşü, sabah/akşam servis trafik zonları |
| **Çapraz Kriz (`cascade`)** | 5 motoru tek orkestratörde koordine eden çok-alanlı kaskad motoru + mahalle bazlı nüfus tekilleştirme (`max`) | 0–100 birleşik risk skoru, 5 eksenli radar, 3B zincir arkları ve zaman çizelgesi |

---

## 4. Veri Şeffaflığı Matrisi (Gerçek vs. Hibrit Simülasyon)

| Veri Katmanı | Kaynak | Tür |
|---|---|---|
| 3B Harita Altlığı & Binalar | OpenFreeMap / OpenStreetMap | **%100 Gerçek** |
| 64 İlçe İdari Sınır Poligonları (39 İstanbul + 25 Ankara) | geoBoundaries TUR ADM2 (CC-BY 4.0) → PostGIS & Martin MVT | **%100 Gerçek** |
| Anlık Hava Durumu & Enerji Yük Eşleşmesi | Open-Meteo Forecast API (Canlı, anahtarsız) | **%100 Gerçek** |
| Anlık Hava Kalitesi (EAQI, PM2.5, PM10, NO2, O3) | Open-Meteo Air Quality API (Canlı, anahtarsız) | **%100 Gerçek** |
| 14 Günlük Baraj Havzası Yağış & Buharlaşma | Open-Meteo Daily Hydrology (Canlı, anahtarsız) | **%100 Gerçek** |
| Bölgesel Deprem Akışı | EMSC Seismic Portal FDSNWS (Canlı, anahtarsız) | **%100 Gerçek** |
| Açık Veri Kataloğu Keşfi | İBB Açık Veri Portalı CKAN API (298 veri seti) | **%100 Gerçek** |
| İlçe Nüfus, Baraj Kapasiteleri, Hastane/Raylı Hat İsimleri | TÜİK / İSKİ / ASKİ / Metro İstanbul / EGO referans verileri | **Gerçek Referans** |
| Vana/Trafo/Cadde Topolojisi & Anlık 5 sn Sensör Akışı | Mühendislik graf modeli + TimescaleDB mean-reverting worker | **Hibrit Simülasyon** |
