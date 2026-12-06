#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

import requests
import yaml

GITHUB_API = "https://api.github.com"


def github_headers():
    return {
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def github_api(url):
    response = requests.get(url, headers=github_headers(), timeout=60)
    response.raise_for_status()
    return response.json()


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def apk_metadata(path):
    output = subprocess.check_output(
        ["aapt2", "dump", "badging", str(path)],
        text=True,
        stderr=subprocess.STDOUT,
    )

    package = re.search(
        r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",
        output,
    )

    if not package:
        raise ValueError(f"Unable to parse APK metadata: {path}")

    sdk = re.search(r"sdkVersion:'(\d+)'", output)
    target = re.search(r"targetSdkVersion:'(\d+)'", output)
    native = re.findall(r"native-code: '([^']+)'", output)

    return {
        "packageId": package.group(1),
        "versionCode": int(package.group(2)),
        "versionName": package.group(3),
        "minSdk": int(sdk.group(1)) if sdk else None,
        "targetSdk": int(target.group(1)) if target else None,
        "nativeCode": native[0].split(",") if native else [],
    }


def download(url, destination):
    with urlopen(url, timeout=300) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-repo", required=True)
    parser.add_argument("--tag", default="latest")
    parser.add_argument("--package-id", required=True)
    parser.add_argument("--fdroid-dir", default="fdroid")
    parser.add_argument("--staging-dir", default=".mirror-staging")

    args = parser.parse_args()

    owner, repo = args.source_repo.split("/", 1)
    package_id = args.package_id

    fdroid_dir = Path(args.fdroid_dir)
    repo_dir = fdroid_dir / "repo"
    staging_dir = Path(args.staging_dir)

    repo_dir.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)

    if args.tag == "latest":
        release = github_api(f"{GITHUB_API}/repos/{owner}/{repo}/releases/latest")
    else:
        release = github_api(
            f"{GITHUB_API}/repos/{owner}/{repo}/releases/tags/{args.tag}"
        )

    tag = release["tag_name"]
    records = []

    for asset in release.get("assets", []):
        name = asset["name"]

        if not name.lower().endswith(".apk"):
            continue

        with tempfile.TemporaryDirectory() as temp:
            apk_path = Path(temp) / name
            download(asset["browser_download_url"], apk_path)

            metadata = apk_metadata(apk_path)
            digest = sha256_file(apk_path)

        if metadata["packageId"] != package_id:
            print(f"Skipping {name}: packageId mismatch", file=sys.stderr)
            continue

        abi = "universal"
        if metadata["nativeCode"]:
            abi = metadata["nativeCode"][0]

        f_droid_name = f"{package_id}_{metadata['versionCode']}-{abi}.apk"

        record = {
            "packageId": package_id,
            "sourceRepository": args.source_repo,
            "tag": tag,
            "versionCode": metadata["versionCode"],
            "versionName": metadata["versionName"],
            "minSdk": metadata["minSdk"],
            "targetSdk": metadata["targetSdk"],
            "nativeCode": metadata["nativeCode"],
            "abi": abi,
            "originalAsset": name,
            "fdroidAsset": f_droid_name,
            "apkUrl": asset["browser_download_url"],
            "sha256": digest,
            "fileSize": asset["size"],
            "assetId": asset["id"],
            "prerelease": release.get("prerelease", False),
            "releaseNotes": release.get("body", ""),
            "publishedAt": release.get("published_at", ""),
        }

        records.append(record)

        target = repo_dir / f_droid_name
        shutil.copyfile(apk_path, target)

    if not records:
        raise ValueError(f"No Palleria APK assets found for release {tag}")

    staging_file = staging_dir / f"{package_id}-{tag}.json"
    staging_file.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Mirrored {len(records)} APK assets from Palleria {tag}")


if __name__ == "__main__":
    main()