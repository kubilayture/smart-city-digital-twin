<div align="center">

# 🏙️ İstanbul Dijital İkiz — Modüler Akıllı Şehir Kontrol Merkezi

**3B İnteraktif Harita, Canlı Altyapı Simülasyon Motorları, 4D Zaman Makinesi ve Modüler Çoklu İl (`City-Pack`) Mimarisi**

[![Docker Compose](https://img.shields.io/badge/Docker-7%20Containers-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20NetworkX-009688?logo=fastapi&logoColor=white)](backend/app/main.py)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20Deck.gl%20%2B%20R3F-61DAFB?logo=react&logoColor=black)](frontend/package.json)
[![PostGIS + TimescaleDB](https://img.shields.io/badge/GIS%20%26%20TSDB-PostGIS%20%2B%20TimescaleDB-336791?logo=postgresql&logoColor=white)](docs/ARCHITECTURE.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)

*Bir belediye komuta merkezi gözüyle: Su vanası kapandığında hangi mahalleler ve hastaneler susuz kalır? Bağdat Caddesi'nde yol çalışması açıldığında trafik hangi 3 alternatif sokağa akar ve hangi arterler kilitlenir? 154 kV ana trafo arızalandığında yedek fider hangi yükü devralır ve 5 altyapı katmanında nasıl bir zincirleme kriz oluşur?*

<br />

<img src="docs/screenshots/01-overview-istanbul-3d.png" alt="İstanbul Dijital İkiz 3B Genel Bakış" width="100%" />

</div>

---

## ✨ Öne Çıkan Özellikler

- **🗺️ Tam Ekran 3B Coğrafi Dijital İkiz:** `MapLibre GL JS` + `Deck.gl` (interleaved WebGL) + `OpenFreeMap` gerçek 3B binaları, **64 gerçek idari ilçe sınır poligonu** (39 İstanbul + 25 Ankara, `geoBoundaries-TUR-ADM2`) ve canlı **Martin PostGIS MVT** vektör karoları.
- **🧩 Modüler Çoklu İl (`City-Pack`) Mimarisi:** Çekirdek koda dokunmadan `backend/app/cities/<il>/pack.py` ekleyerek yeni illeri sıfır yan etkiyle sisteme bağlayın. Platform varsayılan olarak **`34 İstanbul (39 ilçe)`** ve **`06 Ankara (25 ilçe)`** ile tam izole gelir ([Yeni İl Ekleme Rehberi →](docs/ADD_NEW_CITY.md)).
- **⚡ 5 Canlı Altyapı Simülasyon Motoru + Çapraz Kriz Orkestratörü:**
  - **💧 Su (İSKİ / ASKİ):** Hidrolik DAG basınç akışı, vana kapatma/kısma (`%0–%100`), memba basıncına bağlı boru patlağı fiziği, 3B baraj silindiri, susuz kalan mahalle/sokak/hastane/okul analizi ve 14 günlük gerçek **Open-Meteo Havza Hidrolojisi**.
  - **🚗 Ulaşım & Trafik:** FHWA BPR hacim-gecikme modeli ($\alpha=0.15, \beta=4.0$), yol çalışması/kaza/tam kapatma, `k=3` alternatif rota yönlendirmesi, canlı 3B araç akışı parçacıkları, raylı sistem hatları ve okul servis trafiği bağlantısı.
  - **⚡ Enerji (BEDAŞ / AYEDAŞ / Başkent EDAŞ):** 154 kV / 34.5 kV besleme ağacı, trafo arızası, kablo termal kapasitesi ve $\cos\varphi = 0.92$ kontrollü otomatik yedek fider yük aktarımı, hastane acil jeneratör geçişi.
  - **🏥 Sağlık & 112 Acil:** Canlı trafik yoğunluğuna bağlı 5/10/15 dk 112 ambulans erişim izokronları (1.2 dk çıkış süresi dahil), acil servis hasta yükü simülasyonu ve `%96` taşma otomatik hasta sevki.
  - **🎓 Eğitim & Kampüs:** Haritada tek tıkla yeni ilkokul/lise/kütüphane yerleştirme, 800 m / 2.2x kapsama halkaları, çevredeki yoğun okullarda derslik başı öğrenci düşüşü ve sabah/akşam okul servis trafiği modu.
  - **🔥 Çapraz Kriz & What-If Karşılaştırma:** 5 modülü tek seferde koordine eden zincirleme afet tatbikatları, 5 eksenli risk radarı, 3B kaskad arkları, senaryo kaydetme/geri yükleme (`replay`) ve yan yana What-If karşılaştırma.
- **🌐 Ücretsiz & Anahtarsız Gerçek Canlı Veri Akışları:** **Open-Meteo** canlı meteoroloji + enerji yük eşleşmesi, **Open-Meteo Hava Kalitesi (EAQI, PM2.5, PM10, NO2)**, **Open-Meteo 14 Günlük Havza Yağış/Buharlaşma**, **EMSC** canlı bölgesel deprem merkezleri ve **İBB Açık Veri Portalı** (CKAN, 298 veri seti).
- **⏱️ 4D Zaman Makinesi:** `TimescaleDB` üzerinden 24 saatlik 5-modül geçmiş oynatma çubuğu (`1x/2x`), saatlik KPI şeridi ve 3B ilçe sütunlarının tarihsel animasyonu.
- **🤖 AI Şehir Komuta Copilot'u (API Maliyetsiz):** Doğal Türkçe komutlarla (`"Bağdat Caddesi'ni kapat"`, `"Ankara güncel durum brifingi üret"`, `"Tüm simülasyonları sıfırla"`) canlı simülasyon motorlarını yönetir ve tek tıkla `.md` yönetici brifingi üretir.

---

## 📸 Ekran Görüntüleri & Canlı Senaryolar

### 💧 Su Şebekesi — Ana İsale Vanası Kapatma & Anlık Etki Analizi
Göztepe E-5 Ana İsale Vanası (`Ø1200`) kapatıldığında (`%0`, `0.00 bar`) etkilenen **87.870 nüfus**, 3 mahalle, 5 sokak, **1 hastane ve 3 okul** anlık hesaplanıp 3B harita üzerinde işaretlenir:

<img src="docs/screenshots/02-water-valve-simulation.png" alt="Su Şebekesi Vana Kapatma Simülasyonu" width="100%" />

### 🚗 Ulaşım & Trafik — Yol Çalışması & 3 Alternatif Güzergaha Yönlendirme
Bağdat Caddesi'nde yol çalışması açıldığında hız `4 km/s` seviyesine düşer (`+26.1 dk` gecikme), **1.870 araç/saat** trafik akışı alternatif arterlere (`Kızıltoprak–Ziverbey`, `Fahrettin Kerim Gökay`, `Fener Kalamış`) yönlendirilir ve kilitlenen bağlantılar anlık vurgulanır:

<img src="docs/screenshots/03-traffic-diversion-3d.png" alt="Trafik Yol Çalışması ve Alternatif Yönlendirme" width="100%" />

### 🔥 Çapraz Kriz Motoru — Beşiktaş 154 kV Trafo Zincirleme Etkisi
154 kV trafo arızasının enerji → su terfi pompası → sinyalizasyon/trafik → 112 sağlık acil servisi → eğitim kampüsleri üzerindeki 5 katmanlı zincirleme etkisi 3B kaskad arkları ve zaman çizelgesiyle görselleştirilir:

<img src="docs/screenshots/04-crisis-cascade-3d.png" alt="Çapraz Kriz 3B Zincirleme Etki" width="100%" />

### 🏛️ Çoklu İl (`06 Ankara`) & AI Şehir Komuta Copilot'u
Üst HUD'dan `06 Ankara (25)` seçildiğinde harita gerçek Ankara ADM2 sınırlarına uçar, tüm veriler `ASKİ` / Başkent ölçeğine izole geçer ve **AI Komuta Copilot** canlı Open-Meteo + EMSC + 5 modül verileriyle indirilebilir yönetici brifingi üretir:

<img src="docs/screenshots/05-multicity-ankara-copilot.png" alt="Çoklu İl Ankara ve AI Komuta Copilot" width="100%" />

---

## 🚀 Hızlı Başlangıç (Docker Compose)

Tüm uygulama (veritabanı, önbellek, vektör karo sunucusu, API, canlı telemetri worker'ı, frontend ve Nginx) **tek komutla** Docker üzerinde çalışır:

```bash
# 1. Repoyu klonlayın
git clone https://github.com/kubilayture/istanbul-digital-twin.git
cd istanbul-digital-twin

# 2. Ortam değişkenlerini kopyalayın
cp .env.example .env

# 3. Tüm 7 konteyneri başlatın
docker compose up -d --build
```

Konteynerler ayağa kalktığında (ilk açılışta gerçek ADM2 sınırları ve 2 ilin şebeke verileri otomatik seed edilir):

| Servis | Adres | Açıklama |
|---|---|---|
| **Web Komuta Merkezi** | `http://localhost:3000` | Nginx üzerinden ana 3B uygulama + WebSocket + MVT |
| **FastAPI OpenAPI / Swagger** | `http://localhost:8000/docs` | Etkileşimli REST API dokümantasyonu |
| **Martin PostGIS MVT** | `http://localhost:3001/catalog` | Canlı PostGIS vektör karo kataloğu |

---

## 🛠️ Teknoloji Yığını

| Katman | Teknolojiler |
|---|---|
| **3B Harita & Görselleştirme** | MapLibre GL JS 5, Deck.gl 9 (`GeoJsonLayer`, `ColumnLayer`, `TripsLayer`, `ArcLayer`, `MVTLayer`), React Three Fiber, Apache ECharts 5, TanStack Table 8 |
| **Frontend** | React 19, TypeScript 5, Vite 6, Tailwind CSS v4, Zustand, TanStack Query |
| **Backend & Simülasyon** | Python 3.12, FastAPI, SQLAlchemy 2 (Async), GeoAlchemy2, NetworkX, Shapely, HTTPX |
| **Veritabanı & Gerçek Zamanlı** | PostgreSQL 16 + PostGIS + TimescaleDB (`timescaledb-ha:pg16-all`), Redis 7 (Pub/Sub & Cache), Martin MVT Tile Server, Nginx |
| **Canlı Açık Veri Kaynakları** | OpenFreeMap, geoBoundaries TUR ADM2, Open-Meteo (Hava, EAQI, 14g Hidroloji), EMSC Seismic Portal, İBB Açık Veri (CKAN) |

---

## 🧪 Otomatik Testler

Backend sözleşme, hidrolik/fizik doğrulama, gerçek ADM2 poligon kontrolü ve İstanbul ↔ Ankara çapraz il izolasyonu test paketini tek komutla çalıştırabilirsiniz:

```bash
docker compose exec -T backend python3 -m unittest -v tests/test_contracts.py
```

Frontend tip ve üretim derleme kontrolü:

```bash
cd frontend && npm ci && npm run build
```

---

## 📚 Dokümantasyon

- [📐 Sistem Mimarisi & Veri Şeffaflığı Matrisi](docs/ARCHITECTURE.md) — 7 konteynerli mimari, simülasyon motoru formülleri ve gerçek vs. hibrit veri dökümü
- [🗺️ Yeni İl (`CityPack`) Ekleme Rehberi](docs/ADD_NEW_CITY.md) — Çekirdek koda dokunmadan yeni bir ili (ör. `35 İzmir`) 4 adımda ekleme kılavuzu
- [🔌 REST & WebSocket API Referansı](docs/API.md) — Tüm v1 REST uç noktaları ve WebSocket olay şemaları
- [🤝 Katkı Rehberi](CONTRIBUTING.md) — Geliştirme ortamı ve PR kontrol listesi
- [📄 Lisans](LICENSE) — MIT Lisansı

---

<div align="center">
  <sub>Türkiye'nin akıllı şehircilik ve açık veri ekosistemi için modüler olarak geliştirilmiştir.</sub>
</div>
