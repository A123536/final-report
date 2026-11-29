"""Build both MCU configurations and run host regressions without flashing hardware."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cube-plugins", type=Path,
                        default=Path("D:/CubeIDE/STM32CubeIDE_2.1.1/STM32CubeIDE/plugins"))
    parser.add_argument("--host-gcc", default="C:/mingw/bin/gcc.exe")
    args = parser.parse_args()
    env = os.environ.copy()
    bins = []
    for pattern in ("*externaltools.gnu-tools-for-stm32.*", "*externaltools.cmake.win32_*", "*externaltools.ninja.win32_*"):
        candidates = sorted(path for path in args.cube_plugins.glob(pattern) if (path / "tools/bin").is_dir())
        if candidates:
            bins.append(str(candidates[-1] / "tools/bin"))
    env["PATH"] = os.pathsep.join(bins + [env.get("PATH", "")])

    def tool(name):
        found = shutil.which(name, path=env["PATH"])
        if not found:
            raise RuntimeError(f"Missing {name}; supply --cube-plugins or configure PATH")
        return found

    log = []
    def run(command):
        result = subprocess.run([str(x) for x in command], cwd=ROOT, env=env,
                                capture_output=True, text=True, errors="replace")
        log.append({"command": [str(x) for x in command], "exit_code": result.returncode,
                    "stdout": result.stdout, "stderr": result.stderr})
        print(result.stdout, end="", flush=True)
        if result.stderr:
            print(result.stderr, end="", file=sys.stderr, flush=True)
        result.check_returncode()
        return result.stdout

    out = ROOT / "artifacts"
    out.mkdir(exist_ok=True)
    try:
        cmake, gcc = tool("cmake"), tool("arm-none-eabi-gcc")
        objcopy, size = tool("arm-none-eabi-objcopy"), tool("arm-none-eabi-size")
        version = run([gcc, "--version"]).splitlines()[0]
        builds = []
        for preset in ("Debug", "Release"):
            run([cmake, "--preset", preset])
            run([cmake, "--build", "--preset", preset])
            elf = ROOT / "build" / preset / "Final_project5.elf"
            destination = out / preset
            destination.mkdir(exist_ok=True)
            shutil.copy2(elf, destination / elf.name)
            run([objcopy, "-O", "binary", elf, destination / "Final_project5.bin"])
            run([objcopy, "-O", "ihex", elf, destination / "Final_project5.hex"])
            builds.append({"preset": preset, "size_output": run([size, elf]).strip()})
        run([sys.executable, "tools/verify_sources.py"])
        run([sys.executable, "tests/test_host_protocol.py"])
        host_gcc = str(Path(args.host_gcc).resolve()) if Path(args.host_gcc).exists() else tool(args.host_gcc)
        host_exe = ROOT / "build/test_robot_core.exe"
        run([host_gcc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-ICore/Inc",
             "Core/Src/robot_core.c", "Core/Src/robot_protocol.c", "tests/test_robot_core.c", "-lm", "-o", host_exe])
        run([host_exe])
        run([sys.executable, "tools/prototype_control.py", "status", "--dry-run"])
        digests = {}
        for path in sorted(ROOT.rglob("*")):
            relative = path.relative_to(ROOT)
            if not path.is_file() or any(part in ("build", "__pycache__", ".git", ".vscode") for part in relative.parts):
                continue
            if "artifacts" in relative.parts and path.suffix.lower() not in (".elf", ".bin", ".hex"):
                continue
            digests[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        report = {"status": "build_and_host_regression_passed", "utc": datetime.now(timezone.utc).isoformat(),
                  "compiler": version, "builds": builds, "host_protocol_tests": 3,
                  "strict_host_core_regression": "passed", "hardware_tested": False, "flashed": False,
                  "checks": log, "sha256": digests}
        (out / "build_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except Exception:
        (out / "build_failure.json").write_text(json.dumps({"checks": log}, indent=2) + "\n", encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
