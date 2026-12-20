#!/usr/bin/env python3
"""Isolated, repeatable local dev on existing BearAI PostgreSQL and Redis."""
import argparse
import base64
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local-dev'
CATALOG = json.loads((ROOT / 'deploy/batch/services.json').read_text())
SERVICES = [
    dict(name='auth-service', prefix='AUTH_SERVICE', port=9090, context='/auth', memory=256),
    dict(name='profile-service', prefix='PROFILE_SERVICE', port=9092, context='/profile', memory=256),
    *CATALOG,
]
MEMORY = dict(zip([s['name'] for s in SERVICES], [256, 256, 192, 256, 256, 384, 256, 320, 320, 768]))
DEFAULTS = {
    'postgres_container': 'bear-dev-postgres', 'redis_container': 'bear-dev-redis',
    'keycloak_url': 'https://auth.vexa.ap.vn', 'realm': 'nongthinh-dev',
    'origin': 'http://localhost:4200', 'bind': '127.0.0.1', 'port': 4200,
    'mail_port': 8026, 'database_prefix': 'ntdev_',
    'redis_dev_profile': '/home/ubuntu/projects/bearai/bear-backend/services/api-gateway/src/main/resources/application-dev.yaml',
}


def run(args, *, stdin=None, capture=True):
    result = subprocess.run(args, input=stdin, text=True, capture_output=capture, cwd=ROOT)
    if result.returncode:
        # Commands may contain database SQL, response bodies or credentials. Never echo them.
        raise RuntimeError(f'{args[0]} failed (exit {result.returncode}); inspect private logs if available')
    return result.stdout if capture else ''


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w') as stream:
        os.chmod(temporary, 0o600)
        json.dump(value, stream, indent=2)
        stream.write('\n')
    temporary.replace(path)


def load_state():
    path = LOCAL / 'state.json'
    if path.exists():
        return json.loads(path.read_text())
    state = {
        'settings': DEFAULTS.copy(), 'keys': {s['prefix'] + '_API_KEY': secrets.token_hex(32) for s in SERVICES},
        'db_passwords': {s['name']: secrets.token_hex(24) for s in SERVICES},
        'client_secret': secrets.token_hex(32), 'camunda_password': secrets.token_urlsafe(24),
        'cluster_id': base64.urlsafe_b64encode(uuid.uuid4().bytes).decode().rstrip('='),
    }
    save(path, state)
    return state


def config(state):
    cfg = {**DEFAULTS, **state['settings']}
    overrides = LOCAL / 'settings.json'
    if overrides.exists():
        cfg.update(json.loads(overrides.read_text()))
    if not re.fullmatch(r'ntdev_[a-z0-9_]*', cfg['database_prefix']):
        raise RuntimeError('database_prefix must begin with ntdev_ and contain only a-z, 0-9, underscore')
    if not re.fullmatch(r'nongthinh-dev(?:-[a-z0-9-]+)?', cfg['realm']):
        raise RuntimeError('Only nongthinh-dev or nongthinh-dev-* realms are supported')
    origin = urllib.parse.urlsplit(cfg['origin'])
    if origin.scheme not in ('http', 'https') or not origin.netloc or origin.path not in ('', '/'):
        raise RuntimeError('origin must be an http(s) origin without path')
    cfg['origin'] = cfg['origin'].rstrip('/')
    cfg['keycloak_url'] = cfg['keycloak_url'].rstrip('/')
    if not cfg['keycloak_url'].startswith('https://'):
        raise RuntimeError('Existing Keycloak must use HTTPS')
    return cfg


def inspect(name):
    return json.loads(run(['docker', 'inspect', name]))[0]


