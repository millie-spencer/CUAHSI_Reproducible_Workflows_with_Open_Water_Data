"""Helpers for Session 6 (Module 4): get each product for one place and time window.

Each function wraps an access route from the Module 3 sessions and returns two things:
the data, and an ``info`` dictionary with the same keys from every function:

- product: what the data are and the route used
- ids: what was asked for (site, parameter code, COMID, reach IDs or granule name)
- version: the product or model version that came back (None for USGS, which has no version)
- quality: USGS approval status counts (None for the other products; their flags are in the data)
- request_url: the request or source address
- retrieved_utc: when the data were retrieved, in UTC Values come back in each agency's own units, times and
coordinate reference system, so that the notebook can practise lining them up.

Released under the GNU General Public License v3.0 (GPL-3.0), like the rest of the course.
"""
from concurrent.futures import ThreadPoolExecutor

import earthaccess
import fsspec
import geopandas as gpd
import nwmurl
import pandas as pd
import requests
import xarray as xr
from dataretrieval import waterdata
from kerchunk.combine import MultiZarrToZarr
from kerchunk.hdf import SingleHdf5ToZarr

HYDROCRON = "https://soto.podaac.earthdatacloud.nasa.gov/hydrocron/v1/timeseries"


def _now_utc():
    """The current time in UTC, as text, to record when data were retrieved."""
    return pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- USGS (Session 5)

def get_gage(site):
    """Return the USGS monitoring location record (a one-row GeoDataFrame, EPSG:4326) and info."""
    gage, md = waterdata.get_monitoring_locations(monitoring_location_id=site)
    info = {"product": "USGS WDFN monitoring locations", "ids": [site], "version": None, "quality": None,
            "request_url": md.url, "retrieved_utc": _now_utc()}
    return gage, info


def get_usgs(site, parameter_code, start, end):
    """Return USGS continuous (15-minute) values for one site and parameter, and info.

    start and end are ISO dates or times in UTC, e.g. "2025-12-01" and "2025-12-31".
    The table keeps the WDFN columns: time (UTC), value, unit_of_measure, approval_status, ...
    """
    data, md = waterdata.get_continuous(monitoring_location_id=site, parameter_code=parameter_code,
                                        time=f"{start}T00:00:00Z/{end}T23:59:59Z")
    data = data.sort_values("time").reset_index(drop=True)
    info = {"product": "USGS WDFN continuous values", "ids": [site, parameter_code],
            "version": None, "quality": data["approval_status"].value_counts().to_dict(),
            "request_url": md.url, "retrieved_utc": _now_utc()}
    return data, info


# ---------------------------------------------------------------- NOAA NWM (Session 4)

def _index_one(url):
    """Scan one NetCDF file's internal layout and return its kerchunk references."""
    with fsspec.open(url, "rb", block_size=2**20) as f:  # one 1 MB read covers the file's metadata
        return SingleHdf5ToZarr(f, url, inline_threshold=500).translate()


def _combine(singles):
    """Combine single-file references into one forecast."""
    return MultiZarrToZarr(singles, remote_protocol="https", concat_dims=["time"],
                           identical_dims=["feature_id", "reference_time", "crs"]).translate()


def build_refs(day, hour):
    """Build kerchunk references for the 18 hourly files of one NWM short-range forecast.

    day is "YYYYMMDD" and hour is the issue hour in UTC ("00" to "23").
    """
    urls = nwmurl.generate_urls_operational(
        start_date=f"{day}0000", end_date=f"{day}0000",
        fcst_cycle=[int(hour)], lead_time=list(range(1, 19)),
        varinput=1, geoinput=1, runinput=1,  # channel_rt (streamflow), CONUS, short_range
        urlbaseinput=3,                      # Google Cloud national-water-model archive (no key)
        meminput=None)
    with ThreadPoolExecutor(8) as pool:      # one request per file: a few at a time is polite
        singles = list(pool.map(_index_one, urls))
    # kerchunk starts its own event loop, which fails inside Jupyter's running loop,
    # so the combine step runs in its own thread
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(_combine, singles).result()


def open_refs(refs):
    """Open kerchunk references lazily with xarray: values are read only when needed."""
    return xr.open_dataset("reference://", engine="zarr", chunks={}, consolidated=False, zarr_format=2,
                           storage_options={"fo": refs, "remote_protocol": "https",
                                            "remote_options": {"asynchronous": True}})


