"""Inventory Windows build prerequisites; never installs or launches a browser."""
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'servo'


def run(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=30)
        return {'exit_code': result.returncode, 'output': result.stdout + result.stderr}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {'exit_code': None, 'output': str(error)}


def main():
    sys.path.insert(0, str(SOURCE / 'python'))
    from servo.visual_studio import find_msvc_installations, find_vswhere
    required = tomllib.loads((SOURCE / 'rust-toolchain.toml').read_text())['toolchain']['channel']
    manifest = tomllib.loads((SOURCE / 'Cargo.toml').read_text())['workspace']['package']
    selected = os.environ.get('RUSTUP_TOOLCHAIN', 'stable-x86_64-pc-windows-msvc')
    toolchains = run(['rustup', 'toolchain', 'list'])
    installed = [line.split()[0] for line in toolchains['output'].splitlines() if line.strip()]
    rust = run(['rustc', '+' + selected, '-vV']) if selected in installed else {'exit_code': 1, 'output': 'Selected toolchain not installed; no installation attempted.'}
    targets = run(['rustup', 'target', 'list', '--installed', '--toolchain', selected]) if selected in installed else rust
    report = {
        'timestamp_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'tools_on_path': {name: shutil.which(name) for name in
                          ['rustup', 'rustc', 'cargo', 'uv', 'python', 'git', 'cl', 'link', 'clang-cl', 'cmake', 'ninja', 'winget']},
        'servo_version': manifest['version'], 'servo_msrv': manifest['rust-version'],
        'required_rust': required, 'selected_toolchain': selected,
        'installed_toolchains': toolchains, 'rust': rust, 'targets': targets,
        'cargo': run(['cargo', '+' + selected, '--version']) if selected in installed else rust,
        'source_files': {name: (SOURCE / name).is_file() for name in
                         ['Cargo.toml', 'Cargo.lock', 'ports/servoshell/Cargo.toml', 'mach', 'uv.lock']},
        'rust_version_host_target_match': rust['exit_code'] == 0 and targets['exit_code'] == 0
            and f'release: {required}\n' in rust['output']
            and 'host: x86_64-pc-windows-msvc\n' in rust['output']
            and 'x86_64-pc-windows-msvc' in targets['output'].splitlines(),
        'vswhere': find_vswhere(),
    }
    try:
        installations = find_msvc_installations()
        report['visual_studio'] = [vars(item) for item in installations]
    except Exception as error:
        installations = []
        report['visual_studio_error'] = str(error)
    report['vs_components'] = {}
    # Include incomplete installations: the normal component query excludes
    # them, making an installation in progress look like no installation.
    if report['vswhere']:
        inventory = run([report['vswhere'], '-all', '-products', '*', '-format', 'json', '-utf8'])
        try:
            report['visual_studio_setup'] = [
                {key: item.get(key) for key in
                 ['installationPath', 'installationVersion', 'isComplete',
                  'isLaunchable', 'isRebootRequired']}
                for item in json.loads(inventory['output'])
            ]
            incomplete = [item for item in report['visual_studio_setup']
                          if item.get('isComplete') is False]
            if not installations and incomplete:
                report['visual_studio_error'] = (
                    'Visual Studio setup is incomplete at '
                    + ', '.join(str(item['installationPath']) for item in incomplete)
                    + '. Finish Visual Studio Installer before building; '
                    'environment variables cannot complete an unfinished installation.'
                )
        except (ValueError, TypeError):
            report['visual_studio_setup_query'] = inventory
    components = json.loads((ROOT / 'windows-build.vsconfig').read_text())['components']
    if report['vswhere']:
        for component in components:
            report['vs_components'][component] = run([report['vswhere'], '-products', '*', '-requires', component, '-property', 'installationPath'])
    else:
        report['vs_components'] = {component: 'Not detected: vswhere and supported Visual Studio installations absent' if not installations else 'Unknown: vswhere unavailable' for component in components}
    sdk_roots = {Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Windows Kits/10'}
    if sys.platform == 'win32':
        import winreg
        report['sdk_registry'] = {}
        for key, value in [(r'SOFTWARE\Microsoft\Windows Kits\Installed Roots', 'KitsRoot10'),
                           (r'SOFTWARE\WOW6432Node\Microsoft\Microsoft SDKs\Windows\v10.0', 'InstallationFolder')]:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
                    path = winreg.QueryValueEx(handle, value)[0]
                    report['sdk_registry'][key] = path
                    sdk_roots.add(Path(path))
            except OSError as error:
                report['sdk_registry'][key] = str(error)
    report['sdk_files'] = {str(root): {pattern: [str(path) for path in root.glob(pattern)] for pattern in
        ['Include/*/um/Windows.h', 'Include/*/ucrt/stdio.h', 'Lib/*/um/x64/kernel32.lib',
         'Lib/*/ucrt/x64/ucrt.lib', 'bin/*/x64/rc.exe']} for root in sdk_roots}
    report['msvc_files'] = {item.installation_path: {pattern: [str(path) for path in Path(item.vc_install_path).glob(pattern)] for pattern in
        ['Tools/MSVC/*/bin/Hostx64/x64/cl.exe', 'Tools/MSVC/*/bin/Hostx64/x64/link.exe', 'Tools/MSVC/*/atlmfc/include/atlbase.h']} for item in installations}
    report['known_optional_tool_paths'] = {str(path): path.is_file() for path in
        [Path(os.environ.get('PROGRAMFILES', r'C:\Program Files')) / 'LLVM/bin/clang-cl.exe',
         Path(os.environ.get('PROGRAMFILES', r'C:\Program Files')) / 'CMake/bin/cmake.exe']}
    report['custom_executable_present'] = (SOURCE / 'target/release/servoshell.exe').is_file()
    local_llvm = ROOT / 'tools/llvm/bin'
    report['local_llvm'] = {
        tool: run([str(local_llvm / tool), '--version'])
        if (local_llvm / tool).is_file() else {'exit_code': None, 'output': 'Not installed locally'}
        for tool in ['clang-cl.exe', 'lld-link.exe']
    }
    report['note'] = 'Prerequisite inventory only; not compilation or runtime evidence.'
    destination = ROOT / 'build-logs/windows-toolchain-audit.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