def existing_infra(cfg):
    pg, redis = inspect(cfg['postgres_container']), inspect(cfg['redis_container'])
    for name, container, port in [('PostgreSQL', pg, '5432/tcp'), ('Redis', redis, '6379/tcp')]:
        published = container['NetworkSettings']['Ports'].get(port) or []
        if not container['State']['Running'] or not any(p['HostIp'] in ('0.0.0.0', '::') for p in published):
            raise RuntimeError(f'{name} must already run with port {port} reachable from Docker host gateway')
    pg_env = dict(v.split('=', 1) for v in pg['Config']['Env'])
    redis_env = dict(v.split('=', 1) for v in redis['Config']['Env'])
    redis_password = os.environ.get('NTDEV_REDIS_PASSWORD', redis_env.get('REDIS_PASSWORD', ''))
    cmd = redis['Config'].get('Cmd') or []
    if '--requirepass' in cmd:
        redis_password = cmd[cmd.index('--requirepass') + 1]
    elif not redis_password:
        # BearAI mounts a redis.conf rather than exposing credentials in container env.
        for arg in cmd:
            if arg.startswith('/') and arg.endswith('.conf'):
                contents = run(['docker', 'exec', cfg['redis_container'], 'cat', arg])
                for line in contents.splitlines():
                    words = shlex.split(line, comments=True)
                    if len(words) == 2 and words[0] == 'requirepass':
                        redis_password = words[1]
                    if words[:2] == ['user', 'default']:
                        passwords = [word[1:] for word in words[2:] if word.startswith('>')]
                        if passwords:
                            redis_password = passwords[-1]
    if not redis_password and cfg.get('redis_dev_profile'):
        profile = Path(cfg['redis_dev_profile'])
        if profile.is_file():
            block = re.search(r'(?m)^( +)redis:\s*\n((?:\1 +[^\n]*\n?)+)', profile.read_text())
            match = re.search(r'(?m)^\s+password:\s*(.+)$', block[2]) if block else None
            if match:
                redis_password = match[1].strip().strip('\"\'')
                env_default = re.fullmatch(r'\$\{([^:}]+):([^}]*)\}', redis_password)
                if env_default:
                    redis_password = os.environ.get(env_default[1], env_default[2])
    # Verify authentication without putting the secret in command arguments or printing it.
    probe = subprocess.run(['docker', 'exec', '-i', cfg['redis_container'], 'sh', '-c',
                            'IFS= read -r REDISCLI_AUTH; export REDISCLI_AUTH; redis-cli --raw ping'],
                           input=redis_password + '\n', text=True, capture_output=True)
    if probe.returncode or probe.stdout.strip() != 'PONG':
        raise RuntimeError('Redis authentication failed; set NTDEV_REDIS_PASSWORD')
    return pg_env, redis_password


def db_name(cfg, service):
    return cfg['database_prefix'] + service['name'].removesuffix('-service').replace('-', '_')


def provision_databases(cfg, state, pg_env):
    # Identifiers are generated and validated, passwords are generated hex. SQL goes on stdin.
    statements = []
    for svc in SERVICES:
        name = db_name(cfg, svc)
        if not re.fullmatch(r'ntdev_[a-z0-9_]{1,45}', name):
            raise RuntimeError('Invalid generated database identifier')
        password = state['db_passwords'][svc['name']]
        if not re.fullmatch(r'[a-f0-9]{48}', password):
            raise RuntimeError('Invalid persisted database password')
        # Never take ownership of or change passwords on pre-existing foreign objects.
        statements.append(rf"""
SELECT EXISTS(SELECT FROM pg_roles WHERE rolname='{name}') AS role_exists,
       COALESCE((SELECT shobj_description(oid, 'pg_authid') FROM pg_roles WHERE rolname='{name}'), '') = 'nongthinh-dev' AS role_owned \gset
\if :role_exists
  \if :role_owned
  \else
    \quit 11
  \endif
\else
  CREATE ROLE {name} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE;
  COMMENT ON ROLE {name} IS 'nongthinh-dev';
\endif
SELECT EXISTS(SELECT FROM pg_database WHERE datname='{name}') AS db_exists,
       COALESCE((SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='{name}'), '') = '{name}' AS db_owned \gset
\if :db_exists
  \if :db_owned
  \else
    \quit 12
  \endif
\else
  CREATE DATABASE {name} OWNER {name};
  REVOKE ALL ON DATABASE {name} FROM PUBLIC;
\endif
""")
    run(['docker', 'exec', '-i', cfg['postgres_container'], 'psql', '-X', '-U',
         pg_env.get('POSTGRES_USER', 'postgres'), '-d', 'postgres', '-v', 'ON_ERROR_STOP=1'],
        stdin='\n'.join(statements))
    # Check every persisted password by TCP; never silently reset an existing role.
    for svc in SERVICES:
        name = db_name(cfg, svc)
        run(['docker', 'exec', '-i', cfg['postgres_container'], 'sh', '-c',
             'IFS= read -r PGPASSWORD; export PGPASSWORD; exec psql -X -h 127.0.0.1 -U "$1" -d "$1" -Atc "SELECT 1"',
             'sh', name], stdin=state['db_passwords'][svc['name']] + '\n')
    print('DATABASES_OK: 10 isolated ntdev_ databases; existing applications untouched', flush=True)


def http(url, *, method='GET', payload=None, token=None, form=None, allow_missing=False, allow_status=()):
    headers = {}
    data = None
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if payload is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(payload).encode()
    if form is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
        data = urllib.parse.urlencode(form).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=25) as response:
            body = response.read()
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        if allow_missing and exc.code == 404:
            return None
        if exc.code in allow_status:
            return {'_http_status': exc.code}
        raise RuntimeError(f'HTTP {exc.code} at {urllib.parse.urlsplit(url).path}; response suppressed') from None


