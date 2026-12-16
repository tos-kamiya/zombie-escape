# Windows Build (PyApp)

Notes for building a single-file Windows executable of **zombie-escape** with
[PyApp](https://ofek.dev/pyapp/latest/). The exe embeds a Python distribution
and the project wheel; on first launch it installs the wheel and its
dependencies into a per-user location and then runs the game.

This replaces the earlier PyInstaller one-folder build (see git history of this
file if you need it).

## Environment

- Windows 11 (x64 host; ARM64 exes are cross-built from the same machine)
- Tools (all available through `winget`):
  - `astral-sh.uv`
  - `Rustlang.Rustup` (stable `x86_64-pc-windows-msvc` toolchain)
  - `Microsoft.VisualStudio.2022.BuildTools` with the C++ workload
    (`Microsoft.VisualStudio.Workload.VCTools`)
- PyApp source, pinned to a release tag (verified with v0.31.0)

```bat
winget install --id astral-sh.uv -e
winget install --id Rustlang.Rustup -e
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

Open a new terminal afterwards so `uv` and `cargo` are on `PATH`.

## Build the wheel

From the repository root:

```bat
uv build --wheel
```

This produces `dist\zombie_escape-<version>-py3-none-any.whl` (assets and
locales are included by the hatchling config).

## Build the exe (x64)

Get PyApp next to the repository (outside it), then build with the
configuration passed through environment variables:

```bat
git clone --depth 1 --branch v0.31.0 https://github.com/ofek/pyapp
cd pyapp

set PYAPP_PROJECT_PATH=<project-dir>\dist\zombie_escape-<version>-py3-none-any.whl
set PYAPP_EXEC_SPEC=zombie_escape:main
set PYAPP_PYTHON_VERSION=3.13
set PYAPP_IS_GUI=1
set PYAPP_DISTRIBUTION_EMBED=1
cargo build --release

copy target\release\pyapp.exe zombie-escape-x64.exe
```

| Variable | Value | Purpose |
| --- | --- | --- |
| `PYAPP_PROJECT_PATH` | wheel path (absolute) | Embed the project wheel |
| `PYAPP_EXEC_SPEC` | `zombie_escape:main` | Function called on launch |
| `PYAPP_PYTHON_VERSION` | `3.13` | Embedded Python version |
| `PYAPP_IS_GUI` | `1` | Run with `pythonw.exe`, no console window (stdout/stderr are discarded) |
| `PYAPP_DISTRIBUTION_EMBED` | `1` | Embed Python itself, so it is not downloaded on first launch |
| `PYAPP_SELF_COMMAND` | `none` (optional) | Disable `self remove` / `self update` etc. |
| `PYAPP_UV_ENABLED` | `1` (optional) | Use uv instead of pip for the first-launch install |

The first `cargo build` takes about 5 minutes (about 1 minute for later
rebuilds); the resulting exe is about 32 MB for 3.4.0.

## Build the exe (ARM64)

The ARM64 exe is cross-built on the x64 machine. Extra requirements:

```bat
rustup target add aarch64-pc-windows-msvc
"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\setup.exe" modify --installPath "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools" --add Microsoft.VisualStudio.Component.VC.Tools.ARM64 --add Microsoft.VisualStudio.Component.VC.Llvm.Clang --quiet --norestart
```

Clang is required because PyApp's TLS dependency `ring` does not build for
ARM64 Windows without it. With the same environment variables as above:

```bat
set PATH=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Tools\Llvm\x64\bin;%PATH%
cargo build --release --target aarch64-pc-windows-msvc

copy target\aarch64-pc-windows-msvc\release\pyapp.exe zombie-escape-arm64.exe
```

PyApp picks the embedded Python for the target CPU (aarch64-pc-windows-msvc).
numpy, pillow and miniaudio publish `win_arm64` wheels; the other
dependencies are pure Python. The ARM64 exe is about 31 MB for 3.4.0.

## Check

Double-click the exe (or run it from a terminal). On first launch:

- Network access is required: numpy, pillow, pyglet, miniaudio, etc. are
  fetched from PyPI. This took about 40–70 s in testing; later launches start
  in about 2 s.
- Files are installed under `%LOCALAPPDATA%\pyapp\` (`data\zombie-escape\`
  about 93 MB as of 3.3.2, `cache\` about 81 MB). Each version gets its own
  folder under `data\zombie-escape\<id>\`; old versions are not removed
  automatically.
- `zombie-escape-x64.exe self remove` (or `zombie-escape-arm64.exe self
  remove`) deletes the installation.

The game needs OpenGL 2.0 or later. On machines with only the Windows software
OpenGL (`GDI Generic`, OpenGL 1.1, e.g. some VMs) the window is never shown.

## Debugging

`PYAPP_IS_GUI=1` discards stderr, so a crash on launch is silent. To see the
traceback, run the installed interpreter directly:

```bat
%LOCALAPPDATA%\pyapp\data\zombie-escape\<id>\<version>\Scripts\python.exe -c "import zombie_escape; zombie_escape.main()"
```

Alternatively rebuild without `PYAPP_IS_GUI`.

## Notes

- Unsigned exes may trigger SmartScreen or antivirus warnings.
- PyApp cannot set the exe icon or version resource; try `rcedit` after the
  build if needed.
- Fully offline distribution is possible with `PYAPP_DISTRIBUTION_PATH` (a
  Python archive with dependencies preinstalled) and `PYAPP_SKIP_INSTALL=1`,
  but is not set up yet.
