"""Byte-aware source editor helpers; never silently overwrite a stale buffer."""
from pathlib import Path


def normalized(raw):
    return raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


def replacement_bytes(original, text):
    # Preserve the file's existing newline convention, not the host OS's.
    # Mixed line endings are normalized to the most frequent convention.
    crlf = original.count(b'\r\n')
    lf = original.count(b'\n') - crlf
    cr = original.count(b'\r') - crlf
    sep = max(((lf, '\n'), (crlf, '\r\n'), (cr, '\r')), key=lambda x: x[0])[1]
    return text.replace('\n', sep).encode('utf-8')


def checked_bytes(path, root):
    path = Path(path).absolute()
    if path.resolve() != path or not path.is_relative_to(Path(root).resolve()) or not path.is_file():
        raise ValueError('Unsafe or missing working-copy file: ' + str(path))
    return path.read_bytes()


def save_buffer(path, root, original, text, writer):
    current = checked_bytes(path, root)
    if current != original:
        raise ValueError('File changed outside Studio. Reload source before editing or saving: ' + path.name)
    if normalized(original) == text:
        return original
    data = replacement_bytes(original, text)
    writer(path, data)
    return data
