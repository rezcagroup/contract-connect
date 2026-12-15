"""Download and simplify the outline shapes for the maps. Run rarely (boundaries hardly change): python3 pull_shapes.py [region ...]
(name regions, e.g. "python3 pull_shapes.py atx", to refresh only those and keep the rest of data/shapes.json)

Sources (public, no key):
  NYC   Borough Boundaries, clipped to the shoreline, NYC Open Data dataset gthc-hcne
  Westchester  Municipal Boundaries, Westchester County GIS (all 45 cities, towns and villages;
        a town's polygon excludes its villages, and the names match the referral data, e.g. "Ossining Village")
  Austin  City of Austin Council District Boundaries, Austin Open Data dataset w3v2-cj58 ("District 1" to "District 10")
  San Francisco  Current Supervisor Districts, DataSF dataset cqbw-m5m3 (named "District 1" to "District 11")
  Chicago  Boundaries - Community Areas, Chicago Data Portal dataset igwz-8jzy (the 77 community areas, title case)
  Nashville  2022 Council Districts, Nashville Open Data ArcGIS service (named "District 1" to "District 35")
  Los Angeles  LA Council Districts Dec. 2021, LA Open Data dataset pxeu-7j74 (named "District 1" to "District 15")
  Seattle  Seattle City Council Districts, City of Seattle GIS ArcGIS service (named "District 1" to "District 7");
        pull_seattle.py also uses these outlines to place each permit in a district, since Seattle's permits don't say
  Miami-Dade  County Commission Districts, Miami-Dade GIS ArcGIS service (named "District 1" to "District 13");
        pull_miami.py uses them to place each permit, as Seattle does
  Orlando  City Commissioner Districts, City of Orlando ArcGIS service (named "District 1" to "District 6")
  Raleigh  Citizen Advisory Council areas, City of Raleigh ArcGIS service (18 named planning areas, "Five Points",
        "Midtown" ...); pull_raleigh.py places each permit in one. The council-district layer is not reachable.
  San Antonio  City Council Districts, City of San Antonio ArcGIS service (named "District 1" to "District 10")
  Las Vegas  City Council Wards, City of Las Vegas ArcGIS service (named "Ward 1" to "Ward 6"; county islands left out)
  Mesa  City Council Districts, City of Mesa ArcGIS service (named "District 1" to "District 6")
  New Orleans  City Council Districts, data.nola.gov dataset d49t-wy6p (named "District A" to "District E")
  Pittsburgh  City Council Districts 2022, City of Pittsburgh ArcGIS service (named "District 1" to "District 9")
  Cincinnati  Statistical Neighborhood Approximations 2020, CAGIS ArcGIS service (50 neighborhoods, "Avondale", "Over-the-Rhine" ...)
  Baton Rouge  Metropolitan Council Districts, East Baton Rouge GIS (named "District 1" to "District 12"; the whole parish)
  Denver  City Council Districts, City and County of Denver ArcGIS service (named "District 1" to "District 13")
  Fort Worth  City Council Districts, City of Fort Worth ArcGIS service (named "District 2" to "District 11"; the mayor holds seat 1)
  Louisville  Metro Council Districts, LOJIC ArcGIS service (named "District 1" to "District 26"; all of Jefferson County)
  Columbus  City Council Districts, City of Columbus ArcGIS service (named "District 1" to "District 9")
  Minneapolis  City Council Wards (2022), City of Minneapolis ArcGIS service (named "Ward 1" to "Ward 13")
  Boston  BPDA Neighborhoods, Boston Planning ArcGIS service (26 neighborhoods, "Back Bay", "Dorchester" ...)
Writes data/shapes.json: {"nyc": {"Brooklyn": [[ring, ...], ...]}, "wc": {...}, ..., "sea": {...}, "mia": {...}, "orl": {...}, "ral": {...}, "sa": {...}, "lv": {...}, "bos": {...}, "mesa": {...}, "nola": {...}, "pgh": {...}, "cin": {...}, "btr": {...}, "den": {...}, "ftw": {...}, "lou": {...}, "cbus": {...}, "mpls": {...}} with rings as [[lng, lat], ...],
simplified to about 40 m and rounded to 5 decimals (about 1 m), small islands dropped. build.py puts it in the pages.
"""
import json, math, sys, urllib.request
from pathlib import Path

