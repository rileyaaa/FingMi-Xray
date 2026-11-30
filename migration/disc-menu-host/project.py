"""Fixed TV activity-side disc-menu request and gesture ownership."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FILES = {
    'port.json': '00b567da9852b9aa29e8b546d4437199eafbae35',
    'DiscMenuUiOwnership.java': '95e171c1e66fb709c4681be3631f5eac51374c91',
    'DiscMenuUiOwnershipContract.java': '38158b233f3ad65b14325e0908fb0b10c7e2d32c',
}

def require(ok, message):
    if not ok:
        raise RuntimeError('disc menu host: ' + message)

def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()

def fixed(path, expected):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path, 'path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == expected, 'identity ' + str(path))
    return raw

def preflight():
    for name, expected in FILES.items():
        fixed(HERE / name, expected)

def apply(root):
    preflight()
    plan = json.loads((HERE / 'port.json').read_text(encoding='utf-8'))
    root = Path(root).resolve(strict=True)
    activity = root / plan['path']
    require(activity.is_relative_to(root), 'outside host')
    content = fixed(activity, plan['base']).decode('utf-8')
    for edit in plan['edits']:
        before, after = edit[:2]
        count = edit[2] if len(edit) == 3 else 1
        require(content.count(before) == count, 'anchor drift')
        content = content.replace(before, after)
    raw = content.encode('utf-8')
    require(blob(raw) == plan['result'], 'projected source drift')
    helper = activity.with_name('DiscMenuUiOwnership.java')
    require(not helper.exists() and not helper.is_symlink(), 'helper collision')
    helper.write_bytes(fixed(HERE / helper.name, FILES[helper.name]))
    activity.write_bytes(raw)
    print('DISC_MENU_HOST_PROJECTED', plan['result'], flush=True)

def contract(java_home):
    preflight()
    java_home = Path(java_home)
    with tempfile.TemporaryDirectory(prefix='disc-menu-host-') as out:
        subprocess.run([str(java_home / 'bin/javac'), '--release', '17', '-Xlint:all',
                        '-Werror', '-d', out, str(HERE / 'DiscMenuUiOwnership.java'),
                        str(HERE / 'DiscMenuUiOwnershipContract.java')], check=True)
        result = subprocess.run([str(java_home / 'bin/java'), '-cp', out,
                                 'com.fongmi.android.tv.ui.activity.DiscMenuUiOwnershipContract'],
                                check=True, capture_output=True, text=True)
        require(result.stdout.strip() == 'DISC_MENU_HOST_OWNERSHIP_PASS 19', 'contract marker')
        print(result.stdout.strip(), flush=True)
