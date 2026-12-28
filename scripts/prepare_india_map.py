
import json
import re
from pathlib import Path

from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform


ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = ROOT / "assets" / "maps" / "india-states.geojson"
OUTPUT_FILE = ROOT / "assets" / "maps" / "india-map.json"

# Current Indian administrative divisions.
STATES = {
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar",
    "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya",
    "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan",
    "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
}

PLAYABLE = {
    "West Bengal",
    "Rajasthan",
    "Kerala",
}

# Combine the two historical entries into today's single UT.
MERGED_UT = "Dadra and Nagar Haveli and Daman and Diu"

UT_RENAMES = {
    "Dadra & Nagar Haveli": MERGED_UT,
    "Daman & Diu": MERGED_UT,
    "Andaman & Nicobar": "Andaman and Nicobar Islands",
    "Delhi": "Delhi",
}

WIDTH = 600
HEIGHT = 700
PADDING = 20
SIMPLIFY_TOLERANCE = 0.025

def slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type == "MultiPolygon":
        return list(geometry.geoms)

    raise ValueError(f"Unsupported geometry: {geometry.geom_type}")


def main():
    with INPUT_FILE.open("r", encoding="utf-8") as file:
        source = json.load(file)

    grouped = {}

    for feature in source["features"]:
        properties = feature["properties"]
        original_name = properties["STNAME_SH"].strip()
        name = UT_RENAMES.get(original_name, original_name)

        geometry = shape(feature["geometry"])

        if name in grouped:
            grouped[name].append(geometry)
        else:
            grouped[name] = [geometry]

    # Combine the two old UT geometries.
    combined = {}

    for name, geometries in grouped.items():
        combined[name] = unary_union(geometries)

    # Check the administrative division count.
    state_names = STATES.intersection(combined.keys())

    ut_names = set(combined.keys()) - STATES

    expected_uts = {
        "Andaman and Nicobar Islands",
        "Chandigarh",
        "Delhi",
        "Jammu & Kashmir",
        "Ladakh",
        "Lakshadweep",
        "Puducherry",
        MERGED_UT,
    }

    if state_names != STATES:
        raise ValueError(
            f"State mismatch. Missing: {STATES - state_names}"
        )

    if ut_names != expected_uts:
        raise ValueError(
            f"UT mismatch. Found: {sorted(ut_names)}"
        )

    # Apply a simple longitude correction for a more natural map shape.
    longitude_scale = 0.90

    projected = {}

    for name, geometry in combined.items():
        geometry = transform(
            lambda x, y, z=None: (x * longitude_scale, y),
            geometry,
        )

        geometry = geometry.simplify(
            SIMPLIFY_TOLERANCE,
            preserve_topology=True,
        )

        projected[name] = geometry

    min_x = min(g.bounds[0] for g in projected.values())
    min_y = min(g.bounds[1] for g in projected.values())
    max_x = max(g.bounds[2] for g in projected.values())
    max_y = max(g.bounds[3] for g in projected.values())

    scale = min(
        (WIDTH - 2 * PADDING) / (max_x - min_x),
        (HEIGHT - 2 * PADDING) / (max_y - min_y),
    )

    map_width = (max_x - min_x) * scale
    map_height = (max_y - min_y) * scale

    offset_x = (WIDTH - map_width) / 2
    offset_y = (HEIGHT - map_height) / 2

    def screen_point(x, y):
        sx = offset_x + (x - min_x) * scale
        sy = offset_y + (max_y - y) * scale
        return sx, sy

    def ring_to_path(ring):
        points = list(ring.coords)

        if not points:
            return ""

        result = []

        for index, (x, y) in enumerate(points):
            sx, sy = screen_point(x, y)
            command = "M" if index == 0 else "L"
            result.append(f"{command}{sx:.1f},{sy:.1f}")

        result.append("Z")
        return " ".join(result)

    def geometry_to_path(geometry):
        paths = []

        for polygon in polygon_parts(geometry):
            paths.append(ring_to_path(polygon.exterior))

            for interior in polygon.interiors:
                paths.append(ring_to_path(interior))

        return " ".join(paths)

    features = []

    for name in sorted(combined.keys()):
        geometry = projected[name]
        representative = geometry.representative_point()

        label_x, label_y = screen_point(
            representative.x,
            representative.y,
        )

        features.append({
            "id": slugify(name),
            "name": name,
            "category": "state" if name in STATES else "union_territory",
            "playable": name in PLAYABLE,
            "path": geometry_to_path(geometry),
            "label": {
                "x": round(label_x, 1),
                "y": round(label_y, 1),
            },
        })

    output = {
        "viewBox": f"0 0 {WIDTH} {HEIGHT}",
        "width": WIDTH,
        "height": HEIGHT,
        "featureCount": len(features),
        "stateCount": len(state_names),
        "unionTerritoryCount": len(ut_names),
        "features": features,
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, separators=(",", ":"))

    print("India map generated successfully!")
    print("States:", len(state_names))
    print("Union Territories:", len(ut_names))
    print("Total regions:", len(features))
    print("Playable destinations:", ", ".join(sorted(PLAYABLE)))
    print("Output:", OUTPUT_FILE)
    print("File size:", OUTPUT_FILE.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
