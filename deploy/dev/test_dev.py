"""Tests for secret reuse, shared-infra safety and generated application wiring."""
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import publish

SPEC = importlib.util.spec_from_file_location('nongthinh_dev', Path(__file__).with_name('dev.py'))
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


class DevTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.local = patch.object(dev, 'LOCAL', Path(self.tmp.name))
        self.local.start()
        self.state = dev.load_state()
        self.cfg = dev.config(self.state)

    def tearDown(self):
        self.local.stop()
        self.tmp.cleanup()

    def test_secrets_survive_restart_and_stay_private(self):
        self.assertEqual(self.state, dev.load_state())
        self.assertEqual((dev.LOCAL / 'state.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(set(self.state['keys'].values())), len(dev.SERVICES))

    def test_shared_instances_are_external_and_services_are_memory_limited(self):
        config = dev.compose_config(self.cfg, self.state, 'redis-$foo#bar')
        services = config['services']
        self.assertNotIn('postgres', services)
        self.assertNotIn('redis', services)
        self.assertNotIn('keycloak', services)
        self.assertEqual(len(services), 14)
        for name, svc in services.items():
            self.assertIn('mem_limit', svc, name)
        auth = services['auth-service']['environment']
        self.assertEqual(auth['REDIS_PASSWORD'], 'redis-$$foo#bar')
        self.assertEqual(auth['SPRING_DATA_REDIS_DATABASE'], '15')
        self.assertEqual(auth['SPRING_DATASOURCE_HIKARI_MAXIMUM_POOL_SIZE'], '1')
        self.assertEqual(auth['SPRING_FLYWAY_URL'], auth['DATABASE_URL'])
        self.assertEqual(auth['SPRING_FLYWAY_PASSWORD'], auth['DATABASE_PASSWORD'])
        self.assertEqual(auth['COOKIE_SECURE'], 'false')
        self.assertIn('/ntdev_auth', auth['DATABASE_URL'])
        self.assertEqual(services['kafka']['environment']['KAFKA_HEAP_OPTS'], '-Xms128m -Xmx256m')

    def test_required_prod_placeholders_and_internal_keys_are_supplied(self):
        services = dev.compose_config(self.cfg, self.state, '')['services']
        for name, svc in services.items():
            directory = dev.ROOT / 'services' / name / 'src/main/resources'
            for file in directory.glob('application-prod.y*ml'):
                required = set(re.findall(r'\$\{([A-Z_0-9]+)\}', file.read_text()))
                self.assertFalse(required - svc['environment'].keys(), (name, required - svc['environment'].keys()))
        auth, profile = (services[s]['environment'] for s in ('auth-service', 'profile-service'))
        self.assertEqual(auth['PROFILE_SERVICE_API_KEY'], profile['PROFILE_SERVICE_API_KEY'])
        self.assertEqual(auth['OAUTH2_REDIRECT_URI'], 'http://localhost:4200/auth/login/oauth2/code/keycloak')
        self.assertEqual(services['api-gateway']['environment']['POST_SERVICE_URL'], 'http://post-service:9100')

    def test_foreign_realm_or_database_prefix_is_rejected(self):
        for override in [{'realm': 'bear-dev'}, {'database_prefix': 'bear_'}]:
            dev.save(dev.LOCAL / 'settings.json', override)
            with self.assertRaises(RuntimeError):
                dev.config(self.state)

    def test_db_creation_checks_ownership_and_never_resets_existing_passwords(self):
        with patch.object(dev, 'run', return_value='1') as run:
            dev.provision_databases(self.cfg, self.state, {'POSTGRES_USER': 'postgres'})
        sql = run.call_args_list[0].kwargs['stdin']
        self.assertNotIn('ALTER ROLE', sql)
        self.assertNotIn('DROP ', sql)
        self.assertIn('role_owned', sql)
        self.assertIn('db_owned', sql)
        self.assertIn("= 'nongthinh-dev' AS role_owned", sql)
        self.assertEqual(sql.count('CREATE DATABASE ntdev_'), 10)
        self.assertEqual(run.call_count, 11)

    def test_source_changes_trigger_build_but_local_secrets_do_not(self):
        root = Path(self.tmp.name) / 'repo'
        service = root / 'services/example/src/main/resources'
        service.mkdir(parents=True)
        source = service / 'application.yaml'
        source.write_text('server: {}')
        with patch.object(dev, 'ROOT', root):
            before = dev.source_fingerprint('example')
            (service / 'application-dev.yaml').write_text('private-value')
            self.assertEqual(before, dev.source_fingerprint('example'))
            source.write_text('server: {port: 9000}')
            self.assertNotEqual(before, dev.source_fingerprint('example'))

    def test_publishing_refuses_to_replace_an_unmanaged_nginx_site(self):
        result = subprocess.CompletedProcess([], 0, stdout='server { # existing owner }', stderr='')
        with patch.object(publish.subprocess, 'run', return_value=result), patch.object(publish.dev, 'run') as mutation:
            with self.assertRaisesRegex(RuntimeError, 'not managed'):
                publish.install_site('replacement')
            mutation.assert_not_called()

    def test_public_activation_closes_direct_port_and_accepts_plaintext_health(self):
        with patch.object(publish.dev, 'LOCAL', Path(self.tmp.name)), patch.object(publish.dev, 'run'), \
                patch.object(publish.urllib.request, 'urlopen') as request:
            request.return_value.__enter__.return_value.status = 200
            request.return_value.__enter__.return_value.read.return_value = b'ok\n'
            publish.activate('http://56.10.57.92')
        settings = json.loads((Path(self.tmp.name) / 'settings.json').read_text())
        self.assertEqual(settings['origin'], 'http://56.10.57.92')
        self.assertEqual(settings['bind'], '127.0.0.1')


class SmokeResetTests(unittest.TestCase):
    def test_reset_retries_then_verifies_all_endpoints(self):
        from unittest.mock import MagicMock
        import urllib.error

        def response():
            fixture = MagicMock()
            fixture.__enter__.return_value.status = 200
            fixture.__enter__.return_value.headers = {}
            return fixture

        opener = MagicMock()
        opener.open.side_effect = [
            ConnectionResetError('frontend restarting'), response(), response(),
            urllib.error.HTTPError('login', 302, 'Found', {'Location': 'https://auth.test/realms/dev/auth'}, None),
            urllib.error.HTTPError('profile', 401, 'Unauthorized', {}, None), response(),
        ]
        running = {'State': {'Status': 'running', 'OOMKilled': False}, 'RestartCount': 0}
        with (
            patch.object(dev.urllib.request, 'build_opener', return_value=opener),
            patch.object(dev.time, 'sleep') as sleep,
            patch.object(dev.time, 'monotonic', return_value=0),
            patch.object(dev, 'dc', return_value='cid'),
            patch.object(dev, 'inspect', return_value=running),
        ):
            dev.smoke({'port': 8080, 'keycloak_url': 'https://auth.test', 'realm': 'dev'})
        sleep.assert_called_once_with(2)
        paths = [item.args[0].split(':8080', 1)[1] for item in opener.open.call_args_list]
        self.assertEqual(paths, ['/', '/', '/healthz', '/api/v1/auth/oauth2/authorization/keycloak',
                                 '/api/v1/profile/farmer-profiles/me', '/api/v1/posts/post-topics'])

    def test_repeated_resets_expire(self):
        from unittest.mock import MagicMock

        now = [0]
        opener = MagicMock()
        opener.open.side_effect = ConnectionResetError('frontend restarting')

        def sleep(seconds):
            now[0] += seconds

        with (
            patch.object(dev.urllib.request, 'build_opener', return_value=opener),
            patch.object(dev.time, 'monotonic', side_effect=lambda: now[0]),
            patch.object(dev.time, 'sleep', side_effect=sleep),
            patch.object(dev, 'dc') as dc,
        ):
            with self.assertRaisesRegex(RuntimeError, 'expected 200, got 0'):
                dev.smoke({'port': 8080, 'keycloak_url': 'https://auth.test', 'realm': 'dev'})
        self.assertEqual(opener.open.call_count, 24)
        dc.assert_not_called()


if __name__ == '__main__':
    unittest.main()
