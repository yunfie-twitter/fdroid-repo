#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mirror-dir", default=".mirror-staging")
    parser.add_argument("--output", required=True)

    args = parser.parse_args()
    mirror_dir = Path(args.mirror_dir)

    mapping = {}

    for record_file in mirror_dir.glob("*.json"):
        records = json.loads(record_file.read_text(encoding="utf-8"))

        for record in records:
            mapping[record["fdroidAsset"]] = {
                "packageId": record["packageId"],
                "sourceRepository": record["sourceRepository"],
                "tag": record["tag"],
                "versionCode": record["versionCode"],
                "versionName": record["versionName"],
                "abi": record["abi"],
                "originalAsset": record["originalAsset"],
                "githubReleaseUrl": record["apkUrl"],
                "sha256": record["sha256"],
                "fileSize": record["fileSize"],
                "prerelease": record["prerelease"],
            }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()