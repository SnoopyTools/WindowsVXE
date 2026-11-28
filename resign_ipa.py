"""Sign an unsigned iOS .app that contains extensions, for ad hoc distribution.

Used by the signed GitHub workflow when extra provisioning profiles are
supplied. Every nested bundle is signed inside-out: frameworks and dylibs with
the distribution identity, each .appex / nested .app with the provisioning
profile whose explicit bundle identifier matches its Info.plist, then the main
app. Entitlements come from each bundle's profile (get-task-allow forced off),
the approach standard re-signing tools use. Runs on macOS only.

    python3 resign_ipa.py --app Build.app --identity "Apple Distribution" \
        --out App.ipa profiles/*.mobileprovision
"""
import argparse
import datetime
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BUNDLE_SUFFIXES = ('.app', '.appex', '.framework', '.xpc', '.bundle')
PROFILED = ('.app', '.appex')


class SigningError(Exception):
    pass


def decode_profile(path, runner=subprocess.run):
    """Decode a .mobileprovision (CMS-signed plist) with macOS `security`."""
    out = runner(['security', 'cms', '-D', '-i', str(path)], check=True, capture_output=True).stdout
    return plistlib.loads(out)


def profile_bundle_id(profile):
    team = profile['TeamIdentifier'][0]
    app_id = profile['Entitlements']['application-identifier']
    if not app_id.startswith(team + '.'):
        raise SigningError(f'Profile {profile.get("Name")!r}: application identifier does not match its team')
    bundle = app_id[len(team) + 1:]
    if '*' in bundle:
        raise SigningError(f'Profile {profile.get("Name")!r} is a wildcard profile; use explicit App IDs')
    return bundle


def check_profile(profile, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    exp = profile['ExpirationDate']
    if getattr(exp, 'tzinfo', None) is not None:
        exp = exp.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    if exp <= now:
        raise SigningError(f'Profile {profile.get("Name")!r} has expired')
    if not profile.get('ProvisionedDevices') or profile.get('ProvisionsAllDevices') or \
            profile['Entitlements'].get('get-task-allow'):
        raise SigningError(f'Profile {profile.get("Name")!r} is not an ad hoc distribution profile')


def nested_code(app):
    """Everything that needs a signature, deepest first, main app last."""
    app = Path(app)
    found = []
    for p in app.rglob('*'):
        if p.is_symlink():
            continue
        if p.is_dir() and p.suffix in BUNDLE_SUFFIXES:
            found.append(p)
        elif p.is_file() and p.suffix == '.dylib' and not any(part.endswith('.framework') for part in p.relative_to(app).parts[:-1]):
            found.append(p)
    found.sort(key=lambda p: (-len(p.relative_to(app).parts), str(p)))
    return found + [app]


def plan(app, profiles):
    """Return ordered signing steps. profiles: list of (path, decoded dict)."""
    by_id = {}
    for path, prof in profiles:
        bid = profile_bundle_id(prof)
        if bid in by_id:
            raise SigningError(f'Two profiles for {bid}')
        by_id[bid] = (path, prof)
    teams = {prof['TeamIdentifier'][0] for _, prof in profiles}
    if len(teams) > 1:
        raise SigningError('Profiles belong to different teams: ' + ', '.join(sorted(teams)))
    steps, missing = [], []
    for code in nested_code(app):
        if code.suffix in PROFILED:
            info = plistlib.loads((code / 'Info.plist').read_bytes())
            bid = info.get('CFBundleIdentifier', '')
            if bid not in by_id:
                missing.append(f'{code.name} ({bid})')
                continue
            path, prof = by_id[bid]
            ents = dict(prof['Entitlements'])
            ents['get-task-allow'] = False
            steps.append({'path': code, 'bundle_id': bid, 'profile': path, 'entitlements': ents})
        else:
            steps.append({'path': code, 'bundle_id': None, 'profile': None, 'entitlements': None})
    if missing:
        raise SigningError('No provisioning profile for: ' + ', '.join(missing))
    return steps


def sign(app, profile_paths, identity, out_ipa, runner=subprocess.run, decoder=decode_profile):
    app = Path(app)
    profiles = []
    for p in profile_paths:
        prof = decoder(p) if decoder is not decode_profile else decode_profile(p, runner)
        check_profile(prof)
        profiles.append((Path(p), prof))
    steps = plan(app, profiles)
    with tempfile.TemporaryDirectory() as tmp:
        for i, st in enumerate(steps):
            cmd = ['codesign', '--force', '--sign', identity, '--timestamp=none']
            if st['profile'] is not None:
                shutil.copyfile(st['profile'], st['path'] / 'embedded.mobileprovision')
                ent = Path(tmp) / f'ent{i}.plist'
                ent.write_bytes(plistlib.dumps(st['entitlements']))
                cmd += ['--entitlements', str(ent), '--generate-entitlement-der']
            runner(cmd + [str(st['path'])], check=True)
        runner(['codesign', '--verify', '--deep', '--strict', '--verbose=2', str(app)], check=True)
        stage = Path(tmp) / 'stage'
        (stage / 'Payload').mkdir(parents=True)
        runner(['ditto', str(app), str(stage / 'Payload' / app.name)], check=True)
        Path(out_ipa).parent.mkdir(parents=True, exist_ok=True)
        runner(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', 'Payload', str(Path(out_ipa).resolve())],
               check=True, cwd=str(stage))
    return steps


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--app', required=True)
    ap.add_argument('--identity', default='Apple Distribution')
    ap.add_argument('--out', required=True)
    ap.add_argument('profiles', nargs='+')
    a = ap.parse_args(argv)
    try:
        steps = sign(a.app, a.profiles, a.identity, a.out)
    except (SigningError, subprocess.CalledProcessError, KeyError, ValueError) as exc:
        print('Signing failed:', exc, file=sys.stderr)
        return 1
    for st in steps:
        print('signed', st['path'].name, st['bundle_id'] or '')
    return 0


if __name__ == '__main__':
    sys.exit(main())
