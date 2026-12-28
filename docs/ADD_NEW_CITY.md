# Yeni İl (`CityPack`) Ekleme Rehberi

Platform **çekirdek koda dokunmadan** yeni illerin modül olarak eklenmesi için tasarlanmıştır. Yeni bir il eklendiğinde:
- Üst HUD il seçicisine, kurum markalarına (`Su (<Kurum>)`), 3B silüet yapılarına (`landmarks`) ve 112 / Eğitim / Enerji ön-ayarlarına (`demo_presets`) otomatik gelir,
- 5 altyapı simülasyon motoru (`water`, `traffic`, `energy`, `health`, `education`) ve `cascade` motoru o il için tamamen izole çalışır,
- Open-Meteo canlı hava, hava kalitesi (EAQI), 14 günlük havza hidrolojisi, EMSC deprem akışı, 4D Zaman Makinesi ve AI Komuta Copilot yeni ili otomatik destekler.

---

## Adım 1: İl Paket Klasörünü Oluşturun

Örnek olarak `35 İzmir` için `backend/app/cities/izmir/` klasörünü açın (büyük illerde [istanbul/](../backend/app/cities/istanbul/) ve [ankara/](../backend/app/cities/ankara/) paketlerindeki gibi veri ve seeder modüllerini ayırmanız önerilir):

```text
backend/app/cities/izmir/
├── __init__.py
├── pack.py             # Zorunlu: CITY_PACK = CityPack(...)
├── data.py             # Barajlar, raylı hatlar, üretim karması, landmarks, demo_presets, KPI profili
├── seeder.py           # Async PostGIS ilçe, mahalle ve altyapı ağı tohumlayıcısı
└── districts.geojson   # Opsiyonel (önerilen): Gerçek geoBoundaries ADM2 ilçe sınır poligonları
```

---

## Adım 2: `CITY_PACK` Manifestini ve Seeder'ı Tanımlayın

`backend/app/cities/izmir/pack.py` dosyasında [ankara/pack.py](../backend/app/cities/ankara/pack.py) dosyasını şablon alarak `CITY_PACK` nesnesini dışa aktarın:

```python
from app.cities.base import (
    CameraConfig,
    CityGeographyPolicy,
    CityKpiProfile,
    CityPack,
    OpenDataConfig,
    PilotDistrictConfig,
)
from app.cities.izmir.seeder import seed_izmir_city

CITY_PACK = CityPack(
    slug="izmir",
    name="İzmir",
    plate_code="35",
    region="Ege",
    population=4_479_525,
    camera=CameraConfig(lng=27.1428, lat=38.4237, zoom=10.6, pitch=48.0, bearing=-10.0),
    bbox=[26.20, 37.80, 28.45, 39.40],
    branding={
        "title": "İZMİR DİJİTAL İKİZ",
        "subtitle": "Ege Akıllı Şehir Kontrol Merkezi",
        "water_agency": "İZSU",
        "transit_agency": "ESHOT / İZBAN",
        "energy_agency": "GDZ Elektrik",
        "health_agency": "İzmir 112",
        "education_agency": "İzmir MEM",
    },
    pilots=[
        PilotDistrictConfig(
            slug="konak",
            name="Konak",
            camera=CameraConfig(lng=27.1287, lat=38.4189, zoom=13.4, pitch=56.0, bearing=12.0),
            default_water_demo_label="Konak Ana İsale",
            default_traffic_demo_label="Mustafa Kemal Sahil Blv.",
            default_energy_demo_label="Alsancak 154 kV",
        ),
        PilotDistrictConfig(
            slug="bornova",
            name="Bornova",
            camera=CameraConfig(lng=27.2165, lat=38.4697, zoom=13.2, pitch=55.0, bearing=-8.0),
        ),
    ],
    open_data=OpenDataConfig(
        portal_name="İzmir Açık Veri Portalı",
        portal_type="ckan",
        base_url="https://acikveri.bizizmir.com/api/3/action",
    ),
    kpi_profile=CityKpiProfile.from_population(4_479_525),
    geography_policy=CityGeographyPolicy(
        has_strait_crossing=False,
        coastline_attenuation=True,
        hydrology_basin_label="Tahtalı & Balçova Baraj Havzaları",
    ),
    landmarks=[
        {"name": "İzmir Saat Kulesi", "lng": 27.1287, "lat": 38.4189, "height": 55, "radius": 24, "landmark": True},
    ],
    demo_presets={
        "health_incidents": [
            {
                "id": "konak-meydan",
                "label": "Konak Meydan",
                "district_slug": "konak",
                "origin_name": "Konak Meydan 112 Olay Noktası",
                "lng": 27.1287,
                "lat": 38.4189,
            },
        ],
        "education_deficits": [
            {
                "id": "bornova-evka3",
                "label": "Bornova Evka-3",
                "district_slug": "bornova",
                "neighborhood": "Evka-3",
                "default_name_prefix": "Evka-3",
                "lng": 27.2290,
                "lat": 38.4660,
            },
        ],
        "energy_base_mw": 1950.0,
        "energy_load_presets": [
            {"value": 0.85, "label": "%85 Gece"},
            {"value": 1.0, "label": "%100 Normal"},
            {"value": 1.25, "label": "%125 Klima Piki"},
            {"value": 1.45, "label": "%145 Ekstrem Sıcak"},
        ],
    },
    weather_coords=(38.4237, 27.1428),
    seismic_bbox={"minlat": 37.2, "maxlat": 39.8, "minlon": 25.8, "maxlon": 29.0},
    dams=[...],
    transit_lines=[...],
    generation_mix=[...],
    cascade_presets=[...],
    seed_fn=seed_izmir_city,
)
```

---

## Adım 3: Gerçek İlçe Poligonlarını Ekleyin (Opsiyonel)

`backend/app/cities/izmir/districts.geojson` dosyasını `properties.slug` alanı veritabanındaki ilçe slug'ları ile eşleşecek şekilde bırakın. Açılışta [registry.py](../backend/app/cities/registry.py) bu poligonları otomatik olarak PostGIS'e (`districts.geom`) yazar; harita motoru bu sınırları otomatik olarak native MapLibre MSAA poligonları ve PostGIS MVT karoları üzerinden sunar.

---

## Adım 4: Servisleri Yeniden Başlatın ve Doğrulayın

```bash
docker compose restart backend worker martin
curl -s http://localhost:8000/api/v1/cities | jq '.cities[].slug'
docker compose exec -T backend ruff check app tests
docker compose exec -T backend pytest -q tests/unit
docker compose exec -T backend python3 -m unittest -v tests/test_contracts.py
docker compose exec -T backend pytest -q tests/test_characterization.py
```

Çekirdek backend kodunda, frontend bileşenlerinde veya diğer il paketlerinde hiçbir değişiklik gerekmez.
