#!/usr/bin/env python3
"""Prepare and verify a small OpenStreetMap bus-stop sample for Week 1."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen


REGIONS = ("us-east-1", "us-west-2")
OVERPASS = "https://overpass-api.de/api/interpreter"
BBOX = (10.755, 106.657, 10.805, 106.720)
MAX_POINTS = 30
MAX_BYTES = 1024 * 1024
QUERY = (
    '[out:json][timeout:25];node["highway"="bus_stop"]["name"]'
    f"({','.join(map(str, BBOX))});out body asc {MAX_POINTS};"
)
RAW_FILE = "hcm-bus-stops-sample.overpass.json"
GEOJSON_FILE = "bus-stops-hcm-sample.geojson"
ATTRIBUTION = "© OpenStreetMap contributors"
LICENSE = "ODbL-1.0"


def features_from_osm(payload):
    data = json.loads(payload)
    elements = data.get("elements")
    if data.get("remark") or not isinstance(elements, list) or not 1 <= len(elements) <= MAX_POINTS:
        raise ValueError("Overpass did not return a complete sample.")

    snapshot = data["osm3s"]["timestamp_osm_base"]
    datetime.fromisoformat(snapshot.replace("Z", "+00:00"))
    south, west, north, east = BBOX
    features = []
    seen = set()
    for element in elements:
        node_id = element["id"]
        tags = element["tags"]
        lon, lat = element["lon"], element["lat"]
        if (
            type(node_id) is not int or node_id <= 0 or node_id in seen
            or element["type"] != "node" or tags["highway"] != "bus_stop"
            or not tags["name"].strip() or type(lon) not in (int, float)
            or type(lat) not in (int, float)
            or not (west <= lon <= east and south <= lat <= north)
        ):
            raise ValueError(f"Invalid or duplicate bus-stop node: {node_id!r}")
        seen.add(node_id)
        features.append({
            "type": "Feature",
            "id": f"node/{node_id}",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"osm_id": node_id, "name": tags["name"], "highway": "bus_stop"},
        })
    return snapshot, features


def fetch(output_dir):
    request = Request(
        f"{OVERPASS}?{urlencode({'data': QUERY})}",
        headers={"Accept": "application/json", "User-Agent": "MappingOnRDS-AWS-Academy/1.0"},
    )
    with urlopen(request, timeout=40) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("The Overpass response exceeds the sample size limit.")

    snapshot, features = features_from_osm(raw)
    geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "attribution": ATTRIBUTION,
            "attribution_url": "https://www.openstreetmap.org/copyright",
            "license": LICENSE,
            "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
            "overpass_endpoint": OVERPASS,
            "overpass_query": QUERY,
            "query_bbox_south_west_north_east": list(BBOX),
            "osm_snapshot_utc": snapshot,
            "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "point_count": len(features),
        },
        "features": features,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / RAW_FILE).write_bytes(raw)
    (output_dir / GEOJSON_FILE).write_text(
        json.dumps(geojson, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Prepared {len(features)} OSM bus stops in {output_dir}")


def aws(region, *args, check=True):
    return subprocess.run(
        ["aws", "--region", region, "--no-cli-pager", *args],
        capture_output=True, text=True, check=check,
    )


def upload(output_dir, bucket, region, label):
    raw_file = output_dir / RAW_FILE
    geojson_file = output_dir / GEOJSON_FILE
    snapshot, features = features_from_osm(raw_file.read_bytes())
    geojson = json.loads(geojson_file.read_bytes())
    metadata = geojson["metadata"]
    if (
        geojson["type"] != "FeatureCollection" or geojson["features"] != features
        or metadata["point_count"] != len(features)
        or metadata["osm_snapshot_utc"] != snapshot
        or metadata["attribution"] != ATTRIBUTION or metadata["license"] != LICENSE
    ):
        raise ValueError("The GeoJSON does not match the source sample.")
    if label and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", label):
        raise ValueError("The upload label must be 1–64 letters, digits, underscores or hyphens.")

    owner = aws(region, "sts", "get-caller-identity", "--query", "Account", "--output", "text").stdout.strip()
    bucket_args = ("--bucket", bucket, "--expected-bucket-owner", owner)
    location = aws(region, "s3api", "get-bucket-location", *bucket_args, "--output", "json")
    if (json.loads(location.stdout)["LocationConstraint"] or "us-east-1") != region:
        raise ValueError("The bucket and requested Region differ.")

    suffix = f"{label}/" if label else ""
    objects = (
        (raw_file, f"raw/osm/{suffix}{RAW_FILE}", "application/json"),
        (geojson_file, f"prepared/{suffix}{GEOJSON_FILE}", "application/geo+json"),
    )
    with tempfile.TemporaryDirectory() as directory:
        downloaded = Path(directory) / "downloaded"
        for file, key, content_type in objects:
            object_args = (*bucket_args, "--key", key)
            put = aws(
                region, "s3api", "put-object", *object_args,
                "--body", str(file), "--if-none-match", "*", "--content-type", content_type,
                "--server-side-encryption", "AES256",
                "--metadata", f"source=OpenStreetMap,license={LICENSE}", check=False,
            )
            if put.returncode and "(PreconditionFailed)" not in put.stderr:
                raise RuntimeError(put.stderr.strip())
            aws(region, "s3api", "get-object", *object_args, str(downloaded))
            if downloaded.read_bytes() != file.read_bytes():
                raise ValueError(f"Object differs from {file}: s3://{bucket}/{key}. Use a new --label.")
            print(f"Verified s3://{bucket}/{key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("fetch", help="Download and prepare the OSM sample.")
    prepare.add_argument("directory", type=Path)
    publish = commands.add_parser("upload", help="Upload both local files and verify their bytes.")
    publish.add_argument("directory", type=Path)
    publish.add_argument("bucket")
    publish.add_argument("--region", choices=REGIONS, default="us-east-1")
    publish.add_argument("--label", help="Optional folder name for a new snapshot in an existing bucket.")
    args = parser.parse_args()
    try:
        if args.command == "fetch":
            fetch(args.directory)
        else:
            upload(args.directory, args.bucket, args.region, args.label)
    except subprocess.CalledProcessError as error:
        parser.exit(1, (error.stderr or str(error)).strip() + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
