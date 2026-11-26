# -*- coding: utf-8 -*-
"""
DPS Quick WordPress Installer (WP-CLI) for CyberPanel.

Original CyberPanel extension licensed under GNU GPL v3.0.
Automates standard free WordPress provisioning using CyberPanel's native
Websites/Databases primitives and official WP-CLI without modifying or
bypassing CyberPanel's commercial add-on entitlement checks.
"""

import json
import os
import re
import secrets
import shlex
import subprocess
import threading
import time

from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

WP_STATUS_DIR = '/home/cyberpanel'
WP_STATUS_PATTERN = re.compile(r'^/home/cyberpanel/dps_wp_[0-9a-f]{16,32}\.json$')
ADMIN_USER_PATTERN = re.compile(r'^[A-Za-z0-9_.-]{3,60}$')
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
PHP_SELECTION_PATTERN = re.compile(r'^PHP\s+(\d+)\.(\d+)$')
SUB_PATH_SEGMENT_PATTERN = re.compile(r'^[A-Za-z0-9_-]+$')
ALLOWED_LOCALES = {'en_US', 'vi'}

DEFAULT_WP_HTACCESS = """# BEGIN WordPress
<IfModule mod_rewrite.c>
RewriteEngine On
RewriteRule .* - [E=HTTP_AUTHORIZATION:%{HTTP:Authorization}]
RewriteBase __REWRITE_BASE__
RewriteRule ^index\\.php$ - [L]
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule . __REWRITE_BASE__index.php [L]
</IfModule>
# END WordPress
"""


def sanitize_sub_path(raw_sub_path):
    """Validate and normalize an optional subdirectory path inside public_html."""
    if raw_sub_path is None:
        return ''
    cleaned = str(raw_sub_path).strip().strip('/')
    if not cleaned:
        return ''
    if '..' in cleaned or '\\' in cleaned or '\x00' in cleaned:
        raise ValueError('Invalid subfolder path.')
    segments = [seg for seg in cleaned.split('/') if seg]
    if not segments or len(segments) > 5:
        raise ValueError('Invalid subfolder depth.')
    for segment in segments:
        if not SUB_PATH_SEGMENT_PATTERN.fullmatch(segment):
            raise ValueError(
                'Subfolder names may only contain letters, numbers, hyphens, and underscores.'
            )
    return '/'.join(segments)


def resolve_php_binary(php_selection):
    """Map CyberPanel PHP selection to an installed LiteSpeed PHP CLI binary."""
    match = PHP_SELECTION_PATTERN.fullmatch(str(php_selection or '').strip())
    if match is None:
        raise ValueError('Unsupported PHP version configured on this website: %s' % php_selection)
    ver_code = '%s%s' % match.groups()
    candidates = (
        '/usr/local/lsws/lsphp%s/bin/php' % ver_code,
        '/usr/local/lsws/lsphp%s/bin/lsphp' % ver_code,
    )
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    raise ValueError(
        'PHP binary for %s is not installed (/usr/local/lsws/lsphp%s/bin/php).'
        % (php_selection, ver_code)
    )


def build_target_paths(base_doc_root, sub_path):
    """Compute and verify install_dir safely stays inside base_doc_root."""
    if not base_doc_root:
        raise ValueError('Website document root could not be resolved.')
    normalized_root = os.path.normpath(base_doc_root)
    if sub_path:
        candidate = os.path.normpath(os.path.join(normalized_root, sub_path))
        root_prefix = normalized_root.rstrip(os.sep) + os.sep
        if not candidate.startswith(root_prefix):
            raise ValueError('Install directory escaped website document root.')
        install_dir = candidate + '/'
        rewrite_base = '/' + sub_path + '/'
    else:
        install_dir = normalized_root.rstrip('/') + '/'
        rewrite_base = '/'
    return install_dir, rewrite_base


def build_site_url(domain, sub_path, use_https):
    """Build site URL safely without passing URL colons through middleware JSON."""
    scheme = 'https' if use_https else 'http'
    url = '%s://%s' % (scheme, domain)
    if sub_path:
        url = '%s/%s' % (url, sub_path)
    return url


