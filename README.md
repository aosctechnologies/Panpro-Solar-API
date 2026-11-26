# Panpro Solar API

> High-precision 3D Solar CAD, DSM Digital Twin Elevation & Financial Quotation Platform.

Panpro Solar API is an end-to-end solar engineering platform designed to ingest building footprints, digital surface models (DSM/DTM), terrain horizons, and solar irradiance data to calculate optimal PV panel layouts, 3D roof plane orientations, annual shading losses, and formal 25-year financial quotations.

---

## Architecture Overview

```
Panpro-Solar-API/
├── solar-api/                 # FastAPI Backend (Python 3.11+)
│   ├── app/
│   │   ├── api/              # REST Endpoints (/v1/solar/quote, /v1/solar/analyze, /mesh.glb)
│   │   ├── core/             # Configuration, logging, coordinate transforms
│   │   ├── providers/        # OSM, OpenFreeMap, Open-Meteo, Nominatim, rasterio
│   │   ├── schemas/          # Pydantic v2 domain schemas & GeoJSON types
│   │   └── services/         # Shading sim, DSM void detector, CAD placement, quote builder
│   └── tests/                # Pytest unit & integration test suite
│
├── solar-web/                 # React 18 + Vite Frontend (TypeScript)
│   ├── src/
│   │   ├── components/       # Map2DViewer, Model3DViewer, CurrencySelect, SiteInputPanel
│   │   ├── types/            # TypeScript interfaces
│   │   └── App.tsx           # Main workspace shell (Korean Minimal style)
│   └── public/               # Static assets
│
└── docs/                      # Architectural designs & implementation plans
```

---

## Key Features

1. **Precision Geospatial Footprint Engine**:
   - Ingests OpenFreeMap vector planet tiles and OpenStreetMap Overpass geometries with automated fallbacks.
   - Accurately resolves building footprints, height estimates, and surrounding neighbor structures.
   - Multi-tier address search with Nominatim reverse-geocoding, resolving building and landmark names.

2. **LiDAR DSM & Courtyard Void Filtering**:
   - Ingests GeoTIFF Digital Surface Models (DSM).
   - Detects inner courtyards, lightwells, and cutouts using elevation thresholding and morphological filters to prevent panel placement in voids.

3. **3D Solar CAD & Irradiance Analysis**:
   - 3D roof facet orientation (tilt, azimuth) and usable roof area calculation with setbacks.
   - Sun path and shadow simulation accounting for terrain horizons, trees, and neighboring structures.
   - Optimal panel layout generation with per-panel solar access rating.

4. **Comprehensive Financial & BOM Quotations**:
   - Bill of Materials (BOM) including panel count, inverter sizing (string/micro/hybrid), racking, and battery storage.
   - 25-year lifetime savings, LCOE, payback period, and environmental CO₂ offset.
   - Interactive world currency selector defaulting to Australian Dollars (`AUD`).

5. **Korean Minimal Design System**:
   - Styled with a warm white ground (`#faf9f7`), slate blue typography (`#3d4a5c`), subtle pastel chips, and MapLibre GL 2D/3D map visualization.

---

## Getting Started

### 1. Backend (`solar-api`)

```bash
cd solar-api
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- API Documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Health Check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

### 2. Frontend (`solar-web`)

```bash
cd solar-web
npm install
npm run dev
```

- Web Application: [http://127.0.0.1:5173](http://127.0.0.1:5173)

---

## Testing

```bash
# Backend Tests
cd solar-api
pytest tests/

# Frontend Tests
cd solar-web
npm test -- --run
```