def realm_roles():
    constants = ROOT / 'services/auth-service/src/main/java/com/nongthinh/auth_service/common/constant'
    roles = set()
    for file in ['RoleConstant.java', 'AdminGroupConstant.java', 'PermissionConstant.java']:
        roles.update(re.findall(r'public static final String \w+ = "([^"]+)";', (constants / file).read_text()))
    return sorted(roles)


def provision_keycloak(cfg, state):
    base = cfg['keycloak_url']
    realm = cfg['realm']
    issuer = base + '/realms/' + realm
    fingerprint = hashlib.sha256(('v4' + base + realm + cfg['origin']).encode()).hexdigest()
    if state.get('keycloak_ready') == fingerprint:
        http(issuer + '/protocol/openid-connect/token', method='POST', form={
            'grant_type': 'client_credentials', 'client_id': 'nongthinh-dev', 'client_secret': state['client_secret']})
        print('KEYCLOAK_OK: existing dev realm/client verified', flush=True)
        return
    path = base + '/admin/realms/' + realm
    token = None
    if state.get('keycloak_ready'):
        try:
            token = http(issuer + '/protocol/openid-connect/token', method='POST', form={
                'grant_type': 'client_credentials', 'client_id': 'nongthinh-dev',
                'client_secret': state['client_secret']})['access_token']
            http(path, token=token)
        except RuntimeError:
            token = None
    if token is None:
        password = os.environ.get('KC_ADMIN_PASSWORD') or getpass.getpass('Keycloak admin password (not saved): ')
        token = http(base + '/realms/master/protocol/openid-connect/token', method='POST', form={
            'grant_type': 'password', 'client_id': 'admin-cli',
            'username': os.environ.get('KC_ADMIN_USERNAME', 'admin'), 'password': password})['access_token']
    existing = http(path, token=token, allow_missing=True)
    marker = 'nongthinh-local-dev'
    if existing and existing.get('attributes', {}).get('managed-by') != marker:
        raise RuntimeError('Dev realm already exists but is not managed by this script; refusing to change it')
    if not existing:
        http(base + '/admin/realms', method='POST', token=token, payload={
            'realm': realm, 'enabled': True, 'registrationAllowed': False, 'loginWithEmailAllowed': True,
            'attributes': {'managed-by': marker}, 'roles': {'realm': [{'name': r} for r in realm_roles()]},
        })
    clients = http(path + '/clients?clientId=nongthinh-dev', token=token)
    scopes = http(path + '/client-scopes', token=token)
    # Keycloak 26.8+ requires the built-in admin API scope as well as admin roles.
    default_scopes = [name for name in ['basic', 'profile', 'email', 'roles']
                      if any(s['name'] == name for s in scopes)]
    if any(s['name'] == 'kc-admin-api' for s in scopes):
        default_scopes.append('kc-admin-api')
    client = {
        'clientId': 'nongthinh-dev', 'protocol': 'openid-connect', 'publicClient': False,
        'secret': state['client_secret'], 'serviceAccountsEnabled': True, 'standardFlowEnabled': True,
        # Dev-only password grant bootstraps four application profiles without a browser.
        'directAccessGrantsEnabled': True, 'fullScopeAllowed': True,
        'redirectUris': [cfg['origin'] + '/auth/login/oauth2/code/keycloak'], 'webOrigins': [cfg['origin']],
        'defaultClientScopes': default_scopes,
        'protocolMappers': [{
            'name': 'nongthinh_id', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-usermodel-attribute-mapper',
            'config': {'user.attribute': 'nongthinh_id', 'claim.name': 'nongthinh_id', 'jsonType.label': 'String',
                       'access.token.claim': 'true', 'id.token.claim': 'true', 'userinfo.token.claim': 'true'},
        }],
    }
    if clients:
        http(path + '/clients/' + clients[0]['id'], method='PUT', token=token, payload=client)
    else:
        http(path + '/clients', method='POST', token=token, payload=client)
    client_id = http(path + '/clients?clientId=nongthinh-dev', token=token)[0]['id']
    for scope in scopes:
        if scope['name'] in default_scopes:
            http(path + '/clients/' + client_id + '/default-client-scopes/' + scope['id'], method='PUT', token=token)
    account = http(path + '/clients/' + client_id + '/service-account-user', token=token)
    management = http(path + '/clients?clientId=realm-management', token=token)[0]['id']
    role = http(path + '/clients/' + management + '/roles/realm-admin', token=token)
    http(path + '/users/' + account['id'] + '/role-mappings/clients/' + management,
         method='POST', token=token, payload=[role])
    # Allow the application-owned identity attribute to be maintained by the admin API.
    profile = http(path + '/users/profile', token=token)
    attributes = profile.setdefault('attributes', [])
    missing_attributes = {'nongthinh_id', 'managed-by'} - {a['name'] for a in attributes}
    if missing_attributes:
        for name in sorted(missing_attributes):
            attributes.append({'name': name, 'permissions': {'view': ['admin'], 'edit': ['admin']}})
        http(path + '/users/profile', method='PUT', token=token, payload=profile)
    # Importing realm roles includes permissions and admin groups; retry fills interrupted imports.
    for role_name in realm_roles():
        if http(path + '/roles/' + urllib.parse.quote(role_name, safe=''), token=token, allow_missing=True) is None:
            http(path + '/roles', method='POST', token=token, payload={'name': role_name})
    http(issuer + '/.well-known/openid-configuration')
    state['keycloak_ready'] = fingerprint
    save(LOCAL / 'state.json', state)
    print('KEYCLOAK_OK: isolated realm, OAuth client, application roles and identity mapper ready', flush=True)


