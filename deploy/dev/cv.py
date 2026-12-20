"""Deployment profile for nongthinh.click; legacy dev state is never opened."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse

import dev
import cv_telemetry

PROJECT = 'nongthinh-cv'
DOMAIN = 'nongthinh.click'
ORIGIN = 'https://' + DOMAIN
REALM = 'Nông thịnh'
ENCODED_REALM = urllib.parse.quote(REALM, safe='')
KEYCLOAK = 'https://auth.vexb.click'
ISSUER = KEYCLOAK + '/realms/' + ENCODED_REALM
CLIENT = 'nongthinh-cv-web'
STATE = Path(os.environ.get('NT_CV_STATE_DIR', str(Path.home() / '.local/state/nongthinh-cv')))
MARKER = '# Managed by nongthinh CV deployment\n'
SITE = '/etc/nginx/sites-available/nongthinh-cv'
LINK = '/etc/nginx/sites-enabled/nongthinh-cv'
WEBROOT = '/var/www/nongthinh-cv'


@contextlib.contextmanager
def workspace():
    if not STATE.is_absolute() or STATE.is_relative_to(dev.ROOT):
        raise RuntimeError('CV state must be an absolute path outside the repository')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    STATE.chmod(0o700)
    previous = dev.LOCAL
    dev.LOCAL = STATE
    try:
        with (STATE / 'lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
    finally:
        dev.LOCAL = previous


def state_config():
    existed = (STATE / 'state.json').exists()
    state = dev.load_state()
    if not existed:
        state['owner'] = secrets.token_hex(16)
        state['settings'] = {
            **dev.DEFAULTS, 'origin': ORIGIN, 'realm': ENCODED_REALM,
            'keycloak_url': KEYCLOAK, 'database_prefix': 'ntdev_cv_',
        }
        dev.save(STATE / 'state.json', state)
    if not state.get('owner') or state['settings'].get('database_prefix') != 'ntdev_cv_':
        raise RuntimeError('CV state identity mismatch')
    cfg = state['settings'].copy()
    if cfg['origin'] != ORIGIN or cfg['keycloak_url'] != KEYCLOAK or cfg['realm'] != ENCODED_REALM:
        raise RuntimeError('Unexpected CV identity settings')
    if cfg['bind'] != '127.0.0.1':
        raise RuntimeError('CV ports must bind loopback')
    return state, cfg


def image(name):
    commit = dev.run(['git', 'rev-parse', '--short=12', 'HEAD']).strip()
    return f'nongthinh-cv/{name}:{commit}-{dev.source_fingerprint(name)[:12]}'


def compose_config(cfg, state):
    result = dev.compose_config(cfg, state, '')
    result['name'] = PROJECT
    for name, svc in result['services'].items():
        svc['labels'] = {'nongthinh.owner': state['owner']}
        svc.setdefault('logging', {'driver': 'json-file', 'options': {'max-size': '5m', 'max-file': '2'}})
        if 'build' in svc:
            svc['image'] = image(name)
        for key in ('REDIS_HOST', 'REDIS_PASSWORD', 'SPRING_DATA_REDIS_DATABASE'):
            if key in svc.get('environment', {}):
                svc['environment'][key] = {'REDIS_HOST': 'redis', 'REDIS_PASSWORD': '',
                                           'SPRING_DATA_REDIS_DATABASE': '0'}[key]
    result['services']['auth-service']['environment']['KEYCLOAK_CLIENT_ID'] = CLIENT
    result['services']['auth-service']['environment']['NONGTHINH_OIDC_ENCODED'] = 'true'
    for name, svc in result['services'].items():
        env = svc.get('environment', {})
        if env.get('KEYCLOAK_ISSUER_URI') == ISSUER:
            # JVM startup includes native memory outside the heap.
            minimum_mib = 576 if name == 'brand-service' else (448 if name == 'auth-service' else 384)
            svc['mem_limit'] = f"{max(minimum_mib, int(svc['mem_limit'].removesuffix('m')))}m"
            env['SPRING_SECURITY_OAUTH2_RESOURCESERVER_JWT_JWKSETURI'] = (
                ISSUER + '/protocol/openid-connect/certs'
            )
    result['services']['redis'] = {
        'image': 'redis:7-alpine', 'mem_limit': '128m', 'restart': 'unless-stopped',
        'command': ['redis-server', '--appendonly', 'yes', '--maxmemory', '80mb', '--maxmemory-policy', 'noeviction'],
        'volumes': ['redis:/data'], 'labels': {'nongthinh.owner': state['owner']},
        'logging': {'driver': 'json-file', 'options': {'max-size': '5m', 'max-file': '2'}},
        'healthcheck': {'test': ['CMD', 'redis-cli', 'ping'], 'interval': '5s', 'timeout': '3s', 'retries': 12},
    }
    result['services']['frontend']['volumes'] = [
        str(dev.ROOT / 'deploy/dev/nginx-cv.conf') + ':/etc/nginx/conf.d/default.conf:ro']
    result['volumes'] = {v: {'labels': {'nongthinh.owner': state['owner']}}
                         for v in ['files', 'kafka', 'mail', 'redis']}
    result['networks'] = {'default': {'labels': {'nongthinh.owner': state['owner']}}}
    configured = cv_telemetry.enable(result, STATE)
    if configured is not result:
        for instrumented in ("api-gateway", "post-service"):
            configured["services"][instrumented]["mem_limit"] = "576m"
    return configured


def guard_resources(state):
    for kind in ['container', 'volume', 'network']:
        ids = dev.run(['docker', kind, 'ls', '-q', '--filter', 'label=com.docker.compose.project=' + PROJECT]).split()
        if not ids:
            continue
        objects = json.loads(dev.run(['docker', kind, 'inspect', *ids]))
        for item in objects:
            labels = item.get('Labels', {}) if kind != 'container' else item['Config'].get('Labels', {})
            if labels.get('nongthinh.owner') != state['owner']:
                raise RuntimeError('Existing CV resource does not match private state: ' + kind)
    for volume in ['files', 'kafka', 'mail', 'redis']:
        found = subprocess.run(['docker', 'volume', 'inspect', PROJECT + '_' + volume], text=True, capture_output=True)
        if found.returncode == 0 and json.loads(found.stdout)[0].get('Labels', {}).get('nongthinh.owner') != state['owner']:
            raise RuntimeError('Refusing to adopt existing CV volume')


def pg_env(cfg):
    pg = dev.inspect(cfg['postgres_container'])
    if not pg['State']['Running']:
        raise RuntimeError('Shared PostgreSQL is not running')
    return dict(v.split('=', 1) for v in pg['Config']['Env'])


def sql(cfg, text):
    env = pg_env(cfg)
    return dev.run(['docker', 'exec', '-i', cfg['postgres_container'], 'psql', '-X', '-U',
                    env.get('POSTGRES_USER', 'postgres'), '-d', 'postgres', '-At', '-v', 'ON_ERROR_STOP=1'], stdin=text)


def preflight(cfg, state):
    guard_resources(state)
    free = shutil.disk_usage(dev.ROOT).free / 1024**3
    connections = sql(cfg, "SELECT current_setting('max_connections')::int - count(*) FROM pg_stat_activity;").strip()
    if int(connections) < 16:
        raise RuntimeError('Fewer than 16 free PostgreSQL connections; defer application startup')
    if free < 8:
        raise RuntimeError('Less than 8 GiB disk headroom; defer builds')
    running = dev.run(['docker', 'ps', '-q', '--filter', 'label=com.docker.compose.project=' + PROJECT]).strip()
    if not running:
        for port in [cfg['port'], cfg['mail_port']]:
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', port))
    discovery = dev.http(KEYCLOAK + '/realms/Bearai/.well-known/openid-configuration')
    if discovery['issuer'] != KEYCLOAK + '/realms/Bearai':
        raise RuntimeError('BearAI identity baseline failed')
    print(f'PREFLIGHT_OK disk={free:.1f}GiB free_pg_connections={connections}', flush=True)


def backup(cfg):
    folder = STATE / 'backups' / time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    folder.mkdir(parents=True, mode=0o700)
    env = pg_env(cfg)
    user = env.get('POSTGRES_USER', 'postgres')
    names = sql(cfg, 'SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname;').splitlines()
    for name in names:
        path = folder / (name + '.dump')
        with path.open('wb') as out:
            path.chmod(0o600)
            result = subprocess.run(['docker', 'exec', cfg['postgres_container'], 'pg_dump', '-U', user,
                                     '-Fc', '-d', name], stdout=out, stderr=subprocess.PIPE)
        if result.returncode:
            raise RuntimeError('PostgreSQL backup failed; details suppressed')
        with path.open('rb') as stream:
            checked = subprocess.run(['docker', 'exec', '-i', cfg['postgres_container'], 'pg_restore', '--list'],
                                     stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if checked.returncode:
            raise RuntimeError('Backup archive validation failed')
    with (folder / 'nginx.tar').open('wb') as stream:
        result = subprocess.run(['sudo', '-n', 'tar', '-C', '/etc', '-cf', '-', 'nginx'], stdout=stream,
                                stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError('Nginx backup failed')
    dev.save(folder / 'baseline.json', {
        'commit': dev.run(['git', 'rev-parse', 'HEAD']).strip(),
        'containers': dev.run(['docker', 'ps', '--format', '{{.Names}}\t{{.Image}}\t{{.Ports}}']).splitlines(),
        'volumes': dev.run(['docker', 'volume', 'ls', '--format', '{{.Name}}']).splitlines(),
        'dns_a': subprocess.run(['dig', '+short', 'A', DOMAIN], capture_output=True, text=True).stdout.splitlines(),
        'dns_aaaa': subprocess.run(['dig', '+short', 'AAAA', DOMAIN], capture_output=True, text=True).stdout.splitlines(),
        'backup_validation': 'pg_restore --list; full restore not yet tested',
    })
    dev.save(STATE / 'backup.json', {'path': str(folder)})
    print('BACKUP_ARCHIVES_OK: ' + str(folder), flush=True)


def provision_databases(cfg, state):
    if not (STATE / 'backup.json').exists():
        raise RuntimeError('Run CV backup before database provisioning')
    # Reuse legacy SQL generation with a state-specific ownership marker.
    original = dev.run
    marker = PROJECT + ':' + state['owner']
    def marked_run(args, **kwargs):
        if 'stdin' in kwargs and 'CREATE DATABASE' in kwargs['stdin']:
            kwargs['stdin'] = kwargs['stdin'].replace("'nongthinh-dev'", "'" + marker + "'")
        return original(args, **kwargs)
    dev.run = marked_run
    try:
        dev.provision_databases(cfg, state, pg_env(cfg))
    finally:
        dev.run = original


def verify_backup(cfg):
    folder = Path(json.loads((STATE / 'backup.json').read_text())['path'])
    user = pg_env(cfg).get('POSTGRES_USER', 'postgres')
    checked = []
    for archive in sorted(folder.glob('*.dump')):
        name = 'ntdev_cv_restorecheck_' + secrets.token_hex(6)
        sql(cfg, 'CREATE DATABASE ' + name + ';')
        try:
            with archive.open('rb') as stream, (STATE / 'restore-check.log').open('w') as log:
                result = subprocess.run(['docker', 'exec', '-i', cfg['postgres_container'], 'pg_restore',
                                         '-U', user, '-d', name, '--no-owner', '--no-privileges', '--exit-on-error'],
                                        stdin=stream, stdout=log, stderr=log)
            if result.returncode:
                raise RuntimeError('Backup restore failed; inspect private restore-check.log')
            checked.append(archive.name)
            print('RESTORE_OK: ' + archive.name, flush=True)
        finally:
            # Name was randomly generated and CREATE above must have succeeded first.
            sql(cfg, 'DROP DATABASE ' + name + ';')
    if not checked:
        raise RuntimeError('No backup archives found')
    dev.save(folder / 'restore-verification.json', {'archives': checked, 'verified_at': time.time()})


def provision_keycloak(cfg, state):
    token_file = Path(os.environ.get('NT_CV_ADMIN_TOKEN_FILE', str(STATE / 'bootstrap-token')))
    if token_file.stat().st_mode & 0o077:
        raise RuntimeError('Admin token file must have permissions 600')
    token = token_file.read_text().strip()
    path = KEYCLOAK + '/admin/realms/' + ENCODED_REALM
    realm = dev.http(path, token=token)
    clients = dev.http(path + '/clients?' + urllib.parse.urlencode({'clientId': CLIENT}), token=token)
    if clients and clients[0].get('attributes', {}).get('nongthinh.owner') != state['owner']:
        raise RuntimeError('Client already exists without matching state ownership')
    if not (STATE / 'realm-before.json').exists():
        dev.save(STATE / 'realm-before.json', realm)
        dev.save(STATE / 'realm-profile-before.json', dev.http(path + '/users/profile', token=token))
    # The existing empty Nông Thịnh realm still advertised a retired hostname.
    if realm.get('attributes', {}).get('frontendUrl') != KEYCLOAK:
        if dev.http(path + '/users/count', token=token) != 0:
            raise RuntimeError('Nonempty realm has a different frontendUrl; review before changing')
        realm.setdefault('attributes', {})['frontendUrl'] = KEYCLOAK
        dev.http(path, method='PUT', token=token, payload=realm)
    for role in dev.realm_roles():
        role_path = path + '/roles/' + urllib.parse.quote(role, safe='')
        if dev.http(role_path, token=token, allow_missing=True) is None:
            dev.http(path + '/roles', method='POST', token=token, payload={'name': role})
    profile = dev.http(path + '/users/profile', token=token)
    attributes = profile.setdefault('attributes', [])
    for name in ['nongthinh_id', 'managed-by']:
        current = next((a for a in attributes if a['name'] == name), None)
        if current and current.get('permissions', {}).get('edit') != ['admin']:
            raise RuntimeError('Existing application identity attribute is editable by users')
        if not current:
            attributes.append({'name': name, 'permissions': {'view': ['admin'], 'edit': ['admin']}})
    dev.http(path + '/users/profile', method='PUT', token=token, payload=profile)
    scopes = dev.http(path + '/client-scopes', token=token)
    client = {
        'clientId': CLIENT, 'protocol': 'openid-connect', 'publicClient': False,
        'secret': state['client_secret'], 'serviceAccountsEnabled': True, 'standardFlowEnabled': True,
        'directAccessGrantsEnabled': False, 'fullScopeAllowed': True,
        'redirectUris': [ORIGIN + '/auth/login/oauth2/code/keycloak'], 'webOrigins': [ORIGIN],
        'attributes': {'nongthinh.owner': state['owner']},
        'defaultClientScopes': [s['name'] for s in scopes if s['name'] in ['basic', 'profile', 'email', 'roles', 'kc-admin-api']],
        'protocolMappers': [{
            'name': 'nongthinh_id', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-usermodel-attribute-mapper',
            'config': {'user.attribute': 'nongthinh_id', 'claim.name': 'nongthinh_id', 'jsonType.label': 'String',
                       'access.token.claim': 'true', 'id.token.claim': 'true', 'userinfo.token.claim': 'true'},
        }],
    }
    dev.http(path + '/clients' + ('/' + clients[0]['id'] if clients else ''),
             method='PUT' if clients else 'POST', token=token, payload=client)
    cid = dev.http(path + '/clients?' + urllib.parse.urlencode({'clientId': CLIENT}), token=token)[0]['id']
    account = dev.http(path + '/clients/' + cid + '/service-account-user', token=token)
    management = dev.http(path + '/clients?clientId=realm-management', token=token)[0]['id']
    # Auth reads/creates users, links application IDs and assigns pre-created realm roles.
    roles = [dev.http(path + '/clients/' + management + '/roles/' + r, token=token)
             for r in ['manage-users', 'view-realm']]
    dev.http(path + '/users/' + account['id'] + '/role-mappings/clients/' + management,
             method='POST', token=token, payload=roles)
    if dev.http(ISSUER + '/.well-known/openid-configuration')['issuer'] != ISSUER:
        raise RuntimeError('Nông Thịnh issuer mismatch')
    state['keycloak_ready'] = True
    dev.save(STATE / 'state.json', state)
    token_file.unlink()
    print('KEYCLOAK_OK: existing Nông Thịnh realm; dedicated client; password grant disabled', flush=True)


def build(config, selected):
    for name in selected:
        svc = config['services'][name]
        if 'build' not in svc:
            raise RuntimeError('Choose an application service for build')
        exists = subprocess.run(['docker', 'image', 'inspect', svc['image']], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL).returncode == 0
        if exists:
            continue
        if shutil.disk_usage(dev.ROOT).free < 6 * 1024**3:
            raise RuntimeError('Disk headroom below 6 GiB; stopped before next build')
        print('BUILD: ' + name, flush=True)
        log = STATE / (name + '.build.log')
        context = Path(svc['build']['context'])
        ignore = context / 'Dockerfile.dockerignore'
        if ignore.exists():
            raise RuntimeError('Refusing to overwrite Dockerfile.dockerignore')
        try:
            original = context / '.dockerignore'
            ignore.write_text((original.read_text() if original.exists() else '') + '\n**/application-dev*\n')
            with log.open('w') as stream:
                log.chmod(0o600)
                result = subprocess.run(['docker', 'build', '-t', svc['image'], str(context)],
                                        stdout=stream, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError('Build failed; private log: ' + str(log))
            if image(name) != svc['image']:
                raise RuntimeError('Source changed during build')
        finally:
            ignore.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['render', 'preflight', 'backup', 'verify-backup', 'databases', 'keycloak',
                                         'infra', 'build', 'up', 'check', 'status', 'stop', 'logs'])
    parser.add_argument('services', nargs='*')
    args = parser.parse_args(argv)
    os.umask(0o077)
    with workspace():
        state, cfg = state_config()
        config = compose_config(cfg, state)
        if set(args.services) - config['services'].keys():
            parser.error('Unknown service')
        guard_resources(state)
        if args.action in ['status', 'logs', 'stop', 'check']:
            if not (STATE / 'compose.json').exists():
                raise RuntimeError('No CV runtime configuration; run render first')
            if args.action == 'check':
                dev.smoke(cfg)
            else:
                dev.dc({'status': 'ps', 'logs': 'logs', 'stop': 'stop'}[args.action],
                       *(['--tail', '100'] if args.action == 'logs' else []), *args.services, capture=False)
            return
        if args.action != 'render':
            preflight(cfg, state)
        if args.action == 'backup':
            backup(cfg)
        elif args.action == 'verify-backup':
            verify_backup(cfg)
        elif args.action == 'databases':
            provision_databases(cfg, state)
        elif args.action == 'keycloak':
            provision_keycloak(cfg, state)
        else:
            dev.save(STATE / 'compose.json', config)
            dev.dc('config', '--quiet')
            if args.action == 'infra':
                dev.dc('up', '-d', '--wait', '--wait-timeout', '240', 'redis', 'kafka', 'mailpit')
            elif args.action == 'build':
                build(config, args.services or [n for n, s in config['services'].items() if 'build' in s])
            elif args.action == 'up':
                if not state.get('keycloak_ready'):
                    raise RuntimeError('Provision Keycloak first; up never seeds accounts or grants bootstrap rights')
                build(config, [n for n, s in config['services'].items() if 'build' in s])
                dev.dc('up', '-d', '--wait', '--wait-timeout', '240', 'redis')
                dev.start()
                dev.smoke(cfg)
            print('CV_' + args.action.upper() + '_OK', flush=True)


def site_config(tls=False, live=False):
    if live and not tls:
        raise RuntimeError('Application proxy requires TLS')
    challenge = f'    location ^~ /.well-known/acme-challenge/ {{ root {WEBROOT}; }}\n'
    maintenance = '    location / { default_type text/plain; return 503 "Nong Thinh dang duoc nang cap.\\n"; }\n'
    http = f'server {{\n    listen 80;\n    server_name {DOMAIN};\n' + challenge
    if not tls:
        return MARKER + http + maintenance + '}\n'
    import publish
    return (MARKER + http + '    location / { return 301 https://$host$request_uri; }\n}\n' +
            f'server {{\n    listen 443 ssl;\n    server_name {DOMAIN};\n'
            f'    ssl_certificate /etc/letsencrypt/live/{DOMAIN}/fullchain.pem;\n'
            f'    ssl_certificate_key /etc/letsencrypt/live/{DOMAIN}/privkey.pem;\n'
            '    ssl_protocols TLSv1.2 TLSv1.3;\n' + (publish.proxy(4200) if live else maintenance) + '}\n')


def publish_main(argv=None):
    parser = argparse.ArgumentParser(description='CV Nginx: maintenance first, explicit TLS activation')
    parser.add_argument('action', choices=['maintenance', 'certificate', 'activate'])
    parser.add_argument('--account', default=os.environ.get('NT_CV_CERTBOT_ACCOUNT'),
                        help='Existing Certbot account ID when the host has multiple ACME accounts')
    args = parser.parse_args(argv)
    os.umask(0o077)
    import publish
    with workspace():
        state, cfg = state_config()
        guard_resources(state)
        publish.SITE, publish.LINK, publish.WEBROOT, publish.MARKER = SITE, LINK, WEBROOT, MARKER
        cert = subprocess.run(['sudo', '-n', 'test', '-s', f'/etc/letsencrypt/live/{DOMAIN}/fullchain.pem']).returncode == 0
        if args.action == 'activate':
            if not cert:
                raise RuntimeError('TLS certificate missing')
            dev.smoke(cfg)
            publish.install_site(site_config(tls=True, live=True))
        else:
            dev.run(['sudo', '-n', 'install', '-d', '-m', '755', WEBROOT])
            publish.install_site(site_config(tls=cert))
            if args.action == 'certificate':
                addresses = set(subprocess.check_output(['dig', '+short', 'A', DOMAIN], text=True).splitlines())
                if addresses != {'56.10.57.92'} or subprocess.check_output(['dig', '+short', 'AAAA', DOMAIN], text=True).strip():
                    raise RuntimeError('DNS must point only to the verified IPv4 address')
                dev.run(['sudo', '-n', 'certbot', 'certonly', '--webroot', '-w', WEBROOT, '-d', DOMAIN,
                         '--non-interactive', '--agree-tos', '--keep-until-expiring',
                         *(['--account', args.account] if args.account else [])], capture=False)
                publish.install_site(site_config(tls=True))
                hook = STATE / 'certificate-reload.sh'
                hook.write_text('#!/bin/sh\n' + MARKER +
                                f'if [ "$RENEWED_LINEAGE" = "/etc/letsencrypt/live/{DOMAIN}" ]; then\n'
                                '    nginx -t && systemctl reload nginx\nfi\n')
                dev.run(['sudo', '-n', 'install', '-m', '755', str(hook),
                         '/etc/letsencrypt/renewal-hooks/deploy/nongthinh-cv'])
        print('CV_PUBLISH_' + args.action.upper() + '_OK', flush=True)
