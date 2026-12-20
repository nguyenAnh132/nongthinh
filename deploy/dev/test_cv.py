import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv
import dev


class CVTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = patch.object(cv, 'STATE', Path(self.tmp.name) / 'private')
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_separate_state_and_repeatable_config(self):
        old = dev.LOCAL
        with cv.workspace():
            state, cfg = cv.state_config()
            again, _ = cv.state_config()
            self.assertEqual(state, again)
            with patch.object(cv, 'image', side_effect=lambda n: 'nongthinh-cv/' + n + ':commit-source'):
                first = cv.compose_config(cfg, state)
                self.assertEqual(first, cv.compose_config(cfg, again))
            self.assertEqual(cv.STATE.stat().st_mode & 0o777, 0o700)
            self.assertEqual((cv.STATE / 'state.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual(dev.LOCAL, old)

    def test_cv_wiring_has_private_redis_and_no_old_identity(self):
        with cv.workspace(), patch.object(cv, 'image', side_effect=lambda n: 'nongthinh-cv/' + n + ':commit-source'):
            state, cfg = cv.state_config()
            config = cv.compose_config(cfg, state)
        self.assertEqual(config['name'], 'nongthinh-cv')
        text = json.dumps(config)
        for old in ['vexa.ap.vn', 'nongthinh-dev/', ':local', '/ntdev_auth']:
            self.assertNotIn(old, text)
        for name, svc in config['services'].items():
            if 'ports' in svc:
                self.assertIn(name, ['frontend', 'mailpit'])
                self.assertTrue(all(p.startswith('127.0.0.1:') for p in svc['ports']))
            self.assertIn('mem_limit', svc)
        auth = config['services']['auth-service']['environment']
        self.assertEqual(auth['KEYCLOAK_CLIENT_ID'], cv.CLIENT)
        self.assertEqual(auth['KEYCLOAK_ISSUER_URI'], cv.ISSUER)
        self.assertIn('/ntdev_cv_auth', auth['DATABASE_URL'])
        self.assertEqual(auth['REDIS_HOST'], 'redis')
        self.assertEqual(auth['COOKIE_SECURE'], 'true')
        self.assertEqual(auth['OAUTH2_REDIRECT_URI'], cv.ORIGIN + '/auth/login/oauth2/code/keycloak')
        self.assertEqual(set(config['volumes']), {'files', 'kafka', 'mail', 'redis'})

    def test_database_marker_matches_private_state(self):
        with cv.workspace():
            state, cfg = cv.state_config()
            dev.save(cv.STATE / 'backup.json', {'path': '/test'})
            with patch.object(cv, 'pg_env', return_value={}), patch.object(dev, 'run', return_value='1') as run:
                cv.provision_databases(cfg, state)
            sql = run.call_args_list[0].kwargs['stdin']
            self.assertIn("'nongthinh-cv:" + state['owner'] + "'", sql)
            self.assertEqual(sql.count('CREATE DATABASE ntdev_cv_'), 10)
            self.assertNotIn('ALTER ROLE', sql)

    def test_rejects_foreign_volume(self):
        class Result:
            returncode = 0
            stdout = '[{"Labels": {"nongthinh.owner": "somebody-else"}}]'
        with patch.object(dev, 'run', return_value=''), patch.object(cv.subprocess, 'run', return_value=Result()):
            with self.assertRaisesRegex(RuntimeError, 'adopt'):
                cv.guard_resources({'owner': 'mine'})

    def test_http_never_proxies_app_and_tls_maintenance_is_default(self):
        for content in [cv.site_config(), cv.site_config(tls=True)]:
            self.assertIn('return 503', content)
            self.assertNotIn('proxy_pass', content)
        with self.assertRaises(RuntimeError):
            cv.site_config(live=True)
        live = cv.site_config(tls=True, live=True)
        self.assertIn('proxy_pass http://127.0.0.1:4200', live)
        self.assertIn('proxy_buffering off', live)
        self.assertNotIn('server_name 56.', live)

    def test_callback_has_exact_route_and_does_not_fall_through_to_spa(self):
        content = (dev.ROOT / 'deploy/dev/nginx-cv.conf').read_text()
        self.assertIn('location = /auth/login/oauth2/code/keycloak', content)
        self.assertIn('location /auth/ { return 404; }', content)


if __name__ == '__main__':
    unittest.main()
