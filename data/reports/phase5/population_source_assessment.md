# Phase 5 Population Source Assessment

## 1. Candidate Sources Evaluated for Egypt

| Criterion | **WorldPop 2020 Constrained UN-Adjusted (Selected Primary)** | **WorldPop 2020 Unconstrained UN-Adjusted** | **GHSL GHS-POP R2023A (2020)** | **CAPMAS Census (2017 / Annual Estimates)** |
| --- | --- | --- | --- | --- |
| **Dataset Name** | `egy_ppp_2020_UNadj_constrained.tif` | `egy_ppp_2020_UNadj.tif` | `GHS_POP_E2020_GLOBE_R2023A_54009_100` | Egypt Population Census (Qism / Shiyakha) |
| **Publisher** | WorldPop (Univ. of Southampton) | WorldPop (Univ. of Southampton) | European Commission JRC | CAPMAS (Official Egyptian Statistical Agency) |
| **Source URL** | `https://data.worldpop.org/GIS/Population/Global_2000_2020_Constrained/2020/BSGM/EGY/egy_ppp_2020_UNadj_constrained.tif` | `https://data.worldpop.org/GIS/Population/Global_2000_2020/2020/EGY/` | `https://human-settlement.emergency.copernicus.eu/` | `https://www.capmas.gov.eg/` |
| **Reference Year** | 2020 | 2020 | 2020 | 2017 (last full census); 2023–2025 estimates |
| **Spatial Resolution** | 3 arc-sec (~100 m) | 3 arc-sec (~100 m) | 100 m (Mollweide) | ADM2 (`qism`) / ADM3 (`shiyakha`) polygons |
| **CRS & Units** | `EPSG:4326`; **counts** (people per pixel) | `EPSG:4326`; **counts** (people per pixel) | `ESRI:54009`; **counts** | Tabular (not bundled with open GIS) |
| **Type** | Modeled (RF dasymetric constrained to BSGM built settlements) | Modeled (unconstrained RF disaggregation) | Modeled (built-up surface allocation) | Official Census Counts |
| **License** | `CC BY 4.0` | `CC BY 4.0` | `CC BY 4.0` | Government publication terms |
| **Covers All 3 Pilot Areas?** | Yes (`nasr_city`, `heliopolis`, `obour_city`) | Yes | Yes | Yes (tabular only) |
| **Supports Origin-Level Allocation?** | **Yes** (~100 m grid vs. 250 m origins) | Yes (but smears into uninhabited desert) | Yes | **No** (coarse ADM2/ADM3 polygons only) |

## 2. Selection Rationale & Limitations
- **Primary Source Selected**: **WorldPop 2020 Constrained UN-Adjusted (`egy_ppp_2020_UNadj_constrained.tif`)**.
  - **Why**: Open `CC BY 4.0` license, verified direct download from WorldPop, ~100 m resolution finer than Phase 3's 250 m origin grid, and **BSGM settlement masking** prevents smearing population onto uninhabited desert/military land in eastern Nasr City and Obour City.
  - **Explicit Limitations**: Values are **modeled residential estimates** for **2020** (not official 2026 CAPMAS census counts); rapid post-2020 growth in Obour City and eastern Nasr City is not captured.
- **Role of CAPMAS**: Machine-readable CAPMAS `qism`/`shiyakha` GIS tables are not openly distributed in bulk; if acquired later, CAPMAS `EG0126`/`EG0127`/`EG0128`/`EG1413` totals should be used as an independent administrative validation benchmark rather than origin-level allocation.
- **Cross-Source Sensitivity Note**: No second local population raster is bundled in `data/raw/population/` yet; Phase 5 documents this gap explicitly in the sensitivity report rather than fabricating a comparison.