R = Path(__file__).parent
SOURCES = {
    "nyc": ("https://data.cityofnewyork.us/resource/gthc-hcne.geojson", "boroname"),
    "wc": ("https://giswww.westchestergov.com/arcgis/rest/services/MunicipalBoundaries/MapServer/0/query"
           "?where=1%3D1&outFields=NAME&outSR=4326&f=geojson", "NAME"),
    "atx": ("https://data.austintexas.gov/resource/w3v2-cj58.geojson", "district_name"),
    "sf": ("https://data.sf.gov/resource/cqbw-m5m3.geojson", "sup_dist"),
    "chi": ("https://data.cityofchicago.org/resource/igwz-8jzy.geojson", "community"),
    "nash": ("https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/2022_Council_Districts_(Future)_view/FeatureServer/0/query"
             "?where=1%3D1&outFields=DISTRICT&outSR=4326&f=geojson", "DISTRICT"),
    "la": ("https://data.lacity.org/resource/pxeu-7j74.geojson", "name"),
    "sea": ("https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Seattle_City_Council_Districts/FeatureServer/0/query"
            "?where=1%3D1&outFields=C_DISTRICT&outSR=4326&f=geojson", "C_DISTRICT"),
    "mia": ("https://services.arcgis.com/8Pc9XBTAsYuxx9Ny/arcgis/rest/services/CommissionDistrict_gdb/FeatureServer/0/query"
            "?where=1%3D1&outFields=ID&outSR=4326&f=geojson", "ID"),
    "orl": ("https://services5.arcgis.com/mMuoPCaIYD4wEgDl/arcgis/rest/services/OrlandoPoliticalCommDist/FeatureServer/0/query"
            "?where=1%3D1&outFields=CommissionerDistrictID&outSR=4326&f=geojson", "CommissionerDistrictID"),
    "ral": ("https://services.arcgis.com/v400IkDOw1ad7Yad/arcgis/rest/services/Raleigh_Citizen_Advisory_Council/FeatureServer/0/query"
            "?where=1%3D1&outFields=name&outSR=4326&f=geojson", "name"),
    "sa": ("https://services.arcgis.com/g1fRTDLeMgspWrYp/arcgis/rest/services/CouncilDistricts/FeatureServer/2/query"
           "?where=1%3D1&outFields=District&outSR=4326&f=geojson", "District"),
    "lv": ("https://services1.arcgis.com/F1v0ufATbBQScMtY/arcgis/rest/services/Council_Wards/FeatureServer/337/query"
           "?where=WARD+IN+(%271%27,%272%27,%273%27,%274%27,%275%27,%276%27)&outFields=WARD&outSR=4326&f=geojson", "WARD"),
    "mesa": ("https://services2.arcgis.com/1gVyYKfYgW5Nxb1V/arcgis/rest/services/MesaCouncilDistricts/FeatureServer/0/query"
             "?where=1%3D1&outFields=DISTRICT&outSR=4326&f=geojson", "DISTRICT"),
    "nola": ("https://data.nola.gov/resource/d49t-wy6p.geojson", "districtid"),
    "pgh": ("https://services1.arcgis.com/YZCmUqbcsUpOKfj7/arcgis/rest/services/PGHWebCouncilDistricts/FeatureServer/0/query"
            "?where=1%3D1&outFields=council_district&outSR=4326&f=geojson", "council_district"),
    "cin": ("https://services.arcgis.com/JyZag7oO4NteHGiq/arcgis/rest/services/Open_Data_Feature_Collection/FeatureServer/12/query"
            "?where=1%3D1&outFields=SNA_NAME&outSR=4326&f=geojson", "SNA_NAME"),
    "btr": ("https://maps.brla.gov/gis/rest/services/Governmental_Units/Council_District/MapServer/0/query"
            "?where=1%3D1&outFields=DISTRICT_NUM&outSR=4326&f=geojson", "DISTRICT_NUM"),
    "den": ("https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_ADMN_COUNCILDIST_A/FeatureServer/3/query"
            "?where=1%3D1&outFields=DIST_NUM&outSR=4326&f=geojson", "DIST_NUM"),
    "ftw": ("https://mapit.fortworthtexas.gov/ags/rest/services/CIVIC/OpenData_Boundaries/MapServer/2/query"
            "?where=1%3D1&outFields=DISTRICT&outSR=4326&f=geojson", "DISTRICT"),
    "lou": ("https://gis.lojic.org/maps/rest/services/LojicSolutions/OpenDataPolitical/MapServer/8/query"
            "?where=1%3D1&outFields=COUNDIST&outSR=4326&f=geojson", "COUNDIST"),
    "cbus": ("https://maps2.columbus.gov/arcgis/rest/services/Schemas/BaseLayers/MapServer/3/query"
             "?where=1%3D1&outFields=DISTRICT&outSR=4326&f=geojson", "DISTRICT"),
    "mpls": ("https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/msvcWards_2022/FeatureServer/0/query"
             "?where=1%3D1&outFields=BDNUM&outSR=4326&f=geojson", "BDNUM"),
    "bos": ("https://gis.bostonplans.org/hosting/rest/services/Hosted/Boston_Neighborhood_Boundaries/FeatureServer/5/query"
            "?where=1%3D1&outFields=name&outSR=4326&f=geojson", "name"),
}
NAME = {"sf": lambda v: f"District {int(float(v))}", "nash": lambda v: f"District {int(float(v))}", "la": lambda v: f"District {int(float(v))}", "sea": lambda v: f"District {int(float(v))}", "mia": lambda v: f"District {int(float(v))}", "orl": lambda v: f"District {int(float(v))}", "sa": lambda v: f"District {int(float(v))}", "lv": lambda v: f"Ward {int(float(v))}", "mesa": lambda v: f"District {int(float(v))}", "pgh": lambda v: f"District {int(float(v))}", "btr": lambda v: f"District {int(float(v))}", "den": lambda v: f"District {int(float(v))}", "ftw": lambda v: f"District {int(float(v))}", "lou": lambda v: f"District {int(float(v))}", "cbus": lambda v: f"District {int(float(v))}", "mpls": lambda v: f"Ward {int(float(v))}", "cin": lambda v: v.replace("_", " / "), "nola": lambda v: f"District {v.strip().upper()}", "chi": lambda v: " ".join(w.capitalize() for w in v.split())}  # how a region's area names are written, where the source differs
TOL = 0.0004          # simplification tolerance in degrees of latitude (~40 m)
MIN_AREA = 2e-6       # drop islands smaller than this (square degrees, ~0.02 sq km)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "contract-connect-shapes"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def simplify(pts, tol, k):
    """Douglas-Peucker on [lng, lat] points, with longitude scaled by k = cos(latitude)."""
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a][0] * k, pts[a][1]
        bx, by = pts[b][0] * k, pts[b][1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        best, idx = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i][0] * k, pts[i][1]
            d = abs(dy * (px - ax) - dx * (py - ay)) / L if L else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, f in zip(pts, keep) if f]