def validate_install_payload(payload):
    """Validate installer form inputs before touching database or filesystem."""
    if not isinstance(payload, dict):
        raise ValueError('Invalid request payload.')

    domain = str(payload.get('domain') or '').strip().lower()
    if not domain or '/' in domain or '..' in domain or len(domain) > 253:
        raise ValueError('Invalid domain selected.')

    sub_path = sanitize_sub_path(payload.get('subPath'))

    blog_title = str(payload.get('blogTitle') or '').strip()
    if not blog_title or len(blog_title) > 120:
        raise ValueError('Site title is required (max 120 characters).')

    admin_user = str(payload.get('adminUser') or '').strip()
    if not ADMIN_USER_PATTERN.fullmatch(admin_user):
        raise ValueError('Admin username must be 3-60 chars (letters, numbers, _, ., -).')

    admin_password = str(payload.get('passwordByPass') or '')
    if len(admin_password) < 8 or len(admin_password) > 128:
        raise ValueError('Admin password must be between 8 and 128 characters.')

    admin_email = str(payload.get('adminEmail') or '').strip()
    if not EMAIL_PATTERN.fullmatch(admin_email) or len(admin_email) > 190:
        raise ValueError('Please enter a valid admin email address.')

    locale = str(payload.get('locale') or 'en_US').strip()
    if locale not in ALLOWED_LOCALES:
        locale = 'en_US'

    return {
        'domain': domain,
        'sub_path': sub_path,
        'blog_title': blog_title,
        'admin_user': admin_user,
        'admin_password': admin_password,
        'admin_email': admin_email,
        'locale': locale,
        'use_https': bool(payload.get('useHttps')),
        'install_lscache': bool(payload.get('installLSCache', True)),
        'setup_permalinks': bool(payload.get('setupPermalinks', True)),
        'remove_placeholder': bool(payload.get('removePlaceholder', True)),
    }


def is_valid_status_path(status_path):
    """Strictly allow only private DPS WP installer status files."""
    return isinstance(status_path, str) and bool(WP_STATUS_PATTERN.fullmatch(status_path))


def write_status_file(status_path, payload):
    """Atomically persist progress JSON without exposing sensitive credentials."""
    if not is_valid_status_path(status_path):
        raise ValueError('Invalid status path.')
    os.makedirs(os.path.dirname(status_path), exist_ok=True)
    tmp_path = '%s.%s.tmp' % (status_path, secrets.token_hex(4))
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream)
            stream.flush()
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
    os.replace(tmp_path, status_path)


def read_mysql_connection_host():
    """Match CyberPanel mysqlPassword host/port when RDS or custom host is used."""
    pass_file = '/etc/cyberpanel/mysqlPassword'
    try:
        with open(pass_file, 'r', encoding='utf-8') as f:
            data = json.loads(f.read())
        return '%s:%s' % (data['mysqlhost'], data['mysqlport'])
    except Exception:
        return 'localhost:3306'


def wrap_shell_script(script):
    """Wrap multi-command or piped shell snippets so sudo -u wraps the whole script."""
    return 'sh -c ' + shlex.quote(script)


def wp_cli_cmd(php_binary, wp_bin, install_dir, args):
    """Build a strictly shlex-quoted WP-CLI command string."""
    cmd_parts = [
        php_binary,
        '-d',
        'error_reporting=0',
        wp_bin,
        '--allow-root',
        '--path=' + install_dir,
    ] + [str(arg) for arg in args]
    return ' '.join(shlex.quote(part) for part in cmd_parts)


