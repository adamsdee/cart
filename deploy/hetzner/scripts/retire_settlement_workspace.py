"""Retire only Cart's settlement workspace on an already verified release."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

URLS = {
    'staging': 'https://adminbuybetter-odoo-develop-41214279.dev.odoo.com/odoo/provider-settlements',
    'production': 'https://adminbuybetter-odoo.odoo.com/odoo/provider-settlements',
}


def replacement_text(before, target):
    updates = {'CART_TITAN_SETTLEMENT_WORKSPACE_RETIRED': 'true',
               'CART_TITAN_SETTLEMENT_ODOO_URL': URLS[target]}
    seen = dict.fromkeys(updates, 0)
    lines = []
    for line in before.splitlines():
        key = line.split('=', 1)[0].strip()
        if key in updates:
            seen[key] += 1
            line = key + '=' + updates[key]
        lines.append(line)
    if any(count > 1 for count in seen.values()):
        raise ValueError('duplicate_settlement_settings')
    lines.extend(key + '=' + updates[key] for key, count in seen.items() if not count)
    return '\n'.join(lines) + '\n'


def configure(target, release_sha, apply=False):
    root = Path('/srv/cart-titan-staging' if target == 'staging' else '/srv/cart-titan') / 'deploy/hetzner'
    path = root / 'backend.env'
    compose = ['docker', 'compose', '--env-file', str(root / 'stack.env'), '-f', str(root / 'docker-compose.cart-titan.runtime.yml')]
    def run(args, source=None, env=None):
        result = subprocess.run(args, input=source, text=True, capture_output=True, timeout=180, env=env)
        if result.returncode:
            raise RuntimeError('configuration_command_failed_private_output_withheld')
        return result.stdout.strip()
    before_containers = json.loads(run(['docker', 'inspect', 'cart-titan-api']))
    assert len(before_containers) == 1
    api = before_containers[0]
    variables = dict(value.split('=', 1) for value in api['Config']['Env'] if '=' in value)
    if variables.get('CART_TITAN_BUILD_GIT_SHA') != release_sha:
        raise ValueError('deployed_release_mismatch')
    image = api['Config']['Image']
    probe = 'from app.config import get_settings; s=get_settings(); assert hasattr(s,"settlement_workspace_retired")'
    run(['docker', 'exec', 'cart-titan-api', 'python', '-c', probe])
    before = path.read_text()
    after = replacement_text(before, target)
    report = {'environment': target, 'apply': apply, 'release_sha': release_sha,
              'native_workspace': URLS[target], 'configuration_changed': False}
    if not apply:
        return report
    backup = path.with_name('backend.env.before-settlement-retirement-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    shutil.copy2(path, backup)
    os.chmod(backup, 0o600)
    runtime_env = {**os.environ, 'CART_TITAN_API_IMAGE': image,
                   **{key: value for key, value in variables.items() if key in {
                       'CART_TITAN_BUILD_GIT_SHA', 'CART_TITAN_BUILD_TIMESTAMP_UTC', 'CART_TITAN_API_CONTRACT_VERSION'}}}
    def restart():
        run(compose + ['up', '-d', '--no-deps', '--pull', 'never', 'cart-titan-api'], env=runtime_env)
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=root, delete=False) as handle:
            handle.write(after)
            temporary = Path(handle.name)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        restart()
        run(['docker', 'exec', 'cart-titan-api', 'python', '-c',
             'from app.config import get_settings; s=get_settings(); '
             'assert s.settlement_workspace_retired and s.settlement_odoo_url == ' + repr(URLS[target])])
        current = json.loads(run(['docker', 'inspect', 'cart-titan-api']))[0]
        assert current['Config']['Image'] == image
        run(['docker', 'exec', '-i', 'cart-titan-api', 'python', '-'], '''
import time
import urllib.request
deadline = time.monotonic() + 45
while True:
    try:
        with urllib.request.urlopen('http://127.0.0.1:8100/health', timeout=5) as response:
            assert response.status == 200
        break
    except Exception:
        if time.monotonic() >= deadline:
            raise
        time.sleep(1)
''')
    except Exception:
        shutil.copy2(backup, path)
        restart()
        raise RuntimeError('retirement_failed_original_configuration_restored') from None
    report['configuration_changed'] = before != after
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', choices=list(URLS), required=True)
    parser.add_argument('--release-sha', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(configure(args.target, args.release_sha, args.apply)))
    except Exception:
        raise SystemExit('Settlement retirement failed; private output withheld.') from None
