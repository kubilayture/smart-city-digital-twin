# REST & WebSocket API Referansı

Tüm REST uç noktaları `http://localhost:3000/api/v1` (veya doğrudan `http://localhost:8000/api/v1`) altında sunulur. Etkileşimli OpenAPI/Swagger arayüzü: `http://localhost:8000/docs`. Tüm JSON yanıtları GZip sıkıştırma desteklidir.

> **Çoklu İl Parametresi:** Neredeyse tüm uç noktalar `?city=<slug>` parametresini destekler (varsayılan: `istanbul`, diğer örnek: `ankara`).

---

## 1. Sistem, Şehirler, Coğrafya (LOD) & Telemetri

| Metot | Uç Nokta | Açıklama |
|---|---|---|
| `GET` | `/api/v1/health` | PostgreSQL, PostGIS, TimescaleDB, Redis ve aktif WebSocket istemci durumu |
| `GET` | `/api/v1/cities` | Otomatik keşfedilen tüm modüler `CityPack` manifestleri (`branding`, `pilots`, `landmarks`, `demo_presets`, `districts_count`) |
| `GET` | `/api/v1/overview/kpis?city=...` | Aktif il için 5-modül canlı KPI özeti ve toplamlar |
| `GET` | `/api/v1/geo/districts?city=...&zoom=...&bbox=...` | İlçelerin gerçek ADM2 PostGIS GeoJSON sınırları (zoom'a göre dinamik LOD geometri sadeleştirme + ETag) |
| `GET` | `/api/v1/geo/pilot/{slug}?city=...` | Seçili ilçenin mahalle GeoJSON verileri |
| `GET` | `/api/v1/geo/reverse?lat=...&lng=...` | Tıklanan 3B bina için Redis önbellekli (24s TTL, 1 req/sn) OpenStreetMap Nominatim ters coğrafi kodlama (cadde, kapı no, mahalle, ilçe) |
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
| `GET` | `/api/v1/ibb/status?city=...` | Aktif il açık veri portalı (CKAN) bağlantı ve veri seti durumu |

---

## 3. Altyapı Simülasyon Motorları

> **Uzamsal Kırpma (`bbox`):** Tüm `GET /api/v1/{domain}/network` uç noktaları opsiyonel `bbox=minLng,minLat,maxLng,maxLat` parametresi ile görünür harita çerçevesine göre hafifletilmiş ağ yüklemesini destekler.

### Su Şebekesi (`/api/v1/water`)
- `GET /dams?city=...` — Baraj doluluk oranları, kapasite (`hm³`) ve günlük arz (`m³/gün`)
- `GET /network?city=...&district=all&bbox=...` — Hidrolik düğüm/hat ağı ve etki özeti
- `POST /simulate/valve` — Vana açıklığı (`0.0` kapalı → `1.0` açık)
- `POST /simulate/burst` — Boru patlağı tetikleme / onarma
- `POST /simulate/drought` — Canlı 14g hidroloji + 4 belediye tasarruf politikasıyla 30–365 günlük baraj "Sıfır Günü" projeksiyonu
- `POST /simulate/reset` — Su simülasyonunu sıfırla

### Ulaşım & Trafik (`/api/v1/traffic`)
- `GET /network?city=...&bbox=...` — Yol ağı, BPR hız/doygunluk ve raylı sistem hatları
- `POST /simulate/incident` — Yol çalışması (`roadwork`), kaza (`accident`) veya tam kapatma (`closure`)
- `POST /simulate/demand` — Trafik talep çarpanı (`0.70–1.50`)
- `GET /transit-disruption/status?city=...` — Aktif raylı/BRT kesinti durumu ve hat listesi
- `POST /simulate/transit-disruption` — Metro/Metrobüs/Marmaray/Raylı kesintisi, modal kayma BPR enjeksiyonu ve ek ring otobüsü hesabı
- `POST /simulate/reset` — Ulaşım simülasyonunu sıfırla

### Enerji Şebekesi (`/api/v1/energy`)
- `GET /network?city=...&bbox=...` — 154 kV / 34.5 kV şebeke, üretim karması ve yedek fider durumu
- `POST /simulate/fault` — Trafo/merkez arızası tetikleme ve otomatik yedek aktarım
- `POST /simulate/peak-load` — Pik yük çarpanı ve otomatik yedek aktarım anahtarı
- `GET /climate/status?city=...` — Canlı sıcaklık tabanlı Kentsel Isı Adası (UHI) odakları ve yerleştirilen müdahaleler
- `POST /climate/intervene` — Haritada Kent Parkı / Soğuk Çatı / Çatı GES yerleştirip `-MW` pik yük rahatlaması ve `CO₂` tasarrufu hesapla
- `POST /climate/reset` — İklim müdahalelerini sıfırla
- `POST /simulate/reset` — Enerji simülasyonunu sıfırla

### Sağlık & 112 Acil (`/api/v1/health`)
- `GET /network?city=...&bbox=...` — Hastane/ASM doluluk, boş yatak ve aktif sevk arkları
- `POST /simulate/isochrone` — Herhangi bir `(lng, lat)` noktası için trafik-bağımlı 5/10/15 dk 112 erişim poligonu
- `POST /simulate/surge` — Seçili hastaneye acil hasta yükü ekleme & otomatik taşma sevki
- `POST /simulate/reset` — Sağlık simülasyonunu sıfırla

### Eğitim & Kampüs (`/api/v1/education`)
- `GET /network?city=...&bbox=...` — Okul/kütüphane kapasitesi, derslik ortalaması ve kapsama halkaları
- `POST /simulate/place` — Haritada yeni ilkokul, lise veya kütüphane yerleştirip yoğunluk rahatlama analizi
- `POST /simulate/rush-hour` — Sabah/akşam okul servisi trafik modu (`normal`, `morning_dropoff`, `afternoon_pickup`)
- `POST /simulate/reset` — Eğitim simülasyonunu sıfırla

### Çapraz Kriz & What-If Senaryoları (`/api/v1/cascade`, `/api/v1/scenarios`)
- `GET /api/v1/cascade/presets?city=...` — Hazır çapraz kriz tatbikatları
- `GET /api/v1/cascade/status?city=...` — 5-eksenli risk skoru, odak noktaları ve zaman çizelgesi
- `GET /api/v1/cascade/compare?scenario_a=...&scenario_b=...&city=...` — Kayıtlı senaryolar veya canlı durum (`live`) arasında yan yana What-If metrik fark analizi
- `POST /api/v1/cascade/run` — Seçili kriz tatbikatını tüm 5 motorda çalıştır
- `POST /api/v1/cascade/optimize-budget` — Bütçe tavanı (`30–600M TL`) ve öncelik eksenine göre marjinal ROI yatırım optimizasyonu
- `POST /api/v1/cascade/reset` — Tüm 5 motoru sıfırla
- `GET / POST /api/v1/earthquake/{status,simulate,reset}` — GMPE/PGA/MMI deprem, enkaz kuplajı ve AFAD toplanma alanı kapasite simülasyonu
- `GET / POST /api/v1/flood/{status,simulate,reset}` — SCS-CN şiddetli yağış / kentsel sel ve alt geçit taşkın simülasyonu (canlı Open-Meteo yağış aktarımlı)
- `GET / POST / DELETE /api/v1/scenarios` — What-If senaryo CRUD
- `POST /api/v1/scenarios/{id}/apply` — Kayıtlı senaryoyu canlı motorlara geri yükle

### AI Şehir Komuta Copilot'u (`/api/v1/copilot`)
- `GET /api/v1/copilot/suggestions?city=...` — Aktif ile özel dinamik Türkçe operasyon önerileri
- `POST /api/v1/copilot/command` — Doğal Türkçe komut yürütme (`{ prompt, city }`) ve Markdown yönetici brifingi üretimi

---

## 4. Şehir-Kapsamlı Canlı WebSocket Akışı

- **Bağlantı:** `ws://localhost:3000/ws/live`
- **İstemci Aboneliği:** Bağlantı açıldığında ve kullanıcı aktif ili değiştirdiğinde istemci sunucuya şehir abonelik mesajı gönderir:
  ```json
  { "type": "subscribe", "city": "ankara" }
  ```
- **Sunucu Olayları (yalnızca abone olunan ile filtrelenir):**
  - `telemetry.tick` — Her 5 saniyede bir aktif ilin `city` etiketli 5-alan canlı metrik güncellemesi
  - `sim.state` — Simülasyon mutasyonlarında ilgili modül sorgularının anlık senkronizasyonu
  - `alerts.new` / `alerts.ack` — Gerçek zamanlı operasyon uyarıları
