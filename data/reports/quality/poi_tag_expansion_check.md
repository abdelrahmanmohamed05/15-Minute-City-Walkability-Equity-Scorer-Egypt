# POI tag expansion check (education & public transport)

Generated: 2026-12-12 14:51 UTC · source: OpenStreetMap via Overpass API · licence: ODbL 1.0

Read-only audit: no served artifact was modified. Counts are OSM elements clipped to the
verified study-area boundary; one physical place can appear under more than one rule
(for example `amenity=school` plus `building=school`), so unique totals are reported next
to the per-rule table.

## Summary

| Area | Area km² | Education served now | Education candidates | Transport served now | Transport candidates | Name-only (extra, low confidence) |
| --- | --- | --- | --- | --- | --- | --- |
| `nasr_city` | 91.00 | 65 | 133 | 50 | 41 | 56 |
| `heliopolis` | 9.15 | 28 | 29 | 15 | 10 | 11 |
| `obour_city` | 16.93 | 0 | 0 | 0 | 0 | 3 |

## Nasr City (`nasr_city`)

- Boundary area: **91.00 km²**
- Query bbox: `29.97726,31.28092,30.08687,31.43330` (S,W,N,E)
- OSM data vintage: `2026-12-12T14:46:51Z` (education query) / `2026-12-12T14:46:51Z` (transport query)
- Overpass mirrors used: `https://overpass-api.de/api/interpreter` and `https://overpass-api.de/api/interpreter`
- Elements returned inside the boundary (all selectors): **209**

### Currently served POIs

| Category | Subcategory | Served now |
| --- | --- | --- |
| education | `school` | 47 |
| education | `university` | 18 |
| public_transport | `bus_station` | 24 |
| public_transport | `bus_stop` | 17 |
| public_transport | `metro_station` | 9 |

### Education — candidate tags (core confidence)

| Rule | Nodes | Ways | Relations | Total | Net new |
| --- | --- | --- | --- | --- | --- |
| `amenity=school` | 25 | 23 | 0 | **48** | 0 |
| `amenity=kindergarten` | 0 | 0 | 0 | **0** | 0 |
| `amenity=university` | 3 | 4 | 0 | **7** | 0 |
| `amenity=college` | 9 | 2 | 1 | **12** | 0 |
| `amenity=language_school` | 0 | 0 | 0 | **0** | 0 |
| `building=school` | 0 | 2 | 0 | **2** | 2 |
| `building=kindergarten` | 0 | 0 | 0 | **0** | 0 |
| `building=university` | 0 | 36 | 29 | **65** | 64 |
| `building=college` | 0 | 0 | 0 | **0** | 0 |
| `landuse=education` | 0 | 0 | 0 | **0** | 0 |

- Unique elements matched by candidate rules: **133**; already matched by the current config: **67**; net new: **66**

### Education — name-only matches (lower confidence, NOT proposed for main categories)

- Elements whose name looks educational but whose tags do not match a core rule: **56**
- Sample names: `7th District (Nasr City - Abd Allah Al Arabi St.)`, `Al Manhal Private School`, `El-Mosher Tantawy BRT`, `Future School (Nasr City)`, `Go Bus`, `High Jet (Hurghada & Sharm el-Sheikh)`, `Kimit Innovation | Academy`, `Police Academy (Ring Rd.)`, `Police Academy (Ring Rd.) (Fast)`, `أرض المعارض`, `استاد القاهرة`, `الإستاد`

### Public transport — candidate tags

| Rule | Nodes | Ways | Relations | Total | Net new |
| --- | --- | --- | --- | --- | --- |
| `highway=bus_stop` | 5 | 0 | 0 | **5** | 0 |
| `public_transport=platform` | 1 | 12 | 0 | **13** | 0 |
| `public_transport=station` | 6 | 12 | 0 | **18** | 0 |
| `amenity=bus_station` | 8 | 6 | 0 | **14** | 0 |
| `railway=station` | 4 | 6 | 0 | **10** | 0 |

- Unique elements matched by candidate rules: **41**; already matched by the current config: **41**; net new: **0**

## Heliopolis (Misr El Gedida) (`heliopolis`)

- Boundary area: **9.15 km²**
- Query bbox: `30.07446,31.29619,30.10681,31.36033` (S,W,N,E)
- OSM data vintage: `2026-12-12T14:47:51Z` (education query) / `2026-12-12T14:48:51Z` (transport query)
- Overpass mirrors used: `https://overpass-api.de/api/interpreter` and `https://z.overpass-api.de/api/interpreter`
- Elements returned inside the boundary (all selectors): **43**

### Currently served POIs

| Category | Subcategory | Served now |
| --- | --- | --- |
| education | `school` | 27 |
| education | `university` | 1 |
| public_transport | `bus_station` | 6 |
| public_transport | `bus_stop` | 4 |
| public_transport | `metro_station` | 5 |

### Education — candidate tags (core confidence)

| Rule | Nodes | Ways | Relations | Total | Net new |
| --- | --- | --- | --- | --- | --- |
| `amenity=school` | 19 | 8 | 0 | **27** | 0 |
| `amenity=kindergarten` | 0 | 0 | 0 | **0** | 0 |
| `amenity=university` | 0 | 0 | 0 | **0** | 0 |
| `amenity=college` | 1 | 0 | 0 | **1** | 0 |
| `amenity=language_school` | 0 | 0 | 0 | **0** | 0 |
| `building=school` | 0 | 1 | 0 | **1** | 1 |
| `building=kindergarten` | 0 | 0 | 0 | **0** | 0 |
| `building=university` | 0 | 0 | 0 | **0** | 0 |
| `building=college` | 0 | 0 | 0 | **0** | 0 |
| `landuse=education` | 0 | 0 | 0 | **0** | 0 |

