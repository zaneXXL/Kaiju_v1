from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = PROJECT_ROOT / "vendor"


def _read_text(url: str) -> str:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read().decode("utf-8", errors="replace")


def _read_json(url: str) -> Any:
    return json.loads(_read_text(url))


def _version_key(text: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", text)
    return tuple(int(part) for part in parts)


def _download(url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "Kaiju-Phase3-SolverSetup/1.0"})
    partial_path = destination.with_suffix(destination.suffix + ".part")
    with urllib.request.urlopen(request, timeout=600) as response, partial_path.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
    partial_path.replace(destination)
    return destination


def _extract_zip(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        archive.extractall(destination)


def _find_first(root: Path, pattern: str) -> Path | None:
    matches = sorted(root.rglob(pattern))
    return matches[0] if matches else None


def _copy_tree_contents(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        target = destination / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def _resolve_runtime_root(executable: Path, extract_dir: Path) -> Path:
    relative_parts = executable.relative_to(extract_dir).parts
    if len(relative_parts) > 1:
        return extract_dir / relative_parts[0]
    return extract_dir


def _extract_wheel_into_target(package_name: str, target_dir: Path) -> None:
    with tempfile.TemporaryDirectory(prefix=f"{package_name}_wheel_") as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--no-deps",
                "--only-binary",
                ":all:",
                package_name,
                "--dest",
                str(temp_dir),
            ],
            check=True,
        )
        wheel_path = next(temp_dir.glob("*.whl"), None)
        if wheel_path is None:
            raise RuntimeError(f"Could not download a wheel for '{package_name}'.")
        _extract_zip(wheel_path, target_dir)


def _normalize_gmsh_layout(target_dir: Path) -> None:
    data_roots = sorted(target_dir.glob("gmsh-*.data"))
    for data_root in data_roots:
        staged_data = data_root / "data"
        if staged_data.exists():
            _copy_tree_contents(staged_data, target_dir)
        staged_scripts = data_root / "scripts"
        if staged_scripts.exists():
            bin_dir = target_dir / "bin"
            _copy_tree_contents(staged_scripts, bin_dir)


def _resolve_executable(root: Path, *patterns: str) -> Path:
    for pattern in patterns:
        match = _find_first(root, pattern)
        if match is not None:
            return match
    expected = ", ".join(patterns)
    raise RuntimeError(f"Could not locate an executable matching {expected} beneath '{root}'.")


def latest_calculix_asset() -> dict[str, str]:
    url = "https://api.github.com/repos/calculix/CalculiX-Windows/contents/releases"
    entries = _read_json(url)
    candidates: list[tuple[tuple[int, ...], dict[str, str]]] = []
    for entry in entries:
        name = str(entry.get("name", ""))
        if not name.lower().startswith("calculix-") or "ge-oss" in name.lower():
            continue
        candidates.append((_version_key(name), {"name": name, "url": str(entry["download_url"])}))
    if not candidates:
        raise RuntimeError("Could not resolve a CalculiX Windows release asset.")
    return sorted(candidates, key=lambda item: item[0])[-1][1]


def latest_su2_asset() -> dict[str, str]:
    url = "https://api.github.com/repos/su2code/SU2/releases/latest"
    release = _read_json(url)
    assets = release.get("assets", [])
    for preferred in ("win64-omp.zip", "win64-mpi.zip"):
        for asset in assets:
            name = str(asset.get("name", ""))
            if name.endswith(preferred):
                return {
                    "name": name,
                    "url": str(asset["browser_download_url"]),
                    "version": str(release.get("tag_name", "")),
                }
    raise RuntimeError("Could not resolve a Windows SU2 binary asset from the latest release.")


def latest_paraview_asset() -> dict[str, str]:
    root_listing = _read_text("https://www.paraview.org/files/")
    series = sorted(set(re.findall(r"v\d+\.\d+", root_listing)), key=_version_key)[-1]
    series_listing = _read_text(f"https://www.paraview.org/files/{series}/")
    matches = sorted(
        set(re.findall(r"ParaView-\d+\.\d+\.\d+-Windows-Python[^\"'>]*AMD64\.zip", series_listing)),
        key=_version_key,
    )
    if not matches:
        raise RuntimeError(f"Could not resolve a Windows ParaView Python package from {series}.")
    filename = matches[-1]
    return {
        "name": filename,
        "url": f"https://www.paraview.org/files/{series}/{filename}",
        "series": series,
    }


