"""Native simulator snapshots and idb input through authenticated OpenSSH.

No inbound server, VNC password, or arbitrary command text is accepted.
Coordinates are logical iOS points; screenshot scale must be confirmed by the user.
"""
import math
import re
import subprocess
import uuid
from dataclasses import dataclass
from remote_mac import host_name, ssh_command
from simulator_capture import capture_command, decode_capture


def strict(cmd):
    return [cmd[0], '-o', 'StrictHostKeyChecking=yes', *cmd[1:]]


@dataclass(frozen=True)
class Target:
    host: str
    device: str
    scale: int
    def __post_init__(self):
        host_name(self.host)
        object.__setattr__(self, 'device', str(uuid.UUID(self.device)))
        if type(self.scale) is not int or self.scale not in (1, 2, 3):
            raise ValueError('Select the confirmed simulator pixel scale (1x, 2x or 3x).')
    def command(self, *args):
        return strict(ssh_command(self.host, list(args)))
    def input(self, action, *args):
        if action in ('tap', 'swipe'):
            count = 2 if action == 'tap' else 4
            if len(args) != count or any(type(v) is not int or not 0 <= v < 8192 for v in args):
                raise ValueError('Invalid logical coordinates')
            values = [str(v) for v in args]
        elif action == 'text':
            if len(args) != 1 or not isinstance(args[0], str) or not args[0] or len(args[0]) > 512 or any(ord(c) < 32 or ord(c) == 127 for c in args[0]):
                raise ValueError('Enter up to 512 printable characters')
            values = [args[0]]
        else:
            raise ValueError('Unsupported simulator input')
        return self.command('idb', 'ui', action, '--udid', self.device, '--', *values)
    def capture(self):
        return strict(capture_command(self.host, self.device))


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    scale: int
    display_width: int
    display_height: int
    def __post_init__(self):
        if self.scale not in (1, 2, 3) or min(self.width, self.height, self.display_width, self.display_height) <= 0 or self.width % self.scale or self.height % self.scale:
            raise ValueError('Screenshot dimensions do not match the confirmed pixel scale')
    def point(self, x, y):
        if not math.isfinite(x) or not math.isfinite(y) or not 0 <= x < self.display_width or not 0 <= y < self.display_height:
            raise ValueError('Gesture must stay inside the displayed screenshot')
        return (int(x * (self.width // self.scale) / self.display_width), int(y * (self.height // self.scale) / self.display_height))
    def gesture(self, start, end):
        a, b = self.point(*start), self.point(*end)
        if math.dist(start, end) < 8:
            return ('tap', *a)
        return ('swipe', *a, *b)


def checked(command, run=subprocess.run, timeout=45, sensitive=False):
    try:
        p = run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('Remote command unavailable or timed out' if sensitive else str(exc)) from None
    if p.returncode:
        raise RuntimeError('Simulator text input failed; details withheld' if sensitive else (p.stderr or p.stdout or 'Remote command failed')[-3000:])
    return p.stdout


def refresh(target, gesture=None, run=subprocess.run):
    if gesture:
        checked(target.input(*gesture), run, sensitive=gesture[0]=='text')
    return decode_capture(checked(target.capture(), run))


# Separate, isolated remote derived data; no changes to existing project source
# are made by Studio. Xcode build scripts can still execute as the SSH user.
_DEPLOY = r'''set -eu
project=$1; scheme=$2; device=$3; bundle=$4
case "$project" in *.xcodeproj) flag=-project;; *.xcworkspace) flag=-workspace;; *) exit 2;; esac
cd "$(dirname "$project")"
work=$(mktemp -d -t vxs-build)
trap 'rm -rf "$work"' EXIT
xcodebuild "$flag" "$project" -scheme "$scheme" -configuration Debug -sdk iphonesimulator -destination "id=$device" -derivedDataPath "$work" CODE_SIGNING_ALLOWED=NO build >&2
products="$work/Build/Products/Debug-iphonesimulator"
selected=''
for app in "$products"/*.app; do
    [ -d "$app" ] || continue
    id=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Info.plist")
    if [ "$id" = "$bundle" ]; then
        [ -z "$selected" ] || { echo 'Multiple matching app products' >&2; exit 3; }
        selected=$app
    fi
done
[ -n "$selected" ] || { echo 'No matching app product; check bundle ID' >&2; exit 4; }
xcrun simctl install "$device" "$selected" >&2
xcrun simctl launch "$device" "$bundle"
'''


def deploy_command(target, project, scheme, bundle):
    if not project.startswith('/') or not project.endswith(('.xcodeproj', '.xcworkspace')) or not scheme.strip() or any(c in project+scheme for c in '\x00\r\n'):
        raise ValueError('Enter an absolute remote project/workspace and a shared scheme')
    if not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+', bundle):
        raise ValueError('Enter the exact app bundle identifier')
    return target.command('sh', '-c', _DEPLOY, 'vxs-deploy', project, scheme, target.device, bundle)


def snapshot_archive(root, project, scheme, destination):
    """Freeze selected working copy into regular-file-only tar; return inventory and digest."""
    import hashlib, tarfile
    from pathlib import Path, PurePosixPath
    from cloud_build import check_selection, reviewed_files
    relative=PurePosixPath(project)
    if relative.is_absolute() or '..' in relative.parts or '\\' in project or ':' in project or relative.as_posix()!=project:
        raise ValueError('Use a normalized relative project path with forward slashes')
    root=Path(root).resolve();check_selection(root,project,scheme)
    files,blocked=reviewed_files(root)
    total=0
    with tarfile.open(destination,'w:gz',dereference=True) as tar:
        for rel in files:
            p=root/rel
            if p.is_symlink() or not p.resolve().is_relative_to(root) or not p.is_file():raise ValueError('Unsafe snapshot file')
            with p.open('rb') as f:
                info=tar.gettarinfo(fileobj=f,arcname=rel.as_posix())
                if not info.isfile():raise ValueError('Only regular project files may be transferred')
                total+=info.size
                if total>250*1024*1024:raise ValueError('Remote snapshot exceeds 250 MiB')
                info.uid=info.gid=0;info.uname=info.gname='';info.mode &= 0o755
                tar.addfile(info,f)
    if not any(p.as_posix().startswith(project.rstrip('/')+'/') for p in files):raise ValueError('Selected Xcode container is empty or excluded')
    h=hashlib.sha256()
    with open(destination,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    digest=h.hexdigest()
    return [p.as_posix() for p in files],blocked,digest


_UPLOAD=r'''set -eu
umask 077
work=$(mktemp -d -t vxs-src.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
cat > "$work/snapshot.tar.gz"
actual=$(shasum -a 256 "$work/snapshot.tar.gz")
[ "${actual%% *}" = "$1" ] || { echo 'Snapshot digest mismatch' >&2; exit 5; }
mkdir "$work/project"
tar -xzf "$work/snapshot.tar.gz" -C "$work/project"
rm "$work/snapshot.tar.gz"
trap - EXIT
printf '%s\n' "$work/project"
'''


def upload_snapshot(target, archive, digest, run=subprocess.run):
    from pathlib import PurePosixPath
    if not re.fullmatch(r'[a-f0-9]{64}',digest):raise ValueError('Invalid snapshot digest')
    with open(archive,'rb') as f:
        p=run(target.command('sh','-c',_UPLOAD,'vxs-upload',digest),stdin=f,capture_output=True,timeout=300)
    if p.returncode:raise RuntimeError((p.stderr.decode('utf-8','replace') or 'Snapshot upload failed')[-3000:])
    remote=p.stdout.decode('utf-8','strict').strip();path=PurePosixPath(remote)
    if not path.is_absolute() or '..' in path.parts or '\n' in remote or path.name!='project' or not path.parent.name.startswith('vxs-src.'):
        raise RuntimeError('Unexpected remote snapshot location; inspect remote host manually')
    return remote
