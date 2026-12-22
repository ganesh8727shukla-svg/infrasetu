import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.deps import require_roles
from app.models import User

router = APIRouter(prefix="/gis", tags=["GIS integrations"])

NIC_MAHARASHTRA_ROADS = (
    "https://webgis1.nic.in/nicstreet/rest/services/"
    "terraintile1/MapServer/233/query"
)


@router.get("/roads")
def official_road_network(
    west: float = Query(ge=-180, le=180),
    south: float = Query(ge=-90, le=90),
    east: float = Query(ge=-180, le=180),
    north: float = Query(ge=-90, le=90),
    _: User = Depends(require_roles("admin", "citizen")),
):
    """Read the public NIC Maharashtra road reference layer for a map extent."""
    if west >= east or south >= north:
        raise HTTPException(status_code=422, detail="Invalid map extent")

    geometry = (
        f'{{"xmin":{west},"ymin":{south},"xmax":{east},"ymax":{north},'
        '"spatialReference":{"wkid":4326}}'
    )
    params = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": "true",
        "geometry": geometry,
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "outSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "resultRecordCount": "500",
        "f": "geojson",
    }

    try:
        response = httpx.get(NIC_MAHARASHTRA_ROADS, params=params, timeout=15.0)
        response.raise_for_status()
        collection = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="The official NIC road reference layer is temporarily unavailable",
        ) from exc

    if collection.get("type") != "FeatureCollection" or not isinstance(
        collection.get("features"), list
    ):
        raise HTTPException(
            status_code=502,
            detail="The official NIC service returned an unsupported response",
        )

    collection["source"] = "NIC webGIS1 Maharashtra_road layer"
    collection["sourceUrl"] = NIC_MAHARASHTRA_ROADS.rsplit("/query", 1)[0]
    collection["truncated"] = bool(collection.get("exceededTransferLimit"))
    return collection
