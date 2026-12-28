# Katkı Rehberi / Contributing Guide

Bu projeye katkı sağlamak istediğiniz için teşekkürler! Platform, **SOLID Modüler Monolit + Çoklu İl (`City-Pack`)** mimarisi üzerine kurulduğu için yeni bir il eklemek, yeni bir simülasyon senaryosu geliştirmek veya yeni bir canlı açık veri kaynağı bağlamak son derece kolaydır.

## Nasıl Katkı Sağlayabilirsiniz?

1. **Yeni İl Paketi (`CityPack`) Ekleyin:** Türkiye'nin herhangi bir ilini (ör. `35 İzmir`, `16 Bursa`, `07 Antalya`) çekirdek koda dokunmadan eklemek için [docs/ADD_NEW_CITY.md](docs/ADD_NEW_CITY.md) rehberini izleyin.
2. **Gerçek Açık Veri Bağlayıcıları:** `backend/app/ingestion/` altına anahtarsız ve açık lisanslı yeni kamu veri akışları ekleyin.
3. **Simülasyon Motoru İyileştirmeleri:** `backend/app/modules/{water,traffic,energy,health,education,cascade}/engine/` altındaki fizik ve ağ optimizasyonu modellerini geliştirin.
4. **Frontend Modül & Görselleştirme Katkıları:** `frontend/src/modules/{domain}/` altında yeni analiz bileşenleri geliştirirken ortak `components/analytics/` kitini, `map/deckPrimitives.ts` fabrikalarını ve `modules/registry.ts` kayıt sistemini kullanın.

## Geliştirme Akışı

```bash
# 1. Repoyu klonlayın
git clone https://github.com/kubilayture/smart-city-digital-twin.git
cd smart-city-digital-twin

# 2. Ortam değişkenlerini hazırlayın
cp .env.example .env

# 3. Tüm 7 servisi Docker ile ayağa kaldırın
docker compose up -d --build

# 4. Backend lint, unit, SOLID mimari kapı, sözleşme ve karakterizasyon testlerini çalıştırın
docker compose exec -T backend ruff check app tests
docker compose exec -T backend pytest -q tests/unit
docker compose exec -T backend python3 -m unittest -v tests/test_contracts.py
docker compose exec -T backend pytest -q tests/test_characterization.py

# 5. Frontend TypeScript + Vite üretim derlemesini doğrulayın
cd frontend && npm ci && npm run build
```

## Pull Request Kontrol Listesi

- [ ] `ruff check app tests` sıfır hata veriyor.
- [ ] `pytest -q tests/unit` (SOLID mimari kapıları dahil 68 test), `tests/test_contracts.py` ve `tests/test_characterization.py` tüm testler geçiyor.
- [ ] `cd frontend && npm run build` sıfır TypeScript/derleme hatası veriyor.
- [ ] Yeni kod **il-bağımsız (`city_slug` & `CityManifest`)** çalışıyor; `app/modules/` veya frontend modül bileşenlerinde sabit il adı, kurum adı veya koordinat sızıntısı yok.
- [ ] Dosya boyutları tek sorumluluk (SRP) sınırlarına uygun (backend router ≤ 120 satır, modül dosyaları küçük ve odaklanmış).
- [ ] Değişiklikler ilgili `README.md` ve `docs/` dokümantasyonuna yansıtıldı.
