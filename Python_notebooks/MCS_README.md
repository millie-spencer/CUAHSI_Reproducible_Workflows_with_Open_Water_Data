# 2A: Do SWOT water-level changes follow the USGS gage-height changes?
### Millie C Spencer, Fall 2026

## Figure
`option2A_figure.png` shows the change in SWOT water surface elevation on reach 74295100031 and the change in USGS gage height at the Missouri River at Omaha (USGS-06610000), both in meters, measured from a shared first pass. The figure covers May to July 2024 in UTC, passes with reach_q of 2 or more are marked separately, and a dashed line marks the gage crest (10:30 UTC, 29 June 2024). (Bonus: yes. Across the 11 passes with reach_q ≤ 1, SWOT changes follow the gage closely (mean absolute difference about 0.16 m, r ≈ 0.99), including the roughly 3.7 m rise in late June.)

## Data used
| Product | Data within it | Version | Accessed |
| --- | --- | --- | --- |
| USGS WDFN continuous values | USGS-06610000, gage height (parameter 00065), 15-minute, 2024-05-01 to 2024-07-31 UTC | No version; approval status: all Approved (8,481 values) | 2026-12-01 |
| USGS WDFN monitoring locations | USGS-06610000 location (EPSG:4326), altitude and vertical datum | No version | 2026-12-01 |
| NASA SWOT L2 HR RiverSP (reach) | SWORD reach 74295100031: wse, wse_u, reach_q, time_str; kept reach_q ≤ 1 | SWOT_L2_HR_RiverSP_D; SWORD v17b; CRID in granuleUR (PGD0 preferred) | 2026-12-01 |
| NASA SWOT L2 HR Raster 100 m (optional maps) | Scenes covering the gage from one pass, 10 km box: water_frac, water_area, water_area_qual (kept ≤ 2) | SWOT_L2_HR_Raster_100m_D; granule names printed in the notebook | 2026-12-01 |

## How I got it
- **USGS gage height:** `get_usgs` in `module_04_helpers.py`, which wraps `dataretrieval.waterdata.get_continuous` (USGS Water Data APIs). One site over three months is a single request, well under the three-year limit, and the 15-minute record lets each pass be matched within minutes.
- **USGS location:** `get_gage`, which wraps `waterdata.get_monitoring_locations`. It returns the gage point, which I used to check the reach distance.
- **SWOT reach:** `get_swot_reaches`, which wraps the PO.DAAC Hydrocron API. Hydrocron returns one reach's time series in one request without downloading full granules or logging in, so it fits a single-reach question. An alternative would be downloading RiverSP shapefile granules with `earthaccess` and filtering by reach ID, but that means many files for one reach.
- **SWOT Raster (optional maps):** `earthaccess.search_data` around the gage, screened with Session 3's `footprint_covers` and `keep_best_version_d`, then `earthaccess.download`. Raster is only available as files, so `earthaccess` is the route; I downloaded only the scenes from one pass.

## How to reproduce
- Environment: I ran the notebook in the course's `open-water-data` environment (`environment.yml` in the course notebooks, included with this submission), with the **Python (open-water-data)** kernel. Every package the notebook and `module_04_helpers.py` import is in that file.
- Put `module_04_helpers.py` in the same folder as `option2A_omaha.ipynb` and run the notebook from top to bottom.
- NASA Earthdata Login, needed only for the optional Raster section: `earthaccess.login()` reads `EARTHDATA_USERNAME`/`EARTHDATA_PASSWORD` or `~/.netrc`, or asks. A USGS API key is optional, read from `API_USGS_PAT`. No credentials are in the code.
- Hydrocron returned the 2024-06-09 10:42 UTC pass twice, under two CRIDs. As in Session 3's `keep_best_version_d`, the notebook keeps one copy (PGD0 first), which leaves 13 unique passes (the assignment counts 14).
- The optional Raster section downloads about 60–80 MB per scene into `data/raw/swot_raster/`.
- Outputs: `option2A_figure.png`, raw downloads in `data/raw/`, and the figure's values in `data/derived/`.

## Limitations and strengths
- SWOT `wse` is the average water level along a reach several kilometers long (about 17.7 km here; the gage is about 172 m from the reach), while the gage measures one point. Where the water surface slope changes with flow, the reach's change and the gage's change can differ even when both are correct.
- Every pass is flagged at least suspect (reach_q 1; none is 0), so a strict reach_q = 0 filter would remove all the data. I kept reach_q ≤ 1 and marked the two degraded passes (reach_q 2). Those two still sit close to the gage, so the flag is conservative here.
- SWOT's revisit timing limits what it can catch: the gage crested at 10:30 UTC on 29 June 2024 (+3.81 m since the first pass), between a degraded pass 16 hours before and a good pass 21 hours after, so both SWOT passes sit about 0.1–0.2 m below the peak.
- A strength of comparing changes since a shared pass is that the vertical references drop out. No datum conversion is needed between the gage datum and EGM2008, which avoids the decimeter-to-meter uncertainty a VDatum or PROJ conversion would add.

## Publishing plan
- **USGS gage height:** keep a copy of the values I used (`data/raw/usgs_06610000_00065_2024-05-01_2024-07-31.csv`), with approval status and access date. USGS data have no version number, and values can be revised (especially provisional ones), so a later download may differ. Cite USGS NWIS (https://doi.org/10.5066/F7P55KJN) with the site, parameter code and dates, and cite `dataretrieval` (https://doi.org/10.5066/P94I5TX3).
- **SWOT RiverSP:** give download instructions (the Hydrocron request: reach ID, time window, fields) plus a citation of the collection (https://doi.org/10.5067/SWOT-RIVERSP-D) and SWORD version. The product is versioned: a given collection (e.g. Version D) doesn't change, though a reprocessed version can change values and reach IDs, so the version must be cited with the reach ID.
- **SWOT Raster (optional maps):** download instructions (the `earthaccess` search and the granule names) plus the collection DOI, https://doi.org/10.5067/SWOT-RASTER-D. Like RiverSP, it's versioned, and the files are large, so I wouldn't keep a copy.
- **Derived data:** `option2A_swot_gage_change_by_pass.csv`, with one row per pass: reach_id, time (UTC), SWOT pass number, wse, wse_u, reach_q, the matched gage height (ft and m), SWOT change, gage change and their difference (m). These are the values in the figure.