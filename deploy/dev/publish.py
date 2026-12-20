#!/usr/bin/env python3
"""Attach nongthinh.click to local dev without changing other Nginx virtual hosts."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
import urllib.request

import dev

DOMAIN = 'nongthinh.click'
PUBLIC_IP = '56.10.57.92'
SITE = '/etc/nginx/sites-available/nongthinh-dev'
LINK = '/etc/nginx/sites-enabled/nongthinh-dev'
WEBROOT = '/var/www/nongthinh-dev'
MARKER = '# Managed by nongthinh deploy/dev/publish.py\n'


def proxy(port):
    return f'''
    client_max_body_size 110m;
    location / {{
        proxy_pass http://127.0.0.1:{int(port)};
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_buffering off;
        proxy_read_timeout 1800s;
    }}
'''


def site_config(port, tls, ip_access=False):
    challenge = f'    location ^~ /.well-known/acme-challenge/ {{ root {WEBROOT}; }}\n'
    http = f'server {{\n    listen 80;\n    server_name {DOMAIN};\n' + challenge
    if not tls:
        result = MARKER + http + proxy(port) + '}\n'
    else:
        result = MARKER + http + '''    location / { return 301 https://$host$request_uri; }
}
''' + f'''server {{
    listen 443 ssl;
    server_name {DOMAIN};
    ssl_certificate /etc/letsencrypt/live/{DOMAIN}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/{DOMAIN}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
''' + proxy(port) + '}\n'
    if ip_access:
        result += f'server {{\n    listen 80;\n    server_name {PUBLIC_IP};\n' + proxy(port) + '}\n'
    return result


def activate(origin):
    settings_file = dev.LOCAL / 'settings.json'
    settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
    settings.update(origin=origin, bind='127.0.0.1')
    dev.save(settings_file, settings)
    dev.run(['python3', str(dev.ROOT / 'deploy/dev/dev.py'), 'up'], capture=False)
    with urllib.request.urlopen(origin + '/healthz', timeout=25) as response:
        if response.status != 200:
            raise RuntimeError('Public health check failed')


def install_site(contents):
    old = subprocess.run(['sudo', '-n', 'cat', SITE], capture_output=True, text=True)
    if old.returncode == 0 and not old.stdout.startswith(MARKER):
        raise RuntimeError('Nginx site exists and is not managed by this script')
    link = Path(LINK)
    had_link = link.is_symlink()
    if link.exists() or had_link:
        if not had_link or str(link.resolve()) != SITE:
            raise RuntimeError('Nginx enabled site belongs to another setup')
    source = dev.LOCAL / 'host-nginx.conf'
    source.write_text(contents)
    source.chmod(0o600)
    dev.run(['sudo', '-n', 'install', '-m', '644', str(source), SITE])
    if not had_link:
        dev.run(['sudo', '-n', 'ln', '-s', SITE, LINK])
    try:
        dev.run(['sudo', '-n', 'nginx', '-t'])
    except RuntimeError:
        if not had_link:
            dev.run(['sudo', '-n', 'unlink', LINK])
        if old.returncode == 0:
            source.write_text(old.stdout)
            dev.run(['sudo', '-n', 'install', '-m', '644', str(source), SITE])
        else:
            dev.run(['sudo', '-n', 'unlink', SITE])
        raise
    dev.run(['sudo', '-n', 'systemctl', 'reload', 'nginx'])


def main():
    if sys.argv[1:3] == ['--profile', 'cv']:
        import cv
        cv.publish_main(sys.argv[3:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ip', action='store_true', help='Temporary public IP access via existing HTTP port 80')
    args = parser.parse_args()
    if not (dev.LOCAL / 'compose.json').is_file():
        raise RuntimeError('Run python3 deploy/dev/dev.py up first')
    cfg = dev.config(dev.load_state())
    dev.run(['sudo', '-n', 'install', '-d', '-m', '755', WEBROOT])
    # Keep a working certificate configuration when running the command again.
    existing_cert = subprocess.run(['sudo', '-n', 'test', '-s',
                                  f'/etc/letsencrypt/live/{DOMAIN}/fullchain.pem']).returncode == 0
    ip_access = args.ip or cfg['origin'] == 'http://' + PUBLIC_IP
    install_site(site_config(cfg['port'], existing_cert, ip_access=ip_access))
    if args.ip:
        activate('http://' + PUBLIC_IP)
        print('TEMPORARY_IP_DEV_READY: http://' + PUBLIC_IP)
        return
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(DOMAIN, 443, socket.AF_INET)}
    except socket.gaierror:
        addresses = set()
    if addresses != {PUBLIC_IP}:
        print(f'DNS_PENDING: create A record @ -> {PUBLIC_IP} for {DOMAIN}; rerun this command after DNS updates.')
        print('HTTP_NGINX_READY: named virtual host installed; local dev remains usable.')
        return
    print('DNS_OK: issuing/verifying HTTPS certificate', flush=True)
    dev.run(['sudo', '-n', 'certbot', 'certonly', '--webroot', '-w', WEBROOT, '-d', DOMAIN,
             '--non-interactive', '--agree-tos', '--keep-until-expiring'], capture=False)
    install_site(site_config(cfg['port'], True))
    hook = dev.LOCAL / 'certificate-reload.sh'
    hook.write_text('#!/bin/sh\n# Managed by nongthinh deploy/dev/publish.py\n'
                    f'if [ "$RENEWED_LINEAGE" = "/etc/letsencrypt/live/{DOMAIN}" ]; then\n'
                    '    nginx -t && systemctl reload nginx\nfi\n')
    dev.run(['sudo', '-n', 'install', '-m', '755', str(hook),
             '/etc/letsencrypt/renewal-hooks/deploy/nongthinh-dev'])
    # The dev client updates its own realm redirects, then Compose recreates changed containers.
    activate('https://' + DOMAIN)
    print('PUBLIC_DEV_READY: https://' + DOMAIN)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        sys.exit(1)