def check_directory_readiness(install_dir, external_app, remove_placeholder, run_cmd):
    """Ensure target directory exists and will not overwrite existing site files."""
    wp_config_check = wrap_shell_script(
        'test -f %s && echo HAS_WP' % shlex.quote(os.path.join(install_dir, 'wp-config.php'))
    )
    ok_wp, out_wp = run_cmd(wp_config_check, user=external_app)
    if ok_wp and 'HAS_WP' in (out_wp or ''):
        raise ValueError(
            'WordPress appears to already exist in %s (wp-config.php found). Choose another subfolder or clear existing files first.'
            % install_dir
        )

    mkdir_cmd = 'mkdir -p %s' % shlex.quote(install_dir)
    ok_mkdir, out_mkdir = run_cmd(mkdir_cmd, user=external_app)
    if not ok_mkdir:
        raise ValueError('Could not prepare target directory %s: %s' % (install_dir, out_mkdir))

    probe_cmd = wrap_shell_script(
        "find %s -mindepth 1 -maxdepth 1 ! -name '.well-known' ! -name 'cgi-bin' ! -name 'index.html' | head -c 1"
        % shlex.quote(install_dir)
    )
    ok_probe, out_probe = run_cmd(probe_cmd, user=external_app)
    if not ok_probe:
        raise ValueError('Unable to inspect target directory safely.')
    if (out_probe or '').strip():
        raise ValueError(
            'Target directory %s already contains files. Install into an empty subfolder or clear existing files first.'
            % install_dir
        )

    index_file = os.path.join(install_dir, 'index.html')
    has_index_cmd = wrap_shell_script(
        'test -f %s && echo HAS_INDEX' % shlex.quote(index_file)
    )
    ok_idx, out_idx = run_cmd(has_index_cmd, user=external_app)
    if ok_idx and 'HAS_INDEX' in (out_idx or ''):
        if not remove_placeholder:
            raise ValueError(
                'index.html exists in %s and auto-removal is disabled.' % install_dir
            )
        rm_cmd = 'rm -f %s' % shlex.quote(index_file)
        run_cmd(rm_cmd, user=external_app)


def ensure_wp_cli(run_cmd):
    """Verify WP-CLI binary exists or install the official phar release."""
    for candidate in ('/usr/bin/wp', '/usr/local/bin/wp'):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    target = '/usr/bin/wp'
    install_script = (
        'curl -fsSL --retry 3 --connect-timeout 20 '
        'https://raw.githubusercontent.com/wp-cli/builds/gh-pages/phar/wp-cli.phar -o /tmp/dps-wp-cli.phar '
        '&& chmod +x /tmp/dps-wp-cli.phar && mv /tmp/dps-wp-cli.phar /usr/bin/wp'
    )
    ok, output = run_cmd(wrap_shell_script(install_script), user=None)
    if not ok:
        raise RuntimeError('Failed to install WP-CLI: %s' % output)
    return target


def write_wordpress_htaccess(install_dir, rewrite_base, external_app, run_cmd):
    """Write standard WordPress rewrite rules for OpenLiteSpeed if missing."""
    htaccess_path = os.path.join(install_dir, '.htaccess')
    htaccess_q = shlex.quote(htaccess_path)
    ok_chk, out_chk = run_cmd(
        wrap_shell_script(
            'test -f %s && grep -q "BEGIN WordPress" %s && echo HAS_RULE' % (htaccess_q, htaccess_q)
        ),
        user=external_app,
    )
    if ok_chk and 'HAS_RULE' in (out_chk or ''):
        return

    rules = DEFAULT_WP_HTACCESS.replace('__REWRITE_BASE__', rewrite_base)
    script = 'cat <<\'DPSEOF\' >> %s\n%sDPSEOF\n' % (htaccess_q, rules)
    run_cmd(wrap_shell_script(script), user=external_app)
    run_cmd(
        wrap_shell_script('systemctl reload lsws || /usr/local/lsws/bin/lswsctrl reload || true'),
        user=None,
    )