- Unique elements matched by candidate rules: **29**; already matched by the current config: **28**; net new: **1**

### Education — name-only matches (lower confidence, NOT proposed for main categories)

- Elements whose name looks educational but whose tags do not match a core rule: **11**
- Sample names: `Social Services School (Roxy)`, `الاهرام`, `الخط الثالث : عدلى منصور ← جامعة القاهرة`, `شارع المعهد الاشتراكي`, `محطة أتوبيس النادى و الخليفه المأمون`, `محطة الحافلات الدولية`, `موقف الكوربة`, `موقف روكسي`, `موقف روكسي (شاؤع القبة)`, `هارون`

### Public transport — candidate tags

| Rule | Nodes | Ways | Relations | Total | Net new |
| --- | --- | --- | --- | --- | --- |
| `highway=bus_stop` | 4 | 0 | 0 | **4** | 0 |
| `public_transport=platform` | 4 | 0 | 0 | **4** | 0 |
| `public_transport=station` | 2 | 4 | 0 | **6** | 0 |
| `amenity=bus_station` | 0 | 4 | 0 | **4** | 0 |
| `railway=station` | 2 | 0 | 0 | **2** | 0 |

- Unique elements matched by candidate rules: **10**; already matched by the current config: **10**; net new: **0**

## Obour City (`obour_city`)

- Boundary area: **16.93 km²**
- Query bbox: `30.19156,31.43209,30.25056,31.46320` (S,W,N,E)
- OSM data vintage: `2026-12-12T14:48:51Z` (education query) / `2026-12-12T14:49:51Z` (transport query)
- Overpass mirrors used: `https://z.overpass-api.de/api/interpreter` and `https://z.overpass-api.de/api/interpreter`
- Elements returned inside the boundary (all selectors): **3**

### Currently served POIs

| Category | Subcategory | Served now |
| --- | --- | --- |
| education | — | 0 |
| public_transport | — | 0 |

### Education — candidate tags (core confidence)

| Rule | Nodes | Ways | Relations | Total | Net new |
| --- | --- | --- | --- | --- | --- |
| `amenity=school` | 0 | 0 | 0 | **0** | 0 |
| `amenity=kindergarten` | 0 | 0 | 0 | **0** | 0 |
| `amenity=university` | 0 | 0 | 0 | **0** | 0 |
| `amenity=college` | 0 | 0 | 0 | **0** | 0 |
| `amenity=language_school` | 0 | 0 | 0 | **0** | 0 |
| `building=school` | 0 | 0 | 0 | **0** | 0 |
| `building=kindergarten` | 0 | 0 | 0 | **0** | 0 |
| `building=university` | 0 | 0 | 0 | **0** | 0 |
| `building=college` | 0 | 0 | 0 | **0** | 0 |
| `landuse=education` | 0 | 0 | 0 | **0** | 0 |

- Unique elements matched by candidate rules: **0**; already matched by the current config: **0**; net new: **0**

### Education — name-only matches (lower confidence, NOT proposed for main categories)

- Elements whose name looks educational but whose tags do not match a core rule: **3**
- Sample names: `The Continental School of Cairo (Obour)`

### Public transport — candidate tags

| Rule | Nodes | Ways | Relations | Total | Net new |
| --- | --- | --- | --- | --- | --- |
| `highway=bus_stop` | 0 | 0 | 0 | **0** | 0 |
| `public_transport=platform` | 0 | 0 | 0 | **0** | 0 |
| `public_transport=station` | 0 | 0 | 0 | **0** | 0 |
| `amenity=bus_station` | 0 | 0 | 0 | **0** | 0 |
| `railway=station` | 0 | 0 | 0 | **0** | 0 |

- Unique elements matched by candidate rules: **0**; already matched by the current config: **0**; net new: **0**

## Reading this table

- **Core confidence** = a structured OSM tag (`amenity`, `building`, `landuse`). These are
  the only candidates proposed for the main education category.
- **Name-only** matches are features whose `name` looks educational but whose tags do not.
  They stay out of the main categories and would only ever enter as a separate
  `low_confidence` flag.
- **Net new** counts the elements a rule would add that the current configuration does not
  already match, so overlapping rules are not double counted in that column.
- A candidate count of 0 for every rule in an area means the tag expansion adds nothing
  there and the served data is already as complete as OSM allows.

## Interpretation

### Net new per rule — education

| Rule | Net new (all audited areas) |
| --- | --- |
| `amenity=school` | 0 |
| `amenity=kindergarten` | 0 |
| `amenity=university` | 0 |
| `amenity=college` | 0 |
| `amenity=language_school` | 0 |
| `building=school` | 3 |
| `building=kindergarten` | 0 |
| `building=university` | 64 |
| `building=college` | 0 |
| `landuse=education` | 0 |

### Net new per rule — public transport

| Rule | Net new (all audited areas) |
| --- | --- |
| `highway=bus_stop` | 0 |
| `public_transport=platform` | 0 |
| `public_transport=station` | 0 |
| `amenity=bus_station` | 0 |
| `railway=station` | 0 |

- Net new education elements: **67**, of which **67** come from `building=*` footprints and **0** from `amenity=school` / `amenity=kindergarten` features that lack any education tag today.
- `building=*` values describe building footprints, not destinations: a single campus can contribute dozens of them, so they are **not** proposed for the main categories (see the per-area tables for how concentrated they are).
- Areas with no structured education feature at all in OSM: `obour_city`.