def area(ring, k):
    return abs(sum((ring[i][0] * k) * ring[i + 1][1] - (ring[i + 1][0] * k) * ring[i][1] for i in range(len(ring) - 1))) / 2


def polygons(geom):
    return [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]


def main():
    path = R / "data" / "shapes.json"
    only = sys.argv[1:]
    out = json.loads(path.read_text()) if only and path.exists() else {}
    for region, (url, field) in SOURCES.items():
        if only and region not in only:
            continue
        shapes, npts = {}, 0
        for f in fetch(url)["features"]:
            name, geom = f["properties"][field], f["geometry"]
            if name is None or not geom:  # unnamed pieces (Denver has one) aren't an area anyone can pick
                continue
            name = NAME[region](name) if region in NAME else name
            if not geom:
                continue
            for poly in polygons(geom):
                k = math.cos(math.radians(poly[0][0][1]))
                if area(poly[0], k) < MIN_AREA:
                    continue
                rings = []
                for ring in poly:
                    s = simplify(ring, TOL, k)
                    if len(s) >= 4 and area(s, k) >= MIN_AREA / 4:
                        rings.append([[round(x, 5), round(y, 5)] for x, y in s])
                if rings:
                    shapes.setdefault(name, []).append(rings)
                    npts += sum(len(r) for r in rings)
        if not shapes:
            sys.exit(f"{region}: no areas came back; keeping the existing shapes file")
        out[region] = dict(sorted(shapes.items()))
        print(f"{region}: {len(shapes)} areas, {npts} points")
    path.write_text(json.dumps(out, separators=(",", ":")))
    print("Wrote", path, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