def run_wp_install_job(status_path, params, site_meta):
    """Background worker executing the WP-CLI + MySQL provisioning workflow."""
    from databases.models import Databases
    from plogical.CyberCPLogFileWriter import CyberCPLogFileWriter as cp_log
    from plogical.mysqlUtilities import mysqlUtilities
    from plogical.processUtilities import ProcessUtilities

    def run_cmd(command, user=None):
        ok, out = ProcessUtilities.outputExecutioner(command, user=user, shell=True, retRequired=True)
        return bool(ok == 1), (out or '').strip()

    db_created_name = None
    try:
        write_status_file(status_path, {
            'status': 'running',
            'progress': 10,
            'step': 'Checking WP-CLI and PHP binary...',
        })
        wp_bin = ensure_wp_cli(run_cmd)
        php_bin = resolve_php_binary(site_meta['php_selection'])

        write_status_file(status_path, {
            'status': 'running',
            'progress': 25,
            'step': 'Checking target directory safety...',
        })
        install_dir = site_meta['install_dir']
        external_app = site_meta['external_app']
        rewrite_base = site_meta['rewrite_base']
        check_directory_readiness(
            install_dir, external_app, params['remove_placeholder'], run_cmd
        )

        write_status_file(status_path, {
            'status': 'running',
            'progress': 40,
            'step': 'Provisioning MySQL database & user...',
        })
        db_suffix = secrets.token_hex(5)
        db_name = 'wp_' + db_suffix
        db_user = 'wp_' + db_suffix
        db_password = secrets.token_hex(14)

        res_ok, res_msg = mysqlUtilities.submitDBCreation(
            db_name, db_user, db_password, site_meta['master_domain']
        )
        if res_ok != 1:
            raise RuntimeError('Database provisioning failed: %s' % res_msg)
        db_created_name = db_name

        write_status_file(status_path, {
            'status': 'running',
            'progress': 55,
            'step': 'Downloading official WordPress core (%s)...' % params['locale'],
        })
        dl_cmd = wp_cli_cmd(php_bin, wp_bin, install_dir, [
            'core', 'download', '--locale=' + params['locale'], '--force'
        ])
        ok, out = run_cmd(dl_cmd, user=external_app)
        if not ok:
            raise RuntimeError('wp core download failed: %s' % out)

        write_status_file(status_path, {
            'status': 'running',
            'progress': 70,
            'step': 'Generating wp-config.php...',
        })
        db_host = read_mysql_connection_host()
        cfg_cmd = wp_cli_cmd(php_bin, wp_bin, install_dir, [
            'config', 'create',
            '--dbname=' + db_name,
            '--dbuser=' + db_user,
            '--dbpass=PLACEHOLDER',
            '--dbhost=' + db_host,
            '--dbprefix=wp_',
            '--skip-check',
            '--force',
        ])
        ok, out = run_cmd(cfg_cmd, user=external_app)
        if not ok:
            raise RuntimeError('wp config create failed: %s' % out)

        pwd_cmd = wp_cli_cmd(php_bin, wp_bin, install_dir, [
            'config', 'set', 'DB_PASSWORD', db_password, '--type=constant'
        ])
        ok, out = run_cmd(pwd_cmd, user=external_app)
        if not ok:
            raise RuntimeError('Failed to configure DB_PASSWORD: %s' % out)

        write_status_file(status_path, {
            'status': 'running',
            'progress': 82,
            'step': 'Installing WordPress site & administrator...',
        })
        site_url = build_site_url(params['domain'], params['sub_path'], params['use_https'])
        install_cmd = wp_cli_cmd(php_bin, wp_bin, install_dir, [
            'core', 'install',
            '--url=' + site_url,
            '--title=' + params['blog_title'],
            '--admin_user=' + params['admin_user'],
            '--admin_password=' + params['admin_password'],
            '--admin_email=' + params['admin_email'],
            '--skip-email',
        ])
        ok, out = run_cmd(install_cmd, user=external_app)
        if not ok:
            raise RuntimeError('wp core install failed: %s' % out)

        if params['setup_permalinks']:
            write_status_file(status_path, {
                'status': 'running',
                'progress': 88,
                'step': 'Configuring permalinks & OpenLiteSpeed rewrite rules...',
            })
            rewrite_cmd = wp_cli_cmd(php_bin, wp_bin, install_dir, [
                'rewrite', 'structure', '/%postname%/'
            ])
            run_cmd(rewrite_cmd, user=external_app)
            write_wordpress_htaccess(install_dir, rewrite_base, external_app, run_cmd)

        if params['install_lscache']:
            write_status_file(status_path, {
                'status': 'running',
                'progress': 94,
                'step': 'Installing LiteSpeed Cache plugin (wordpress.org)...',
            })
            lscache_cmd = wp_cli_cmd(php_bin, wp_bin, install_dir, [
                'plugin', 'install', 'litespeed-cache', '--activate'
            ])
            ok_ls, out_ls = run_cmd(lscache_cmd, user=external_app)
            if not ok_ls:
                cp_log.writeToFile('[DPS WP Installer] Non-fatal LSCache notice: %s' % out_ls)

        write_status_file(status_path, {
            'status': 'done',
            'progress': 100,
            'step': 'WordPress installed successfully!',
            'result': {
                'siteUrl': site_url,
                'adminUrl': site_url.rstrip('/') + '/wp-admin/',
                'adminUser': params['admin_user'],
                'dbName': db_name,
                'dbUser': db_user,
                'installDir': install_dir,
            },
        })
    except BaseException as exc:
        cp_log.writeToFile('[DPS WP Installer] Error: %s' % str(exc))
        if db_created_name:
            try:
                mysqlUtilities.submitDBDeletion(db_created_name)
                Databases.objects.filter(dbName=db_created_name).delete()
            except BaseException:
                pass
        write_status_file(status_path, {
            'status': 'error',
            'progress': 0,
            'step': 'Installation failed',
            'error_message': str(exc),
        })