def seed_users(cfg, state):
    """Login accounts use normal application onboarding to create matching profiles."""
    issuer = cfg['keycloak_url'] + '/realms/' + cfg['realm']
    token = http(issuer + '/protocol/openid-connect/token', method='POST', form={
        'grant_type': 'client_credentials', 'client_id': 'nongthinh-dev',
        'client_secret': state['client_secret']})['access_token']
    path = cfg['keycloak_url'] + '/admin/realms/' + cfg['realm']
    profile = http(path + '/users/profile', token=token)
    if not any(a['name'] == 'managed-by' for a in profile.get('attributes', [])):
        profile.setdefault('attributes', []).append({
            'name': 'managed-by', 'permissions': {'view': ['admin'], 'edit': ['admin']}})
        http(path + '/users/profile', method='PUT', token=token, payload=profile)
    file = LOCAL / 'test-users.json'
    if file.exists():
        users = json.loads(file.read_text())
    else:
        users = [dict(email=name + '@nongthinh.test', password=secrets.token_urlsafe(18), roles=roles)
                 for name, roles in [
                     ('admin', ['ROLE_ADMIN', 'SUPER_ADMIN'] + [r for r in realm_roles() if ':' in r]),
                     ('farmer1', ['ROLE_FARMER']), ('farmer2', ['ROLE_FARMER']),
                     ('brand', ['ROLE_BRAND_PENDING'])]]
        save(file, users)
    for user in users:
        found = http(path + '/users?' + urllib.parse.urlencode({'email': user['email'], 'exact': 'true'}), token=token)
        if found:
            if found[0].get('attributes', {}).get('managed-by') != ['nongthinh-local-dev']:
                raise RuntimeError('Test user exists but belongs to another setup; refusing to change it')
        else:
            http(path + '/users', method='POST', token=token, payload={
                'username': user['email'], 'email': user['email'], 'enabled': True, 'emailVerified': True,
                'firstName': user['email'].split('@')[0], 'lastName': 'Dev',
                'attributes': {'managed-by': ['nongthinh-local-dev']},
                'credentials': [{'type': 'password', 'value': user['password'], 'temporary': False}],
            })
        created = http(path + '/users?' + urllib.parse.urlencode({'email': user['email'], 'exact': 'true'}), token=token)[0]
        roles = [http(path + '/roles/' + urllib.parse.quote(r, safe=''), token=token) for r in user['roles']]
        http(path + '/users/' + created['id'] + '/role-mappings/realm', method='POST', token=token, payload=roles)
    print('TEST_USERS_OK: 4 login accounts in private .local-dev/test-users.json', flush=True)


