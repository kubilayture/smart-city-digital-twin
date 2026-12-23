# REST & WebSocket API Referansı

Tüm REST uç noktaları `http://localhost:3000/api/v1` (veya doğrudan `http://localhost:8000/api/v1`) altında sunulur. Etkileşimli OpenAPI/Swagger arayüzü: `http://localhost:8000/docs`.

> **Çoklu İl Parametresi:** Neredeyse tüm uç noktalar `?city=<slug>` parametresini destekler (varsayılan: `istanbul`, diğer örnek: `ankara`).

---

## 1. Sistem, Şehirler, Coğrafya & Telemetri

| Metot | Uç Nokta | Açıklama |
|---|---|---|
| `GET` | `/api/v1/health` | PostgreSQL, PostGIS, TimescaleDB, Redis ve aktif WebSocket istemci durumu |
| `GET` | `/api/v1/cities` | Otomatik keşfedilen tüm modüler `CityPack` manifestleri ve ilçe sayıları |
| `GET` | `/api/v1/overview/kpis?city=...` | Aktif il için 5-modül canlı KPI özeti ve toplamlar |
| `GET` | `/api/v1/geo/districts?city=...` | İlçelerin gerçek ADM2 PostGIS GeoJSON sınırları ve metrikleri |
| `GET` | `/api/v1/geo/pilot/{slug}?city=...` | Pilot ilçenin mahalle GeoJSON verileri |
| `GET` | `/api/v1/telemetry/history?domain=...&hours=24&city=...` | TimescaleDB zaman serisi geçmişi |
| `GET` | `/api/v1/telemetry/timeline?hours=24&city=...` | **4D Zaman Makinesi** için birleşik 5-modül saatlik oynatma kesitleri |
| `GET` | `/tiles/districts/{z}/{x}/{y}` | **Martin PostGIS MVT** canlı protobuf vektör karoları |

---

## 2. Gerçek Canlı Açık Veri Akışları (Anahtarsız)

| Metot | Uç Nokta | Kaynak |
|---|---|---|
| `GET` | `/api/v1/live/weather?city=...` | **Open-Meteo** anlık meteoroloji + enerji pik yük eşleşme indeksi |
| `GET` | `/api/v1/live/air-quality?city=...` | **Open-Meteo** canlı European AQI, PM2.5, PM10, NO2, Ozon |
| `GET` | `/api/v1/live/hydrology?city=...` | **Open-Meteo** 14 günlük baraj havzası yağış & ET0 buharlaşma dengesi |
| `GET` | `/api/v1/live/seismic?city=...` | **EMSC Seismic Portal** canlı bölgesel deprem kayıtları |
| `GET` | `/api/v1/ibb/status?city=...` | **İBB Açık Veri Portalı** CKAN veri seti bağlantı durumu |

---

## 3. Altyapı Simülasyon Motorları

### Su Şebekesi (`/api/v1/water`)
- `GET /dams?city=...` — Baraj doluluk oranları, kapasite (`hm³`) ve günlük arz (`m³/gün`)
- `GET /network?city=...&district=all` — Hidrolik düğüm/hat ağı ve etki özeti
- `POST /simulate/valve` — Vana açıklığı (`0.0` kapalı → `1.0` açık)
- `POST /simulate/burst` — Boru patlağı tetikleme / onarma
- `POST /simulate/reset` — Su simülasyonunu sıfırla

### Ulaşım & Trafik (`/api/v1/traffic`)
- `GET /network?city=...` — Yol ağı, BPR hız/doygunluk ve raylı sistem hatları
- `POST /simulate/incident` — Yol çalışması (`roadwork`), kaza (`accident`) veya tam kapatma (`closure`)
- `POST /simulate/demand` — Trafik talep çarpanı (`0.70–1.50`)
- `POST /simulate/reset` — Ulaşım simülasyonunu sıfırla

### Enerji Şebekesi (`/api/v1/energy`)
- `GET /network?city=...` — 154 kV / 34.5 kV şebeke, üretim karması ve yedek fider durumu
- `POST /simulate/fault` — Trafo/merkez arızası tetikleme ve otomatik yedek aktarım
- `POST /simulate/peak-load` — Pik yük çarpanı ve otomatik yedek aktarım anahtarı
- `POST /simulate/reset` — Enerji simülasyonunu sıfırla

### Sağlık & 112 Acil (`/api/v1/health`)
- `GET /network?city=...` — Hastane/ASM doluluk, boş yatak ve aktif sevk arkları
- `POST /simulate/isochrone` — Herhangi bir `(lng, lat)` noktası için trafik-bağımlı 5/10/15 dk 112 erişim poligonu
- `POST /simulate/surge` — Seçili hastaneye acil hasta yükü ekleme & otomatik taşma sevki
- `POST /simulate/reset` — Sağlık simülasyonunu sıfırla

### Eğitim & Kampüs (`/api/v1/education`)
- `GET /network?city=...` — Okul/kütüphane kapasitesi, derslik ortalaması ve kapsama halkaları
- `POST /simulate/place` — Haritada yeni ilkokul, lise veya kütüphane yerleştirip yoğunluk rahatlama analizi
- `POST /simulate/rush-hour` — Sabah/akşam okul servisi trafik modu (`normal`, `morning_dropoff`, `afternoon_pickup`)
- `POST /simulate/reset` — Eğitim simülasyonunu sıfırla

### Çapraz Kriz & What-If Senaryoları (`/api/v1/cascade`, `/api/v1/scenarios`)
- `GET /api/v1/cascade/presets?city=...` — Hazır çapraz kriz tatbikatları
- `GET /api/v1/cascade/status?city=...` — 5-eksenli risk skoru, odak noktaları ve zaman çizelgesi
- `POST /api/v1/cascade/run` — Seçili kriz tatbikatını tüm 5 motorda çalıştır
- `POST /api/v1/cascade/reset` — Tüm 5 motoru sıfırla
- `GET / POST / DELETE /api/v1/scenarios` — What-If senaryo CRUD
- `POST /api/v1/scenarios/{id}/apply` — Kayıtlı senaryoyu canlı motorlara geri yükle

### AI Şehir Komuta Copilot'u (`/api/v1/copilot`)
- `GET /api/v1/copilot/suggestions?city=...` — Aktif ile özel dinamik Türkçe operasyon önerileri
- `POST /api/v1/copilot/command` — Doğal Türkçe komut yürütme (`{ prompt, city }`) ve Markdown yönetici brifingi üretimi

---

## 4. Canlı WebSocket Akışı

- **Bağlantı:** `ws://localhost:3000/ws/live`
- **Olaylar:**
  - `telemetry.tick` — Her 5 saniyede bir her kayıtlı il için `city` etiketli 5-alan canlı metrik güncellemesi
  - `sim.state` — Simülasyon mutasyonlarında ilgili modüllerin anlık senkronizasyonu
  - `alerts.new` / `alerts.ack` — Gerçek zamanlı operasyon uyarıları