def _resolve_owned_site_metadata(domain, user_id, current_acl):
    """Verify domain ownership and extract document root, master site, PHP, and SSL."""
    from loginSystem.models import Administrator
    from plogical.acl import ACLManager
    from websiteFunctions.models import ChildDomains, Websites

    admin = Administrator.objects.get(pk=user_id)
    try:
        if ACLManager.checkOwnership(domain, admin, current_acl) != 1:
            return None
    except Websites.DoesNotExist:
        return None

    try:
        child = ChildDomains.objects.get(domain=domain)
        return {
            'master_website': child.master,
            'master_domain': child.master.domain,
            'external_app': child.master.externalApp,
            'php_selection': child.phpSelection or child.master.phpSelection,
            'ssl': int(child.ssl or 0),
            'base_doc_root': child.path or ('/home/%s/public_html' % child.master.domain),
            'admin_email': child.master.adminEmail,
        }
    except ChildDomains.DoesNotExist:
        site = Websites.objects.get(domain=domain)
        return {
            'master_website': site,
            'master_domain': site.domain,
            'external_app': site.externalApp,
            'php_selection': site.phpSelection,
            'ssl': int(site.ssl or 0),
            'base_doc_root': '/home/%s/public_html' % site.domain,
            'admin_email': site.adminEmail,
        }


def dps_wp_installer_page(request):
    """Render DPS Quick WordPress Installer view inside baseTemplate."""
    try:
        user_id = request.session['userID']
    except KeyError:
        from loginSystem.views import loadLoginPage
        return redirect(loadLoginPage)

    from loginSystem.models import Administrator
    from plogical.acl import ACLManager
    from plogical.httpProc import httpProc
    from websiteFunctions.models import ChildDomains, Websites

    current_acl = ACLManager.loadedACL(user_id)
    sites = ACLManager.findAllSites(current_acl, user_id, fetchChilds=1)

    sites_meta = {}
    for dom in sites:
        try:
            meta = _resolve_owned_site_metadata(dom, user_id, current_acl)
            if meta:
                doc_root = meta['base_doc_root']
                try:
                    wp_exists = os.path.isfile(os.path.join(doc_root, 'wp-config.php'))
                except OSError:
                    wp_exists = False
                sites_meta[dom] = {
                    'ssl': meta['ssl'],
                    'php': meta['php_selection'],
                    'email': meta['admin_email'],
                    'wpInstalled': wp_exists,
                    'docRoot': doc_root,
                }
        except Exception:
            continue

    requested_domain = str(request.GET.get('domain') or '').strip().lower()
    selected_domain = requested_domain if requested_domain in sites_meta else (sites[0] if sites else '')

    admin_obj = Administrator.objects.get(pk=user_id)
    safe_meta_json = (
        json.dumps(sites_meta)
        .replace('<', '\\u003c')
        .replace('>', '\\u003e')
        .replace('&', '\\u0026')
    )
    context = {
        'websiteList': list(sites_meta.keys()),
        'selectedDomain': selected_domain,
        'sitesMetaJson': safe_meta_json,
        'defaultEmail': admin_obj.email or '',
    }
    return httpProc(request, 'baseTemplate/dps_wp_installer.html', context).render()