def compose_config(cfg, state, redis_password):
    keys = state['keys']
    issuer = cfg['keycloak_url'] + '/realms/' + cfg['realm']
    common = {
        'SPRING_PROFILES_ACTIVE': 'prod', 'KEYCLOAK_ISSUER_URI': issuer,
        'SPRING_DATASOURCE_HIKARI_MAXIMUM_POOL_SIZE': '1', 'SPRING_DATASOURCE_HIKARI_MINIMUM_IDLE': '0',
        'SERVER_TOMCAT_THREADS_MAX': '16', 'SERVER_TOMCAT_THREADS_MIN_SPARE': '2',
        'JAVA_TOOL_OPTIONS': '-XX:+UseSerialGC -XX:ActiveProcessorCount=2 -XX:ReservedCodeCacheSize=48m '
                             '-XX:InitialRAMPercentage=10 -XX:MaxRAMPercentage=40 -XX:+ExitOnOutOfMemoryError -Xss512k',
        'LOGGING_LEVEL_COM_NONGTHINH': 'INFO', 'LOGGING_LEVEL_ORG_HIBERNATE_SQL': 'WARN',
        'BRAND_ACCESS_PROFILE_SERVICE_URL': 'http://profile-service:9092/profile',
        'KAFKA_BOOTSTRAP_SERVERS': 'kafka:9092',
    }
    redis_env = {'REDIS_HOST': 'host.docker.internal', 'REDIS_PORT': '6379', 'REDIS_PASSWORD': redis_password,
                 'SPRING_DATA_REDIS_DATABASE': '15'}
    environments = {}
    for svc in SERVICES:
        name, prefix = svc['name'], svc['prefix']
        database = db_name(cfg, svc)
        env = {**common, **keys, 'SERVER_PORT': str(svc['port']),
               prefix + '_PORT': str(svc['port']), 'SERVER_SERVLET_CONTEXT_PATH': svc['context'],
               prefix + '_DB_URL': 'jdbc:postgresql://host.docker.internal:5432/' + database,
               prefix + '_DB_USERNAME': database, prefix + '_DB_PASSWORD': state['db_passwords'][name]}
        # Flyway may need two connections for PostgreSQL locks. Keep its short-lived
        # migration connections separate from the application's one-connection pool.
        env.update({'SPRING_FLYWAY_URL': env[prefix + '_DB_URL'], 'SPRING_FLYWAY_USER': database,
                    'SPRING_FLYWAY_PASSWORD': state['db_passwords'][name]})
        environments[name] = env
    auth = environments['auth-service']
    auth.update({**redis_env, 'DATABASE_URL': auth['AUTH_SERVICE_DB_URL'],
                 'DATABASE_USERNAME': auth['AUTH_SERVICE_DB_USERNAME'], 'DATABASE_PASSWORD': auth['AUTH_SERVICE_DB_PASSWORD'],
                 'KEYCLOAK_URL': cfg['keycloak_url'], 'KEYCLOAK_REALM': cfg['realm'],
                 'KEYCLOAK_CLIENT_ID': 'nongthinh-dev', 'KEYCLOAK_CLIENT_SECRET': state['client_secret'],
                 'OAUTH2_REDIRECT_URI': cfg['origin'] + '/auth/login/oauth2/code/keycloak',
                 'APP_FRONTEND_BASE_URL': cfg['origin'], 'COOKIE_SECURE': str(cfg['origin'].startswith('https://')).lower(),
                 'AUTH_PROFILE_SERVICE_URL': 'http://profile-service:9092/profile'})
    environments['profile-service']['PROFILE_LOCATION_SERVICE_URL'] = 'http://location-service:9094/location'
    environments['notification-service'].update({
        'MAIL_HOST': 'mailpit', 'MAIL_PORT': '1025', 'MAIL_USERNAME': 'dev@nongthinh.test', 'MAIL_PASSWORD': '',
        'SPRING_MAIL_PROPERTIES_MAIL_SMTP_AUTH': 'false', 'SPRING_MAIL_PROPERTIES_MAIL_SMTP_STARTTLS_ENABLE': 'false'})
    environments['brand-service'].update({
        'BRAND_PROFILE_SERVICE_URL': 'http://profile-service:9092/profile',
        'BRAND_CAMUNDA_ADMIN_USER_ID': 'admin', 'BRAND_CAMUNDA_ADMIN_USER_PASSWORD': state['camunda_password'],
        'BRAND_CAMUNDA_DATABASE_SCHEMA_UPDATE': 'true'})
    environments['file-service'].update({**redis_env, 'FILE_BO_PORTAL_SERVICE_URL': 'http://bo-portal-service:9096/bo-portal',
        'FILE_PUBLIC_BASE_URL': cfg['origin'] + '/api/v1/files/public', 'FILE_STORAGE_BASE_PATH': '/data/storage'})
    environments['agri-catalog-service'].update({'AGRI_CATALOG_FILE_SERVICE_URL': 'http://file-service:9095/files',
        'AGRI_CATALOG_DIAGNOSIS_SERVICE_URL': 'http://rice-disease-diagnosis-service:9099/diagnosis'})
    environments['post-service'].update({'POST_PROFILE_SERVICE_URL': 'http://profile-service:9092/profile',
        'POST_FILE_SERVICE_URL': 'http://file-service:9095/files', 'POST_AGRI_CATALOG_SERVICE_URL': 'http://agri-catalog-service:9098/agri-catalog',
        'POST_SERVICE_DB_POOL_MAX_SIZE': '1', 'POST_SERVICE_DB_POOL_MIN_IDLE': '0'})
    environments['rice-disease-diagnosis-service'].update({
        'RICE_DISEASE_DIAGNOSIS_AGRI_CATALOG_URL': 'http://agri-catalog-service:9098/agri-catalog',
        'RICE_DISEASE_DIAGNOSIS_FILE_SERVICE_URL': 'http://file-service:9095/files',
        'DIAGNOSIS_MAX_CONCURRENT_INFERENCES': '1', 'MODEL_VALIDATION_MAX_CACHED_MODEL_VERSIONS': '1'})
    gateway = {**common, 'API_GATEWAY_PORT': '8888', 'CORS_ALLOWED_ORIGINS': cfg['origin']}
    for svc in SERVICES:
        key = svc['prefix'] + '_URL' if svc['name'] != 'bo-portal-service' else 'API_GATEWAY_BO_PORTAL_SERVICE_URL'
        gateway[key] = f"http://{svc['name']}:{svc['port']}"
    environments['api-gateway'] = gateway
    services = {}
    for name, env in environments.items():
        directory = ROOT / 'services' / name
        services[name] = {
            'image': 'nongthinh-dev/' + name + ':local', 'build': {'context': str(directory)},
            'environment': env, 'mem_limit': f"{cfg.get('memory', {}).get(name, MEMORY.get(name, 192))}m",
            'extra_hosts': ['host.docker.internal:host-gateway'], 'restart': 'unless-stopped',
            'logging': {'driver': 'json-file', 'options': {'max-size': '5m', 'max-file': '2'}},
        }
    services['file-service']['volumes'] = ['files:/data/storage']
    services['file-service']['user'] = f'{os.getuid()}:{os.getgid()}'
    services['kafka'] = {
        'image': 'apache/kafka:3.9.1', 'hostname': 'kafka', 'mem_limit': '768m', 'restart': 'unless-stopped',
        'environment': {
            'CLUSTER_ID': state['cluster_id'], 'KAFKA_NODE_ID': '1', 'KAFKA_PROCESS_ROLES': 'broker,controller',
            'KAFKA_CONTROLLER_QUORUM_VOTERS': '1@kafka:9093',
            'KAFKA_LISTENERS': 'PLAINTEXT://:9092,CONTROLLER://:9093',
            'KAFKA_ADVERTISED_LISTENERS': 'PLAINTEXT://kafka:9092', 'KAFKA_CONTROLLER_LISTENER_NAMES': 'CONTROLLER',
            'KAFKA_LISTENER_SECURITY_PROTOCOL_MAP': 'PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT',
            'KAFKA_INTER_BROKER_LISTENER_NAME': 'PLAINTEXT', 'KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR': '1',
            'KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR': '1', 'KAFKA_TRANSACTION_STATE_LOG_MIN_ISR': '1',
            'KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS': '0', 'KAFKA_NUM_PARTITIONS': '1',
            'KAFKA_LOG_RETENTION_HOURS': '24', 'KAFKA_LOG_SEGMENT_BYTES': '16777216',
            'KAFKA_HEAP_OPTS': '-Xms128m -Xmx256m', 'KAFKA_LOG_DIRS': '/var/lib/kafka/data',
        }, 'volumes': ['kafka:/var/lib/kafka/data'],
        'healthcheck': {'test': ['CMD', '/opt/kafka/bin/kafka-topics.sh', '--bootstrap-server', 'localhost:9092', '--list'],
                        'interval': '20s', 'timeout': '15s', 'retries': 12, 'start_period': '30s'},
    }
    services['mailpit'] = {'image': 'axllent/mailpit:v1.27', 'mem_limit': '64m', 'restart': 'unless-stopped',
                          'ports': [f"127.0.0.1:{cfg['mail_port']}:8025"],
                          'environment': {'MP_MAX_MESSAGES': '100', 'MP_DATABASE': '/data/mailpit.db'},
                          'volumes': ['mail:/data']}
    services['frontend'] = {
        'image': 'nongthinh-dev/frontend:local', 'build': {'context': str(ROOT / 'apps/web/nongthinh')},
        'mem_limit': '64m', 'restart': 'unless-stopped', 'ports': [f"{cfg['bind']}:{cfg['port']}:8080"],
        'volumes': [str(ROOT / 'deploy/dev/nginx.conf') + ':/etc/nginx/conf.d/default.conf:ro'],
    }
    # Escape Compose interpolation in all strings, including externally supplied Redis passwords.
    def literal(value):
        if isinstance(value, str):
            return value.replace('$', '$$')
        if isinstance(value, dict):
            return {k: literal(v) for k, v in value.items()}
        if isinstance(value, list):
            return [literal(v) for v in value]
        return value
    return literal({'name': 'nongthinh-dev', 'services': services, 'volumes': {'files': {}, 'kafka': {}, 'mail': {}}})


