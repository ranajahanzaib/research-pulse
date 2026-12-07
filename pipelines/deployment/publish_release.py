"""Validate and publish immutable atlas artifacts to R2."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from pipelines.validation.validate_release import validate_release


def digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def wrangler(*args, check=True):
    return subprocess.run(["pnpm", "exec", "wrangler", *args], check=check,
                          capture_output=True, text=True)


def r2_mode_args(mode):
    return ["--local"] if mode == "local" else ["--remote"]


def remote_object(bucket, key, destination, mode):
    result = wrangler("r2", "object", "get", f"{bucket}/{key}", "--file", str(destination), *r2_mode_args(mode), check=False)
    if result.returncode == 0:
        return True
    message = (result.stderr + result.stdout).casefold()
    if "not found" in message or "no such key" in message or "does not exist" in message or "404" in message:
        return False
    raise RuntimeError("could not check existing R2 object; verify Wrangler credentials and bucket access")


def upload_immutable(bucket, key, source, expected_digest, mode):
    with tempfile.TemporaryDirectory(prefix="atlas-r2-verify-") as directory:
        downloaded = Path(directory) / "remote-object"
        if remote_object(bucket, key, downloaded, mode):
            if digest(downloaded) != expected_digest:
                raise ValueError(f"immutable R2 key already contains different bytes: {key}")
            return
        wrangler("r2", "object", "put", f"{bucket}/{key}", "--file", str(source), *r2_mode_args(mode))
        if not remote_object(bucket, key, downloaded, mode) or digest(downloaded) != expected_digest:
            raise ValueError(f"R2 read-back checksum failed for {key}")


def admin_post(base_url, token, endpoint, payload):
    if not base_url.startswith("https://") and not base_url.startswith("http://localhost"):
        raise ValueError("--worker-url must use HTTPS (HTTP is allowed for localhost)")
    body = json.dumps(payload).encode()
    request = urllib.request.Request(base_url.rstrip("/") + endpoint, data=body,
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                                     method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"release pointer update rejected ({exc.code}): {detail}") from exc
    print(json.dumps(result, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, help="Validated atlas JSON artifact")
    parser.add_argument("--manifest", type=Path, help="Sidecar manifest (defaults to <release>.manifest.json)")
    parser.add_argument("--bucket", default=os.environ.get("ATLAS_R2_BUCKET", "research-pulse-releases"))
    parser.add_argument("--r2-mode", choices=("remote", "local"), default=os.environ.get("ATLAS_R2_MODE", "remote"))
    parser.add_argument("--action", choices=("publish", "promote", "rollback"), default="publish")
    parser.add_argument("--worker-url", default=os.environ.get("ATLAS_WORKER_URL"))
    parser.add_argument("--expected-current", help="Current release ID, or 'none' for initial promotion")
    parser.add_argument("--expected-current-sha256", help="Digest of the currently active release")
    args = parser.parse_args(argv)

    if args.action == "rollback":
        token = os.environ.get("ATLAS_RELEASE_ADMIN_TOKEN")
        if not args.worker_url or not token or not args.expected_current or not args.expected_current_sha256:
            parser.error("rollback requires ATLAS_WORKER_URL, ATLAS_RELEASE_ADMIN_TOKEN, --expected-current, and --expected-current-sha256")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", args.expected_current):
            parser.error("--expected-current must be the active release ID")
        if not re.fullmatch(r"[a-f0-9]{64}", args.expected_current_sha256):
            parser.error("--expected-current-sha256 must be the active release SHA-256")
        try:
            admin_post(args.worker_url, token, "/api/releases/rollback",
                       {"expected_current_release_id": args.expected_current,
                        "expected_current_sha256": args.expected_current_sha256})
        except (urllib.error.URLError, RuntimeError, ValueError) as exc:
            print(f"Rollback failed: {exc}", file=sys.stderr)
            return 1
        return 0

    if not args.release:
        parser.error("--release is required for publish and promote")
    token = os.environ.get("ATLAS_RELEASE_ADMIN_TOKEN")
    if args.action == "promote":
        if not args.worker_url or not token:
            parser.error("promotion requires ATLAS_WORKER_URL and ATLAS_RELEASE_ADMIN_TOKEN")
        if args.expected_current is None:
            parser.error("promotion requires --expected-current (use 'none' for the first release)")
        if args.expected_current == "none" and args.expected_current_sha256 is not None:
            parser.error("--expected-current-sha256 must be omitted for the initial promotion")
        if args.expected_current != "none" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", args.expected_current):
            parser.error("--expected-current must be a release ID or 'none'")
        if args.expected_current != "none" and not args.expected_current_sha256:
            parser.error("promotion of an existing release requires --expected-current-sha256")
        if args.expected_current_sha256 and not re.fullmatch(r"[a-f0-9]{64}", args.expected_current_sha256):
            parser.error("--expected-current-sha256 must be a release SHA-256")

    manifest_path = args.manifest or args.release.with_suffix(args.release.suffix + ".manifest.json")
    report = validate_release(args.release, manifest_path)
    if not report["valid"]:
        parser.error("release validation failed: " + "; ".join(report["issues"]))
    manifest = json.loads(manifest_path.read_text())
    release_id = manifest.get("release_id")
    checksum = manifest.get("sha256")
    if not isinstance(release_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", release_id):
        parser.error("release_id must contain only letters, numbers, period, underscore, or hyphen")
    if not isinstance(checksum, str) or not re.fullmatch(r"[a-f0-9]{64}", checksum) or digest(args.release) != checksum:
        parser.error("manifest SHA-256 does not match the release bytes")
    if manifest.get("bytes") != args.release.stat().st_size:
        parser.error("manifest byte size does not match the release")

    prefix = f"releases/{release_id}/{checksum}"
    atlas_key, manifest_key = f"{prefix}/atlas.json", f"{prefix}/manifest.json"
    try:
        upload_immutable(args.bucket, atlas_key, args.release, checksum, args.r2_mode)
        upload_immutable(args.bucket, manifest_key, manifest_path, digest(manifest_path), args.r2_mode)
    except (subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
        parser.error(f"R2 publication failed: {exc}")
    print(f"Published immutable release {release_id} ({checksum}) to {args.bucket}/{prefix}")

    if args.action == "promote":
        expected = None if args.expected_current == "none" else args.expected_current
        try:
            admin_post(args.worker_url, token, "/api/releases/promote",
                       {"release_id": release_id, "sha256": checksum,
                        "expected_current_release_id": expected,
                        "expected_current_sha256": args.expected_current_sha256})
        except (urllib.error.URLError, RuntimeError, ValueError) as exc:
            print(f"Promotion failed: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