def install_gmsh(target_dir: Path) -> str:
    probe_args = [
        sys.executable,
        "-c",
        (
            "import sys; "
            f"sys.path.insert(0, r'{target_dir}'); "
            "import gmsh; "
            "print(gmsh.__version__)"
        ),
    ]
    target_dir.mkdir(parents=True, exist_ok=True)
    _normalize_gmsh_layout(target_dir)
    if (target_dir / "gmsh.py").exists():
        existing_probe = subprocess.run(
            probe_args,
            capture_output=True,
            text=True,
        )
        if existing_probe.returncode == 0:
            return existing_probe.stdout.strip()

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "gmsh",
            "--target",
            str(target_dir),
        ],
        check=True,
    )

    if not any(target_dir.glob("gmsh-*.dll")):
        _extract_wheel_into_target("gmsh", target_dir)
    _normalize_gmsh_layout(target_dir)

    probe = subprocess.run(
        probe_args,
        check=True,
        capture_output=True,
        text=True,
    )
    return probe.stdout.strip()


def _probe_executable(executable: Path, args: list[str]) -> str:
    result = subprocess.run(
        [str(executable), *args],
        capture_output=True,
        text=True,
        timeout=45,
        cwd=str(executable.parent),
    )
    output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    return output or f"exit_code={result.returncode}"


def _stage_calculix(vendor_dir: Path) -> dict[str, str]:
    existing_ccx = _find_first(vendor_dir, "ccx*.exe")
    if existing_ccx is not None:
        try:
            probe = _probe_executable(existing_ccx, ["-v"])
            final_path = vendor_dir / "ccx.exe"
            if existing_ccx.resolve() != final_path.resolve():
                shutil.copy2(existing_ccx, final_path)
            return {
                "asset_name": "existing",
                "asset_url": "",
                "executable": str(final_path),
                "probe": probe,
            }
        except Exception:
            pass

    asset = latest_calculix_asset()
    archive_path = vendor_dir / asset["name"]
    extract_dir = vendor_dir / "_extract"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    _download(asset["url"], archive_path)
    _extract_zip(archive_path, extract_dir)

    ccx_path = _resolve_executable(extract_dir, "ccx*.exe")
    runtime_root = _resolve_runtime_root(ccx_path, extract_dir)
    _copy_tree_contents(runtime_root, vendor_dir)

    staged_path = _resolve_executable(vendor_dir, "ccx*.exe")
    if staged_path.parent.resolve() != vendor_dir.resolve():
        _copy_tree_contents(staged_path.parent, vendor_dir)
        staged_path = _resolve_executable(vendor_dir, "ccx*.exe")
    final_path = vendor_dir / "ccx.exe"
    if staged_path.resolve() != final_path.resolve():
        shutil.copy2(staged_path, final_path)
    return {
        "asset_name": asset["name"],
        "asset_url": asset["url"],
        "executable": str(final_path),
        "probe": _probe_executable(final_path, ["-v"]),
    }


def _stage_su2(vendor_dir: Path) -> dict[str, str]:
    existing_su2 = _find_first(vendor_dir, "SU2_CFD.exe")
    if existing_su2 is not None:
        try:
            probe = _probe_executable(existing_su2, ["-h"])
            final_path = vendor_dir / "SU2_CFD.exe"
            if existing_su2.resolve() != final_path.resolve():
                shutil.copy2(existing_su2, final_path)
            return {
                "asset_name": "existing",
                "asset_url": "",
                "version": "",
                "executable": str(final_path),
                "probe": probe,
            }
        except Exception:
            pass

    asset = latest_su2_asset()
    archive_path = vendor_dir / asset["name"]
    extract_dir = vendor_dir / "_extract"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    _download(asset["url"], archive_path)
    _extract_zip(archive_path, extract_dir)

    exe_path = _find_first(extract_dir, "SU2_CFD.exe")
    if exe_path is None:
        nested_zip = _find_first(extract_dir, "*.zip")
        if nested_zip is not None:
            nested_extract_dir = extract_dir / nested_zip.stem
            if nested_extract_dir.exists():
                shutil.rmtree(nested_extract_dir)
            _extract_zip(nested_zip, nested_extract_dir)
            exe_path = _find_first(extract_dir, "SU2_CFD.exe")
    if exe_path is None:
        raise RuntimeError(f"SU2 download did not contain SU2_CFD.exe beneath '{extract_dir}'.")
    runtime_root = _resolve_runtime_root(exe_path, extract_dir)
    _copy_tree_contents(runtime_root, vendor_dir)

    staged_path = _resolve_executable(vendor_dir, "SU2_CFD.exe")
    if staged_path.parent.resolve() != vendor_dir.resolve():
        _copy_tree_contents(staged_path.parent, vendor_dir)
        staged_path = _resolve_executable(vendor_dir, "SU2_CFD.exe")
    final_path = vendor_dir / "SU2_CFD.exe"
    if staged_path.resolve() != final_path.resolve():
        shutil.copy2(staged_path, final_path)
    return {
        "asset_name": asset["name"],
        "asset_url": asset["url"],
        "version": asset.get("version", ""),
        "executable": str(final_path),
        "probe": _probe_executable(final_path, ["-h"]),
    }


