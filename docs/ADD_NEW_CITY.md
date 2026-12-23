# Yeni İl (`CityPack`) Ekleme Rehberi

Platform **çekirdek koda dokunmadan** yeni illerin modül olarak eklenmesi için tasarlanmıştır. Yeni bir il eklendiğinde:
- Üst HUD il seçicisine otomatik gelir,
- 5 altyapı simülasyon motoru (`water`, `traffic`, `energy`, `health`, `education`) ve `cascade` motoru o il için tamamen izole çalışır,
- Open-Meteo canlı hava, hava kalitesi (EAQI), 14 günlük havza hidrolojisi, EMSC deprem akışı, 4D Zaman Makinesi ve AI Komuta Copilot yeni ili otomatik destekler.

---

## Adım 1: İl Paket Klasörünü Oluşturun

Örnek olarak `35 İzmir` için `backend/app/cities/izmir/` klasörünü açın:

```text
backend/app/cities/izmir/
├── __init__.py
├── pack.py             # Zorunlu: CITY_PACK = CityPack(...)
└── districts.geojson   # Opsiyonel (önerilen): Gerçek ilçe sınır poligonları
```

---

## Adım 2: `CITY_PACK` Manifestini ve Seeder'ı Tanımlayın

`backend/app/cities/izmir/pack.py` dosyasında [ankara/pack.py](../backend/app/cities/ankara/pack.py) dosyasını şablon alarak `CITY_PACK` nesnesini dışa aktarın:

```python
from app.cities.base import CityCamera, CityOpenData, CityPack, CityPilot

CITY_PACK = CityPack(
    slug="izmir",
    name="İzmir",
    plate_code="35",
    region="Ege",
    population=4_479_525,
    camera=CityCamera(lng=27.1428, lat=38.4237, zoom=10.6, pitch=48.0, bearing=-10.0),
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
        CityPilot(
            slug="konak",
            name="Konak",
            camera=CityCamera(lng=27.1287, lat=38.4189, zoom=13.4, pitch=56.0, bearing=12.0),
            default_water_demo_label="Konak Ana İsale",
            default_traffic_demo_label="Mustafa Kemal Sahil Blv.",
            default_energy_demo_label="Alsancak 154 kV",
        ),
        CityPilot(
            slug="bornova",
            name="Bornova",
            camera=CityCamera(lng=27.2165, lat=38.4697, zoom=13.2, pitch=55.0, bearing=-8.0),
        ),
    ],
    open_data=CityOpenData(
        portal_name="İzmir Açık Veri Portalı",
        portal_type="ckan",
        base_url="https://acikveri.bizizmir.com/api/3/action",
    ),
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

`backend/app/cities/izmir/districts.geojson` dosyasını `properties.slug` alanı veritabanındaki ilçe slug'ları ile eşleşecek şekilde bırakın. Açılışta [registry.py](../backend/app/cities/registry.py) bu poligonları otomatik olarak PostGIS'e (`districts.geom`) yazar.

---

## Adım 4: Servisleri Yeniden Başlatın ve Doğrulayın

```bash
docker compose restart backend worker martin
curl -s http://localhost:8000/api/v1/cities | jq '.cities[].slug'
docker compose exec -T backend python3 -m unittest -v tests/test_contracts.py
```

Çekirdek kodda, frontend bileşenlerinde veya diğer il paketlerinde hiçbir değişiklik gerekmez.