def dc(*args, capture=True):
    return run(['docker', 'compose', '-f', str(LOCAL / 'compose.json'), *args], capture=capture)


def prepare(state, cfg):
    pg_env, redis_password = existing_infra(cfg)
    provision_keycloak(cfg, state)
    seed_users(cfg, state)
    provision_databases(cfg, state, pg_env)
    save(LOCAL / 'compose.json', compose_config(cfg, state, redis_password))
    dc('config', '--quiet')
    print('PREPARED: private .local-dev/compose.json', flush=True)


def source_fingerprint(name):
    frontend = name == 'frontend'
    context = ROOT / ('apps/web/nongthinh' if frontend else 'services/' + name)
    files = []
    for folder in (['src', 'public'] if frontend else ['src/main']):
        files.extend(p for p in (context / folder).rglob('*') if p.is_file()
                     and not p.name.startswith('application-dev')
                     and not p.name.endswith(('.spec.ts', '.test.ts', '.log'))
                     and not p.name.startswith('.env'))
    patterns = ['Dockerfile', '.dockerignore'] + (
        ['package.json', 'package-lock.json', 'angular.json', 'tsconfig*.json', 'postcss.config.js', 'nginx.conf']
        if frontend else ['pom.xml'])
    for pattern in patterns:
        files.extend(context.glob(pattern))
    digest = hashlib.sha256()
    for path in sorted(set(files)):
        digest.update(str(path.relative_to(context)).encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def build(selected):
    # Build from current sources, excluding ignored dev configs and build artifacts.
    for name in selected:
        context = ROOT / ('apps/web/nongthinh' if name == 'frontend' else 'services/' + name)
        # A Dockerfile-specific ignore avoids changing the repository's existing ignore files.
        ignore = context / 'Dockerfile.dockerignore'
        if ignore.exists():
            raise RuntimeError(f'{ignore} exists; refusing to overwrite')
        try:
            fingerprint = source_fingerprint(name)
            original = context / '.dockerignore'
            ignore.write_text((original.read_text() if original.exists() else '') + '\n**/application-dev*\n')
            print('BUILD: ' + name, flush=True)
            log = LOCAL / (name + '.build.log')
            with log.open('w') as stream:
                os.chmod(log, 0o600)
                result = subprocess.run(['docker', 'build', '-t', 'nongthinh-dev/' + name + ':local', str(context)],
                                        stdout=stream, stderr=subprocess.STDOUT, cwd=ROOT)
            if result.returncode:
                raise RuntimeError(f'Build failed: {name}; private log: {log}')
            if fingerprint != source_fingerprint(name):
                raise RuntimeError('Source changed during build: ' + name + '; run again')
            record_file = LOCAL / 'builds.json'
            record = json.loads(record_file.read_text()) if record_file.exists() else {}
            record[name] = fingerprint
            save(record_file, record)
        finally:
            ignore.unlink(missing_ok=True)


def start():
    dc('up', '-d', '--wait', '--wait-timeout', '240', 'kafka', 'mailpit')
    # Docker initializes the new volume as root. Set only this project's upload volume owner.
    dc('run', '--rm', '--no-deps', '--user', '0', '--entrypoint', 'sh', 'file-service',
       '-c', f'chown {os.getuid()}:{os.getgid()} /data/storage')
    for name in [s['name'] for s in SERVICES] + ['api-gateway']:
        print('START: ' + name, flush=True)
        dc('up', '-d', '--no-build', '--no-deps', name)
        cid = dc('ps', '-aq', name).strip()
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            container = inspect(cid)
            if container['RestartCount'] or container['State'].get('OOMKilled') or container['State']['Status'] != 'running':
                raise RuntimeError(f'{name} stopped/restarted/OOM; inspect docker compose logs')
            logs = run(['docker', 'logs', '--since', container['State']['StartedAt'], cid])
            if re.search(r'Started \S*Application in', logs):
                print('STARTED: ' + name, flush=True)
                break
            time.sleep(3)
        else:
            raise RuntimeError('Startup timeout: ' + name)
    # Reload the bind-mounted dev proxy configuration even when its image is unchanged.
    dc('up', '-d', '--no-build', '--force-recreate', 'frontend')


def smoke(cfg):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    local = f"http://127.0.0.1:{cfg['port']}"
    checks = [('/', 200), ('/healthz', 200),
              ('/api/v1/auth/oauth2/authorization/keycloak', 302),
              ('/api/v1/profile/farmer-profiles/me', 401), ('/api/v1/posts/post-topics', 200)]
    for path, expected in checks:
        deadline = time.monotonic() + 45
        while True:
            try:
                with opener.open(local + path, timeout=10) as response:
                    code, headers = response.status, response.headers
            except urllib.error.HTTPError as exc:
                code, headers = exc.code, exc.headers
            except (urllib.error.URLError, ConnectionResetError):
                code, headers = 0, {}
            if code == expected:
                if code == 302 and not headers.get('Location', '').startswith(cfg['keycloak_url'] + '/realms/' + cfg['realm'] + '/'):
                    raise RuntimeError('OAuth login redirects outside configured dev realm')
                print(f'HTTP_OK: {path} ({code})', flush=True)
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(f'HTTP check failed: {path}; expected {expected}, got {code}')
            time.sleep(2)
    for name in [s['name'] for s in SERVICES] + ['api-gateway', 'frontend', 'kafka', 'mailpit']:
        container = inspect(dc('ps', '-aq', name).strip())
        if container['State']['Status'] != 'running' or container['State'].get('OOMKilled') or container['RestartCount']:
            raise RuntimeError('Unstable container: ' + name)


def seed_profiles(cfg, state):
    users = json.loads((LOCAL / 'test-users.json').read_text())
    token_url = cfg['keycloak_url'] + '/realms/' + cfg['realm'] + '/protocol/openid-connect/token'
    local = f"http://127.0.0.1:{cfg['port']}/api/v1/auth"
    for index, user in enumerate(users, 1):
        form = {'grant_type': 'password', 'client_id': 'nongthinh-dev', 'client_secret': state['client_secret'],
                'username': user['email'], 'password': user['password'], 'scope': 'openid'}
        token = http(token_url, method='POST', form=form)['access_token']
        me = http(local + '/me', token=token, allow_status=(409,))
        if me.get('_http_status') == 409:
            http(local + '/me/complete-registration', method='POST', token=token, payload={
                'firstName': 'Dev', 'lastName': 'Tester', 'gender': 'OTHER', 'phone': f'090000000{index}',
                'brandName': 'Nong Thinh Dev', 'representativeName': 'Dev Tester',
                'representativePhone': f'090000000{index}', 'representativeEmail': user['email'],
            })
            token = http(token_url, method='POST', form=form)['access_token']
            http(local + '/me', token=token)
        print('PROFILE_OK: ' + user['email'], flush=True)


def main():
    if sys.argv[1:3] == ['--profile', 'cv']:
        import cv
        cv.main(sys.argv[3:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'build', 'up', 'stop', 'status', 'logs', 'check'])
    parser.add_argument('services', nargs='*')
    args = parser.parse_args()
    allowed = {s['name'] for s in SERVICES} | {'api-gateway', 'frontend', 'kafka', 'mailpit'}
    if set(args.services) - allowed:
        parser.error('Unknown service name')
    os.umask(0o077)
    LOCAL.mkdir(exist_ok=True, mode=0o700)
    with (LOCAL / 'lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = load_state()
        cfg = config(state)
        if args.action in ('prepare', 'up'):
            prepare(state, cfg)
        if args.action in ('build', 'up'):
            selected = args.services or [s['name'] for s in SERVICES] + ['api-gateway', 'frontend']
            if set(selected) & {'kafka', 'mailpit'}:
                raise RuntimeError('Kafka/Mailpit use published images; choose backend/frontend for build')
            if args.action == 'build':
                build(selected)
            else:
                record_file = LOCAL / 'builds.json'
                record = json.loads(record_file.read_text()) if record_file.exists() else {}
                changed = [s for s in selected if record.get(s) != source_fingerprint(s) or subprocess.run(
                    ['docker', 'image', 'inspect', 'nongthinh-dev/' + s + ':local'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode]
                build(changed)
                start()
                seed_profiles(cfg, state)
                smoke(cfg)
                print('DEV_UP: ' + cfg['origin'] + ' | mail: http://localhost:' + str(cfg['mail_port']), flush=True)
        elif args.action == 'stop':
            dc('stop', *args.services)
        elif args.action == 'status':
            dc('ps', capture=False)
        elif args.action == 'logs':
            dc('logs', '--tail', '100', *args.services, capture=False)
        elif args.action == 'check':
            smoke(cfg)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        # Never render HTTP response bodies or subprocess stderr with credentials.
        print('ERROR: ' + str(exc), file=sys.stderr)
        sys.exit(1)
