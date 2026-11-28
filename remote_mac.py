"""Remote Mac simulator session over OpenSSH. No credentials stored."""
import re, shlex, subprocess, shutil


def host_name(host):
    if not re.fullmatch(r'(?:[A-Za-z0-9_.-]+@)?[A-Za-z0-9][A-Za-z0-9_.-]*', host) or host.startswith('-'):
        raise ValueError('Use an SSH config alias or user@hostname (no options).')
    return host


def ssh_command(host, args):
    return ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', host_name(host), shlex.join(args)]


def run(host, args, timeout=120):
    return subprocess.run(ssh_command(host,args), capture_output=True, text=True, timeout=timeout, check=True)


def tunnel_command(host, port=15900):
    port=int(port)
    if not 1024 <= port <= 65535: raise ValueError('Local port must be 1024–65535')
    return ['ssh','-N','-o','BatchMode=yes','-o','ExitOnForwardFailure=yes','-o','ConnectTimeout=10','-L',f'127.0.0.1:{port}:127.0.0.1:5900',host_name(host)]


def launch_command(host, device, bundle):
    if not re.fullmatch(r'[0-9a-fA-F-]{36}',device): raise ValueError('Select a simulator UUID')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]+',bundle): raise ValueError('Enter a bundle identifier')
    return ssh_command(host,['xcrun','simctl','launch',device,bundle])


def build_command(host, project, scheme, device):
    if not project.startswith('/') or not project.endswith(('.xcodeproj','.xcworkspace')): raise ValueError('Enter absolute Mac project/workspace path')
    if not scheme.strip(): raise ValueError('Enter shared scheme')
    if not re.fullmatch(r'[0-9a-fA-F-]{36}',device): raise ValueError('Select a simulator UUID')
    flag='-workspace' if project.endswith('.xcworkspace') else '-project'
    return ssh_command(host,['xcodebuild',flag,project,'-scheme',scheme,'-configuration','Debug','-sdk','iphonesimulator','-destination','id='+device,'CODE_SIGNING_ALLOWED=NO','build'])