@require_POST
def dps_wp_install_run(request):
    """Validate permissions, quota, and inputs, then start async WP-CLI install."""
    try:
        user_id = request.session['userID']
    except KeyError:
        return JsonResponse({'status': 0, 'error_message': 'Authentication required.'}, status=401)

    from plogical.acl import ACLManager

    try:
        payload = json.loads(request.body.decode('utf-8'))
        params = validate_install_payload(payload)
    except Exception as exc:
        return JsonResponse({'status': 0, 'error_message': str(exc)})

    current_acl = ACLManager.loadedACL(user_id)
    if current_acl.get('admin') != 1 and ACLManager.currentContextPermission(current_acl, 'createDatabase') == 0:
        return JsonResponse({'status': 0, 'error_message': 'You do not have permission to create databases.'})

    meta = _resolve_owned_site_metadata(params['domain'], user_id, current_acl)
    if meta is None:
        return JsonResponse({'status': 0, 'error_message': 'Domain not found or access denied.'})

    master_site = meta['master_website']
    db_limit = master_site.package.dataBases
    if db_limit != 0 and db_limit <= master_site.databases_set.all().count():
        return JsonResponse({
            'status': 0,
            'error_message': 'Maximum database quota (%s) reached for %s.' % (db_limit, master_site.domain),
        })

    try:
        install_dir, rewrite_base = build_target_paths(meta['base_doc_root'], params['sub_path'])
    except ValueError as exc:
        return JsonResponse({'status': 0, 'error_message': str(exc)})

    status_path = os.path.join(WP_STATUS_DIR, 'dps_wp_%s.json' % secrets.token_hex(10))
    write_status_file(status_path, {
        'status': 'running',
        'progress': 5,
        'step': 'Initializing installation worker...',
    })

    site_meta = {
        'master_domain': meta['master_domain'],
        'external_app': meta['external_app'],
        'php_selection': meta['php_selection'],
        'install_dir': install_dir,
        'rewrite_base': rewrite_base,
    }
    worker = threading.Thread(
        target=run_wp_install_job,
        args=(status_path, params, site_meta),
        daemon=True,
    )
    worker.start()

    return JsonResponse({
        'status': 1,
        'statusFile': status_path,
    })


@require_POST
def dps_wp_install_status(request):
    """Poll installation progress JSON and delete status file once finished."""
    try:
        request.session['userID']
    except KeyError:
        return JsonResponse({'status': 'error', 'abort': 1, 'error_message': 'Authentication required.'}, status=401)

    try:
        payload = json.loads(request.body.decode('utf-8'))
        status_path = payload.get('statusFile', '')
    except Exception:
        return JsonResponse({'status': 'error', 'abort': 1, 'error_message': 'Invalid payload.'})

    if not is_valid_status_path(status_path):
        return JsonResponse({'status': 'error', 'abort': 1, 'error_message': 'Invalid status reference.'})

    if not os.path.isfile(status_path):
        return JsonResponse({'status': 'running', 'abort': 0, 'progress': 5, 'step': 'Waiting for worker...'})

    try:
        with open(status_path, 'r', encoding='utf-8') as stream:
            data = json.loads(stream.read())
    except Exception:
        return JsonResponse({'status': 'running', 'abort': 0, 'progress': 5, 'step': 'Reading status...'})

    if data.get('status') in ('done', 'error'):
        data['abort'] = 1
        try:
            os.unlink(status_path)
        except OSError:
            pass
    else:
        data['abort'] = 0

    return JsonResponse(data)