def _stage_paraview(vendor_dir: Path) -> dict[str, str]:
    existing_pvpython = _find_first(vendor_dir, "pvpython.exe")
    if existing_pvpython is not None:
        try:
            probe = _probe_executable(existing_pvpython, ["--version"])
            final_path = vendor_dir / "pvpython.exe"
            if existing_pvpython.resolve() != final_path.resolve():
                shutil.copy2(existing_pvpython, final_path)
            return {
                "asset_name": "existing",
                "asset_url": "",
                "series": "",
                "executable": str(final_path),
                "probe": probe,
            }
        except Exception:
            pass

    asset = latest_paraview_asset()
    archive_path = vendor_dir / asset["name"]
    extract_dir = vendor_dir / "_extract"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    _download(asset["url"], archive_path)
    _extract_zip(archive_path, extract_dir)

    exe_path = _resolve_executable(extract_dir, "pvpython.exe")
    runtime_root = _resolve_runtime_root(exe_path, extract_dir)
    _copy_tree_contents(runtime_root, vendor_dir)

    staged_path = _resolve_executable(vendor_dir, "pvpython.exe")
    if staged_path.parent.resolve() != vendor_dir.resolve():
        _copy_tree_contents(staged_path.parent, vendor_dir)
        staged_path = _resolve_executable(vendor_dir, "pvpython.exe")
    final_path = vendor_dir / "pvpython.exe"
    if staged_path.resolve() != final_path.resolve():
        shutil.copy2(staged_path, final_path)
    return {
        "asset_name": asset["name"],
        "asset_url": asset["url"],
        "series": asset.get("series", ""),
        "executable": str(final_path),
        "probe": _probe_executable(final_path, ["--version"]),
    }


def setup_all(force: bool = False) -> dict[str, Any]:
    manifest: dict[str, Any] = {"project_root": str(PROJECT_ROOT), "vendor_dir": str(VENDOR_DIR)}
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)

    gmsh_dir = VENDOR_DIR / "gmsh"
    if force and gmsh_dir.exists():
        shutil.rmtree(gmsh_dir)
    manifest["gmsh"] = {
        "target_dir": str(gmsh_dir),
        "version": install_gmsh(gmsh_dir),
    }

    calculix_dir = VENDOR_DIR / "calculix"
    if force and calculix_dir.exists():
        shutil.rmtree(calculix_dir)
    calculix_dir.mkdir(parents=True, exist_ok=True)
    manifest["calculix"] = _stage_calculix(calculix_dir)

    su2_dir = VENDOR_DIR / "su2"
    if force and su2_dir.exists():
        shutil.rmtree(su2_dir)
    su2_dir.mkdir(parents=True, exist_ok=True)
    manifest["su2"] = _stage_su2(su2_dir)

    paraview_dir = VENDOR_DIR / "paraview"
    if force and paraview_dir.exists():
        shutil.rmtree(paraview_dir)
    paraview_dir.mkdir(parents=True, exist_ok=True)
    manifest["paraview"] = _stage_paraview(paraview_dir)

    manifest_path = VENDOR_DIR / "solver_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and verify vendored Phase 3 solver dependencies.")
    parser.add_argument("--force", action="store_true", help="Re-download and re-extract even if directories already exist.")
    args = parser.parse_args()

    manifest = setup_all(force=args.force)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