def get_nwm_forecasts(comid, issue_times):
    """Return NWM short-range streamflow forecasts for one reach, and info.

    issue_times is a list of (day, hour) pairs, e.g. [("20251211", "00")].
    The table has one row per forecast hour: issued (the forecast reference time),
    valid_time and streamflow in m³/s, as NWM stores them (times in UTC, without a time zone).
    """
    rows, versions = [], set()
    for day, hour in issue_times:
        nwm = open_refs(build_refs(day, hour))
        versions.add(nwm.attrs.get("NWM_version_number"))
        q = nwm["streamflow"].sel(feature_id=comid).load()
        rows.append(pd.DataFrame({"issued": pd.Timestamp(f"{day} {hour}:00"),
                                  "valid_time": q["time"].values,
                                  "streamflow": q.values}))
    data = pd.concat(rows, ignore_index=True)
    info = {"product": "NOAA NWM short_range channel_rt (CONUS)", "ids": [comid],
            "version": {"model_version": sorted(versions), "units": q.attrs.get("units"),
                        "issue_times": [f"{d} {h}Z" for d, h in issue_times]}, "quality": None,
            "request_url": "https://storage.googleapis.com/national-water-model/", "retrieved_utc": _now_utc()}
    return data, info


# ---------------------------------------------------------------- NASA SWOT (Session 3)

def get_swot_reaches(reach_ids, start, end):
    """Return SWOT RiverSP reach observations for SWORD reaches, with each reach's line, and info.

    start and end are UTC times, e.g. "2025-12-01T00:00:00Z". The GeoDataFrame (EPSG:4326)
    has one row per reach and pass with the reach centerline as its geometry; passes without
    data are dropped. wse is in meters above the EGM2008 geoid.
    """
    fields = ("reach_id,time_str,wse,wse_u,reach_q,p_lat,p_lon,"
              "sword_version,collection_shortname,granuleUR")
    parts = []
    for reach_id in reach_ids:
        params = {"feature": "Reach", "feature_id": reach_id, "start_time": start, "end_time": end,
                  "output": "geojson", "fields": fields}
        response = requests.get(HYDROCRON, params=params, timeout=60)
        response.raise_for_status()
        features = response.json()["results"]["geojson"]["features"]
        parts.append(gpd.GeoDataFrame.from_features(features, crs="EPSG:4326"))
    data = pd.concat(parts, ignore_index=True)
    data = data[data["time_str"] != "no_data"].copy()
    for col in ["wse", "wse_u", "p_lat", "p_lon"]:
        data[col] = data[col].astype(float)
    data["reach_q"] = data["reach_q"].astype(int)
    data["time"] = pd.to_datetime(data["time_str"])
    info = {"product": "SWOT RiverSP reaches (PO.DAAC hydrocron)", "ids": list(reach_ids),
            "version": {"collection": sorted(data["collection_shortname"].unique()),
                        "sword_version": sorted(data["sword_version"].unique())}, "quality": None,
            "request_url": HYDROCRON, "retrieved_utc": _now_utc()}
    return data, info


def get_swot_raster(lon, lat, start, end, tile, day, local_path="data/raw/swot_raster"):
    """Download one SWOT Raster (100 m, Version D) granule and return it as an xarray Dataset, and info.

    Searches granules whose footprint contains (lon, lat) between start and end (dates),
    keeps those in the UTM tile named by tile (e.g. "_UTM10U_") and opens the one whose
    file name contains day (e.g. "20251212T"). Needs an Earthdata Login.
    """
    earthaccess.login()  # reads EARTHDATA_USERNAME / EARTHDATA_PASSWORD if they are set
    results = earthaccess.search_data(short_name="SWOT_L2_HR_Raster_100m_D",
                                      temporal=(start, end), point=(lon, lat))
    names = [g["umm"]["GranuleUR"] for g in results]
    matches = [g for g in results if tile in g["umm"]["GranuleUR"] and day in g["umm"]["GranuleUR"]]
    if not matches:
        raise ValueError(f"No Raster granule has both {tile!r} and {day!r} in its name. Found: {names}")
    granule = matches[0]
    path = earthaccess.download([granule], local_path=local_path)[0]
    info = {"product": "SWOT Raster 100 m (earthaccess)", "ids": [granule["umm"]["GranuleUR"]],
            "version": "SWOT_L2_HR_Raster_100m_D", "quality": None, "request_url": str(path), "retrieved_utc": _now_utc()}
    return xr.open_dataset(path), info
