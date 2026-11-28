"""Remote simulator discovery and screenshot capture, without VNC credentials."""
import base64
import json
import struct
import uuid
from remote_mac import ssh_command

_CAPTURE = '''set -eu
file=$(mktemp -t vxs-screenshot)
trap 'rm -f "$file"' EXIT
xcrun simctl io "$1" screenshot --type=png "$file" >&2
base64 < "$file"
'''


def devices_command(host):
    return ssh_command(host, ['xcrun', 'simctl', 'list', 'devices', 'available', '-j'])


def parse_devices(raw):
    result = []
    for runtime, devices in json.loads(raw)['devices'].items():
        if not runtime.startswith('com.apple.CoreSimulator.SimRuntime.iOS-'):
            continue
        for item in devices:
            if item.get('isAvailable', True):
                result.append((str(uuid.UUID(item['udid'])), item['name'], runtime.rsplit('.', 1)[-1], item['state']))
    return result


def capture_command(host, device):
    return ssh_command(host, ['sh', '-c', _CAPTURE, 'vxs-capture', str(uuid.UUID(device))])


def decode_capture(raw):
    compact = ''.join(raw.split())
    if len(compact) > 32 * 1024 * 1024:
        raise ValueError('Screenshot exceeds size limit')
    png = base64.b64decode(compact, validate=True)
    if len(png) < 33 or png[:8] != b'\x89PNG\r\n\x1a\n' or png[8:16] != b'\x00\x00\x00\rIHDR':
        raise ValueError('Remote response is not a PNG screenshot')
    width, height = struct.unpack('>II', png[16:24])
    if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= 24_000_000):
        raise ValueError('Invalid screenshot dimensions')
    return compact, width, height
