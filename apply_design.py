import os
import sys
import re
import time
import urllib.request
import shutil
import subprocess

REPO_GIT_URL = "https://github.com/hienhoceo-dpsmedia/cyberpanel-optimizer.git"
REPO_RAW_ROOT = "https://raw.githubusercontent.com/hienhoceo-dpsmedia/cyberpanel-optimizer"
_RESOLVED_REF = None

BASE_WP_MENU_SNIPPET = """        <a href="/base/dps-wp-installer" class="menu-item dps-wp-installer-link">
            <div class="icon-wrapper"><i class="fab fa-wordpress"></i></div>
            <span>WP Quick Install</span>
        </a>
"""

SITE_WORKSPACE_WP_TILE = """                <a class="cp-tile dps-wp-tile" href="/base/dps-wp-installer?domain={{ domain }}"><span class="cp-tile-ic"><i class="fab fa-wordpress"></i></span><span><div class="cp-tile-title">Install WordPress</div><div class="cp-tile-sub">WP Quick Install by DPS.MEDIA</div></span></a>
"""

LIST_WEBSITES_WP_BTN = """                                <a href="/base/dps-wp-installer?domain={$ web.domain $}" class="btn btn-outline btn-sm dps-wp-btn" title="WP Quick Install by DPS.MEDIA">
                                    <i class="fab fa-wordpress"></i> Install WP
                                </a>
"""

BASE_URLS_WP_BLOCK = """
# Modified by DPS CyberPanel Optimizer (GPL-3.0) - DPS WP Quick Installer routes
from . import dps_wp_installer
urlpatterns += [
    re_path(r'^dps-wp-installer$', dps_wp_installer.dps_wp_installer_page, name='dpsWpInstaller'),
    re_path(r'^dps-wp-install-run$', dps_wp_installer.dps_wp_install_run, name='dpsWpInstallRun'),
    re_path(r'^dps-wp-install-status$', dps_wp_installer.dps_wp_install_status, name='dpsWpInstallStatus'),
]
"""

TITLE_CLEANER_JS = """
    <!-- DPS.MEDIA Title Cleaner -->
    <script>
        document.addEventListener("DOMContentLoaded", function() {
            function cleanTitle() {
                var oldTitle = document.title;
                var newTitle = oldTitle.replace(/\\s*-\\s*CyberPanel/gi, '').replace(/CyberPanel/gi, 'DPS Portal');
                if (oldTitle !== newTitle) {
                    document.title = newTitle;
                }
            }
            cleanTitle();
            var observer = new MutationObserver(function() {
                cleanTitle();
            });
            var titleNode = document.querySelector('title');
            if (titleNode) {
                observer.observe(titleNode, { childList: true });
            }
        });
    </script>
</head>
"""


def resolve_repo_ref():
    """Resolve current main commit SHA to bypass raw.githubusercontent.com 300s CDN cache."""
    global _RESOLVED_REF
    if _RESOLVED_REF:
        return _RESOLVED_REF

    try:
        out = subprocess.check_output(
            ['git', 'ls-remote', REPO_GIT_URL, 'refs/heads/main'],
            stderr=subprocess.DEVNULL,
            timeout=5,
            text=True,
        ).strip()
        sha = out.split()[0] if out else ''
        if re.fullmatch(r'[0-9a-f]{40}', sha):
            _RESOLVED_REF = sha
            return _RESOLVED_REF
    except Exception:
        pass

    try:
        req = urllib.request.Request(
            'https://api.github.com/repos/hienhoceo-dpsmedia/cyberpanel-optimizer/commits/main',
            headers={
                'User-Agent': 'Mozilla/5.0',
                'Accept': 'application/vnd.github.sha',
            },
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            sha = response.read().decode('utf-8').strip()
            if re.fullmatch(r'[0-9a-f]{40}', sha):
                _RESOLVED_REF = sha
                return _RESOLVED_REF
    except Exception:
        pass

    _RESOLVED_REF = 'main'
    return _RESOLVED_REF


def fetch_repo_file(filename):
    """Fetch latest file from GitHub repo (by SHA) with fallback to local working copy."""
    ref = resolve_repo_ref()
    url = f"{REPO_RAW_ROOT}/{ref}/{filename}"
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as response:
            content = response.read().decode('utf-8')
            if content.strip():
                return content
    except Exception as e:
        print(f"  -> Notice: Failed to fetch online {filename} ({e}), checking local file...")

    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            return f.read()
    return ""


def backup_file_once(path):
    """Create a one-time .bak backup before modifying a CyberPanel file."""
    bak_path = path + ".bak"
    if os.path.exists(path) and not os.path.exists(bak_path):
        shutil.copy2(path, bak_path)
        print(f"  -> Backup created: {os.path.basename(bak_path)}")


def patch_base_urls_content(content):
    """Idempotently append DPS WP Quick Installer routes to baseTemplate/urls.py."""
    if 'dps_wp_installer' in content:
        return content, False
    updated = content.rstrip() + "\n" + BASE_URLS_WP_BLOCK
    return updated, True


def patch_index_template_content(content):
    """Patch baseTemplate/index.html: title, upsell cleanup, WP Quick Install link, cmdk."""
    updated = content
    updated = re.sub(
        r'<title>.*?</title>',
        '<title>{% block title %}DPS Portal{% endblock %}</title>',
        updated,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # Remove CyberPanel's gated WordPress upsell link
    wp_menu_pattern = r'<a\s+href="{% url \'ListWPSites\' %}"\s+class="menu-item">.*?</a>\s*'
    if re.search(wp_menu_pattern, updated, flags=re.DOTALL):
        updated = re.sub(
            wp_menu_pattern,
            '<!-- Modified by DPS Optimizer (GPL-3.0): replaced upsell WP menu -->\n',
            updated,
            flags=re.DOTALL,
        )

    # Insert our own WP Quick Install menu item right after Websites link
    if '/base/dps-wp-installer' not in updated:
        websites_pattern = r'(<a\s+href="{% url \'listWebsites\' %}"\s+class="menu-item">\s*.*?</a>\s*)'
        if re.search(websites_pattern, updated, flags=re.DOTALL):
            updated = re.sub(
                websites_pattern,
                r'\1' + BASE_WP_MENU_SNIPPET,
                updated,
                count=1,
                flags=re.DOTALL,
            )

    # Update Command Palette entry from ListWPSites -> WP Quick Install by DPS.MEDIA
    cmdk_wp_pattern = r"\{l:'(?:{% trans \"WordPress Sites\" %}|WP Quick Install)', h:'(?:{% url \"ListWPSites\" %}|/base/dps-wp-installer)',.*?\},"
    if re.search(cmdk_wp_pattern, updated):
        updated = re.sub(
            cmdk_wp_pattern,
            "{l:'WP Quick Install by DPS.MEDIA', h:'/base/dps-wp-installer', i:'fab fa-wordpress', g:'{% trans \"Sites\" %}'},",
            updated,
        )

    if '</head>' in updated and 'cleanTitle' not in updated:
        updated = updated.replace('</head>', TITLE_CLEANER_JS)

    return updated, (updated != content)


def patch_homepage_template_content(content):
    """Remove Recent SSH Logs upsell tab from homePage.html."""
    ssh_tab_pattern = r'<button\s+class="activity-tab"[^>]*id="tab-ssh-logs"[^>]*>.*?</button>\s*'
    if re.search(ssh_tab_pattern, content, flags=re.DOTALL):
        updated = re.sub(
            ssh_tab_pattern,
            '<!-- Modified by DPS Optimizer (GPL-3.0): tab-ssh-logs hidden -->\n',
            content,
            flags=re.DOTALL,
        )
        return updated, True
    return content, False


def patch_site_workspace_content(content):
    """Add Install WordPress tile to siteWorkspace.html Overview tab."""
    if '<div class="cp-tile-sub">WP-CLI Quick Installer</div>' in content:
        updated = content.replace(
            '<div class="cp-tile-sub">WP-CLI Quick Installer</div>',
            '<div class="cp-tile-sub">WP Quick Install by DPS.MEDIA</div>',
        )
        return updated, True
    if '/base/dps-wp-installer' in content:
        return content, False
    anchor = '<div class="cp-tab-panel active" data-panel="overview">\n            <div class="cp-tile-grid">'
    if anchor in content:
        updated = content.replace(anchor, anchor + "\n" + SITE_WORKSPACE_WP_TILE, 1)
        return updated, True
    # Fallback CRLF / whitespace match
    pattern = r'(<div\s+class="cp-tab-panel active"\s+data-panel="overview">\s*<div\s+class="cp-tile-grid">\s*)'
    if re.search(pattern, content):
        updated = re.sub(pattern, r'\1' + SITE_WORKSPACE_WP_TILE, content, count=1)
        return updated, True
    return content, False


def patch_website_settings_content(content):
    """Point Quick App Installer WordPress card in website.html to DPS WP Quick Installer."""
    updated = content
    old_href = 'href="{$ wordPressInstallURL $}" class="app-card wordpress"'
    new_href = 'href="/base/dps-wp-installer?domain={{ domain }}" class="app-card wordpress dps-wp-card"'
    if old_href in updated:
        updated = updated.replace(old_href, new_href, 1)
    updated = updated.replace(
        '{% trans "The world\'s most popular CMS with CyberEdge Cache installed by default" %}',
        'WP Quick Install by DPS.MEDIA — Cài đặt WordPress &amp; tự động tạo MySQL Database',
        1,
    )
    updated = updated.replace(
        'Cài đặt WordPress nhanh với WP-CLI &amp; tự động tạo MySQL Database',
        'WP Quick Install by DPS.MEDIA — Cài đặt WordPress &amp; tự động tạo MySQL Database',
        1,
    )
    if 'href="/base/dps-wp-installer?domain={{ domain }}" class="app-card wordpress dps-wp-card"' in updated:
        updated = updated.replace('<span class="feature-tag">CyberEdge</span>', '<span class="feature-tag">DPS.MEDIA</span>', 1)
        updated = updated.replace('<span class="feature-tag">WP-CLI</span>', '<span class="feature-tag">DPS.MEDIA</span>', 1)
    if '</head>' in updated and 'cleanTitle' not in updated:
        updated = updated.replace('</head>', TITLE_CLEANER_JS)
    return updated, (updated != content)


def patch_list_websites_content(content):
    """Add Install WP quick action button on each site row in listWebsites.html."""
    if 'title="Install WordPress (WP-CLI)"' in content:
        updated = content.replace(
            'title="Install WordPress (WP-CLI)"',
            'title="WP Quick Install by DPS.MEDIA"',
        )
        return updated, True
    if '/base/dps-wp-installer' in content:
        return content, False
    settings_pattern = r'(<a\s+href="/websites/\{\$ web\.domain \$\}"\s+class="btn btn-outline btn-sm"[^>]*>\s*Settings\s*</a>\s*)'
    if re.search(settings_pattern, content, flags=re.DOTALL):
        updated = re.sub(settings_pattern, r'\1' + LIST_WEBSITES_WP_BTN, content, count=1, flags=re.DOTALL)
        return updated, True
    return content, False


def patch_file_manager_content(content, replacement_title):
    """Patch FileManager templates with title and DPS CSS."""
    updated = re.sub(
        r'<title>.*?</title>',
        replacement_title,
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if '</head>' in updated and 'cleanTitle' not in updated:
        updated = updated.replace('</head>', TITLE_CLEANER_JS)
    if 'dps_design.css' not in updated and '</head>' in updated:
        css_inject = """
    <!-- DPS.MEDIA Custom File Manager Design -->
    <link rel="stylesheet" href="{% static 'baseTemplate/css/dps_design.css' %}">
</head>
"""
        updated = updated.replace('</head>', css_inject)
    return updated, (updated != content)


def apply_patch_to_file(path, patch_fn):
    """Safely back up and apply a pure content-patching function to a file."""
    if not os.path.exists(path):
        print(f"  -> Template/file not found: {path}")
        return False
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
        backup_file_once(path)
        updated, changed = patch_fn(content)
        if changed:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(updated)
            print(f"  -> Updated: {os.path.basename(path)}")
        else:
            print(f"  -> Already up to date: {os.path.basename(path)}")
        return changed
    except Exception as e:
        print(f"  -> Error patching {os.path.basename(path)}: {e}")
        return False


def is_unmodified_default_index(html):
    """Return True only for untouched CyberPanel/generic/DPS placeholder pages."""
    text = html or ''
    if '<!-- DPS-DEFAULT-LANDING-PAGE -->' in text:
        return True
    if 'class="server-message"' in text and 'CyberPanel Installed' in text:
        return True
    if '<title>Website Under Construction</title>' in text and 'public_html directory' in text:
        return True
    return False


def should_replace_default_index(site_dir, existing_html):
    """Only replace index.html when no live PHP/WP app exists and index.html is a known placeholder."""
    if not site_dir or not os.path.isdir(site_dir):
        return False
    for live_marker in ('index.php', 'wp-config.php'):
        if os.path.exists(os.path.join(site_dir, live_marker)):
            return False
    return is_unmodified_default_index(existing_html)


def update_unmodified_default_sites(default_html, candidate_dirs):
    """Overwrite untouched default placeholder index.html files across site document roots."""
    updated_paths = []
    seen = set()
    for raw_dir in candidate_dirs:
        if not raw_dir:
            continue
        site_dir = os.path.normpath(raw_dir)
        if site_dir in seen:
            continue
        seen.add(site_dir)
        index_path = os.path.join(site_dir, 'index.html')
        if not os.path.isfile(index_path):
            continue
        try:
            with open(index_path, 'r', encoding='utf-8', errors='replace') as f:
                current = f.read()
            if current == default_html:
                continue
            if not should_replace_default_index(site_dir, current):
                continue
            st = os.stat(index_path)
            with open(index_path, 'w', encoding='utf-8') as f:
                f.write(default_html)
            os.chmod(index_path, 0o644)
            if hasattr(os, 'geteuid') and os.geteuid() == 0:
                os.chown(index_path, st.st_uid, st.st_gid)
            updated_paths.append(index_path)
        except Exception as e:
            print(f"  -> Notice updating {index_path}: {e}")
    return updated_paths


def main():
    print("==========================================")
    print("  DPS.MEDIA CyberPanel Design & Fix Tool  ")
    print("  CyberPanel 3.0 & Evergreen Compatible   ")
    print("==========================================")

    # 1. Patch views.py if needed (for older CyberPanel 2.x releases)
    views_path = '/usr/local/CyberCP/baseTemplate/views.py'
    if os.path.exists(views_path):
        print("[1/8] Checking and patching views.py...")
        try:
            with open(views_path, 'r', encoding='utf-8') as f:
                content = f.read()

            if "themeCatalog" in content or "headers={'User-Agent': 'CyberPanel'}" in content:
                print("  -> views.py is already compatible.")
            else:
                backup_file_once(views_path)
                old_pattern = r'sha_url = "https://api\.github\.com/repos/usmannasir/CyberPanel-Themes/commits".*?finalData\[\'tree\'\]\.append\(fres\.json\(\)\[\'tree\'\]\[i\]\[\'path\'\]\)'
                new_code = """    finalData['tree'] = []
    try:
        sha_url = "https://api.github.com/repos/usmannasir/CyberPanel-Themes/commits"
        sha_res = requests.get(sha_url, headers={'User-Agent': 'CyberPanel'}, timeout=5)
        if sha_res.status_code == 200 and isinstance(sha_res.json(), list) and len(sha_res.json()) > 0:
            sha = sha_res.json()[0]['sha']
            l = "https://api.github.com/repos/usmannasir/CyberPanel-Themes/git/trees/%s" % sha
            fres = requests.get(l, headers={'User-Agent': 'CyberPanel'}, timeout=5)
            if fres.status_code == 200 and 'tree' in fres.json():
                for item in fres.json()['tree']:
                    if item.get('type') == "tree":
                        finalData['tree'].append(item.get('path'))
    except Exception:
        pass"""
                if re.search(old_pattern, content, flags=re.DOTALL):
                    content = re.sub(old_pattern, new_code, content, flags=re.DOTALL)
                    with open(views_path, 'w', encoding='utf-8') as f:
                        f.write(content)
                    print("  -> Patched views.py successfully!")
                else:
                    print("  -> Pattern not matched, views.py left intact.")
        except Exception as e:
            print(f"  -> Notice checking views.py: {e}")

    # 2. Overwrite CyberPanel 3.0 Brand SVG Assets with DPS.MEDIA SVGs
    brand_dir = '/usr/local/CyberCP/baseTemplate/static/baseTemplate/brand'
    if os.path.exists(brand_dir):
        print("[2/8] Deploying DPS.MEDIA brand vector assets (CyberPanel 3.0)...")
        svg_logo_light = """<svg xmlns="http://www.w3.org/2000/svg" width="196.19" height="73.4" viewBox="0 0 196.19 73.4" role="img" aria-label="DPS.MEDIA"><defs><style>.cls-1{fill:#30b560;stroke-width:0px;}.cls-2{fill:#151577;stroke-width:0px;}</style></defs><g><path class="cls-2" d="M169.72,2.27c3.67-2.04,8.02-2.46,12.16-2.2,4.9.35,9.75,1.81,13.92,4.37-1.32,2.78-2.67,5.54-3.98,8.32-3.83-2.19-8.09-3.87-12.53-4.26-1.61-.05-3.78.22-4.4,1.95-.59,1.82,1.01,3.34,2.56,3.99,3.66,1.51,7.6,2.24,11.25,3.8,2.25.85,4.19,2.42,5.56,4.36,1.6,2.38,1.76,5.4,1.38,8.15-.54,3.55-3.14,6.56-6.37,8.09-3.98,1.93-8.56,2.26-12.92,1.8-5.48-.68-10.86-2.73-15.12-6.22,1.36-2.71,2.76-5.4,4.07-8.13,3.37,2.86,7.48,4.86,11.82,5.78,2.13.37,4.55.56,6.45-.65,1.63-1.01,1.59-3.56.1-4.66-2.06-1.65-4.81-1.98-7.26-2.76-3.69-1.13-7.78-2.11-10.38-5.15-2.16-2.3-2.56-5.67-2.12-8.66.48-3.37,2.79-6.31,5.79-7.9Z"></path><path class="cls-2" d="M82.28.8c5.99,0,11.98,0,17.98,0,4.79.07,9.65,1.45,13.44,4.4,3.57,2.75,6,6.86,6.76,11.25.99,5.53,0,11.6-3.57,16.1-3.79,4.94-10.14,7.43-16.3,7.63-6.1,0-12.21,0-18.32,0,0-13.13,0-26.26,0-39.38M92.79,9.26c0,7.51,0,15.02,0,22.54,2.38,0,4.76,0,7.14,0,2.65.06,5.33-1.02,7.13-2.94,2.11-2.2,3.04-5.31,3-8.3.04-2.89-.91-5.86-2.91-8.02-1.88-2.09-4.72-3.3-7.55-3.28-2.27,0-4.54,0-6.8,0Z"></path><path class="cls-2" d="M125.32.8c4.6,0,9.19,0,13.79,0,3.12.03,6.29-.2,9.35.56,3.52.75,6.86,2.76,8.72,5.86,2.07,3.52,2.19,7.84,1.37,11.73-.86,4.01-3.81,7.49-7.68,9-4.76,1.95-10.01,1.27-15.02,1.4,0,3.61,0,7.22,0,10.83h-10.52c0-13.13,0-26.26,0-39.38M135.83,9.03c0,4,0,8.01,0,12.02,2.38,0,4.76,0,7.14,0,2.01-.05,4.14-.88,5.2-2.65,1.01-1.78,1.09-4.01.39-5.91-.71-1.89-2.66-3.08-4.63-3.3-2.69-.26-5.4-.11-8.1-.15Z"></path><path class="cls-2" d="M82.13,73.16v-27.82h7.82l6.35,14.32,6.54-14.32h7.56v27.82h-5.71v-18.95l-5.71,12.44h-5.38l-5.75-12.52v19.02h-5.71Z"></path><path class="cls-2" d="M112.85,73.16v-27.82h19.17v5.04h-13.38v6.24h11.65v4.85h-11.65v6.65h13.57v5.04h-19.36Z"></path><path class="cls-2" d="M134.67,73.16v-27.82h10.53c2.26,0,4.24.39,5.96,1.18,1.72.79,3.14,1.85,4.27,3.18,1.13,1.33,1.98,2.82,2.56,4.47.58,1.65.86,3.35.86,5.07s-.29,3.42-.86,5.07c-.58,1.65-1.43,3.15-2.56,4.47-1.13,1.33-2.55,2.39-4.27,3.18-1.72.79-3.7,1.18-5.96,1.18h-10.53ZM144.93,50.42h-4.47v17.59h4.47c1.83,0,3.34-.43,4.53-1.28,1.19-.85,2.08-1.95,2.67-3.31.59-1.35.88-2.76.88-4.21s-.29-2.85-.88-4.19c-.59-1.34-1.48-2.44-2.67-3.31-1.19-.86-2.7-1.3-4.53-1.3Z"></path><path class="cls-2" d="M161.29,73.16v-27.82h5.79v27.82h-5.79Z"></path><path class="cls-2" d="M169.53,73.16l9.47-27.82h7.71l9.47,27.82h-6.09l-1.77-5.45h-10.9l-1.8,5.45h-6.09ZM179.05,62.67h7.67l-3.83-11.62-3.83,11.62Z"></path></g><path class="cls-1" d="M38.36,1.15c10.06,0,20.13,0,30.19,0,1.83-.07,3.48,1.57,3.42,3.41,0,10.07,0,20.11,0,30.18-6.28-.01-11.87-.02-18.15,0,0-3.4,0-6.9,0-10.31,2.94.02,5.21,0,8.15,0-.01-4.41,0-8.68,0-13.09-4.42,0-8.84-.02-13.25,0,.02,12.79,0,25.57,0,38.35-3.45,0-6.9,0-10.36,0-.01-16.18.01-32.36-.01-48.54Z"></path><path class="cls-2" d="M0,4.55C-.04,2.74,1.56,1.11,3.37,1.15c9.97,0,19.93,0,29.9,0,0,6.33,0,11.9,0,18.24h-10.01c0-2.94,0-5.12,0-8.06-4.36,0-8.72,0-13.08,0,0,4.41,0,8.68,0,13.1,2.94,0,5.01.01,7.95,0,0,3.4,0,6.78,0,10.18-6.33-.02-11.8,0-18.13,0C0,24.53,0,14.61,0,4.55Z"></path><path class="cls-2" d="M53.82,39.78c6.28,0,11.88,0,18.16,0,0,10.1,0,20.19,0,30.28.02,1.79-1.6,3.36-3.39,3.32-10.07,0-20.15,0-30.22,0,0-6.28,0-12.43,0-18.71,3.45,0,6.9.01,10.35,0,0,2.89,0,5.64,0,8.53,4.42,0,8.83,0,13.25,0-.01-4.3,0-9.24,0-13.53-2.94,0-5.2-.01-8.14.01-.01-3.51,0-6.38,0-9.89Z"></path><path class="cls-1" d="M23.27,24.43c3.33.02,6.66.02,10,0,.01,16.08,0,32.89,0,48.97-9.96-.03-19.93,0-29.89-.02-1.78.03-3.38-1.55-3.36-3.33-.02-10.09,0-20.18,0-30.27,6.34,0,11.8,0,18.14,0-.01,3.51,0,6.34-.01,9.85-2.94-.03-5,0-7.94-.01,0,4.3,0,9.28,0,13.58,4.36,0,8.73,0,13.09,0-.02-12.68-.01-26.09,0-38.76Z"></path></g></svg>"""
        svg_logo_dark = svg_logo_light.replace('fill:#151577', 'fill:#ffffff')
        svg_symbol = """<svg xmlns="http://www.w3.org/2000/svg" width="74" height="74" viewBox="0 0 74 74" role="img" aria-label="DPS.MEDIA"><defs><style>.cls-1{fill:#30b560;stroke-width:0px;}.cls-2{fill:#151577;stroke-width:0px;}</style></defs><g><path class="cls-1" d="M38.36,1.15c10.06,0,20.13,0,30.19,0,1.83-.07,3.48,1.57,3.42,3.41,0,10.07,0,20.11,0,30.18-6.28-.01-11.87-.02-18.15,0,0-3.4,0-6.9,0-10.31,2.94.02,5.21,0,8.15,0-.01-4.41,0-8.68,0-13.09-4.42,0-8.84-.02-13.25,0,.02,12.79,0,25.57,0,38.35-3.45,0-6.9,0-10.36,0-.01-16.18.01-32.36-.01-48.54Z"></path><path class="cls-2" d="M0,4.55C-.04,2.74,1.56,1.11,3.37,1.15c9.97,0,19.93,0,29.9,0,0,6.33,0,11.9,0,18.24h-10.01c0-2.94,0-5.12,0-8.06-4.36,0-8.72,0-13.08,0,0,4.41,0,8.68,0,13.1,2.94,0,5.01.01,7.95,0,0,3.4,0,6.78,0,10.18-6.33-.02-11.8,0-18.13,0C0,24.53,0,14.61,0,4.55Z"></path><path class="cls-2" d="M53.82,39.78c6.28,0,11.88,0,18.16,0,0,10.1,0,20.19,0,30.28.02,1.79-1.6,3.36-3.39,3.32-10.07,0-20.15,0-30.22,0,0-6.28,0-12.43,0-18.71,3.45,0,6.9.01,10.35,0,0,2.89,0,5.64,0,8.53,4.42,0,8.83,0,13.25,0-.01-4.3,0-9.24,0-13.53-2.94,0-5.2-.01-8.14.01-.01-3.51,0-6.38,0-9.89Z"></path><path class="cls-1" d="M23.27,24.43c3.33.02,6.66.02,10,0,.01,16.08,0,32.89,0,48.97-9.96-.03-19.93,0-29.89-.02-1.78.03-3.38-1.55-3.36-3.33-.02-10.09,0-20.18,0-30.27,6.34,0,11.8,0,18.14,0-.01,3.51,0,6.34-.01,9.85-2.94-.03-5,0-7.94-.01,0,4.3,0,9.28,0,13.58,4.36,0,8.73,0,13.09,0-.02-12.68-.01-26.09,0-38.76Z"></path></g></svg>"""
        svg_symbol_dark = svg_symbol.replace('fill:#151577', 'fill:#ffffff')

        brand_files = [
            ('cyberpanel-logo.svg', svg_logo_light),
            ('cyberpanel-logo-reverse.svg', svg_logo_dark),
            ('cyberpanel-symbol.svg', svg_symbol),
            ('cyberpanel-symbol-reverse.svg', svg_symbol_dark),
            ('favicon.svg', svg_symbol),
        ]
        for fname, svg_data in brand_files:
            target_file = os.path.join(brand_dir, fname)
            backup_file_once(target_file)
            with open(target_file, 'w', encoding='utf-8') as f:
                f.write(svg_data)
            print(f"  -> Deployed SVG brand asset: {fname}")

    # 3. Update Database with Custom CSS & Write Local Static CSS File
    print("[3/8] Fetching and applying DPS Design CSS...")
    css_content = fetch_repo_file('dps_design.css')
    css_content_clean = re.sub(r'[^\x00-\x7F]+', '', css_content)

    static_css_dir = '/usr/local/CyberCP/baseTemplate/static/baseTemplate/css'
    if os.path.exists(static_css_dir):
        dps_static_css = os.path.join(static_css_dir, 'dps_design.css')
        with open(dps_static_css, 'w', encoding='utf-8') as f:
            f.write(css_content_clean)
        print(f"  -> Saved static CSS to {dps_static_css}")

    sys.path.append('/usr/local/CyberCP')
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'CyberCP.settings')

    try:
        import django
        django.setup()
        from baseTemplate.models import CyberPanelCosmetic

        cosmetic, _ = CyberPanelCosmetic.objects.get_or_create(pk=1)
        cosmetic.MainDashboardCSS = css_content_clean.strip()
        cosmetic.save()
        print("  -> Custom CSS applied to CyberPanel Database successfully!")
    except Exception as e:
        print(f"  -> Error updating database: {e}")
        sys.exit(1)

    # 4. Deploy Custom DPS Shield Login Template
    login_template_path = '/usr/local/CyberCP/loginSystem/templates/loginSystem/login.html'
    if os.path.exists(os.path.dirname(login_template_path)):
        print("[4/8] Deploying DPS Shield Login Template...")
        login_html_content = fetch_repo_file('login.html')
        if login_html_content.strip():
            backup_file_once(login_template_path)
            with open(login_template_path, 'w', encoding='utf-8') as f:
                f.write(login_html_content)
            print("  -> Deployed DPS Shield Login Template successfully!")
        else:
            print("  -> Warning: login.html content is empty, skipping.")

    # 5. Deploy Standalone DPS WP Quick Installer (WP-CLI)
    base_dir = '/usr/local/CyberCP/baseTemplate'
    if os.path.exists(base_dir):
        print("[5/8] Deploying DPS WP Quick Installer (WP-CLI)...")
        wp_py = fetch_repo_file('dps_wp_installer.py')
        wp_html = fetch_repo_file('dps_wp_installer.html')
        if wp_py.strip() and wp_html.strip():
            with open(os.path.join(base_dir, 'dps_wp_installer.py'), 'w', encoding='utf-8') as f:
                f.write(wp_py)
            tpl_dest = os.path.join(base_dir, 'templates', 'baseTemplate', 'dps_wp_installer.html')
            with open(tpl_dest, 'w', encoding='utf-8') as f:
                f.write(wp_html)
            apply_patch_to_file(os.path.join(base_dir, 'urls.py'), patch_base_urls_content)
            print("  -> DPS WP Quick Installer deployed successfully!")
        else:
            print("  -> Warning: Could not fetch dps_wp_installer files, skipping.")

    # 6. White-Label HTML Templates & Wire Quick Install UI Buttons
    print("[6/8] Patching CyberPanel HTML templates...")
    apply_patch_to_file(
        '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/index.html',
        patch_index_template_content,
    )
    apply_patch_to_file(
        '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/homePage.html',
        patch_homepage_template_content,
    )
    apply_patch_to_file(
        '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/siteWorkspace.html',
        patch_site_workspace_content,
    )
    apply_patch_to_file(
        '/usr/local/CyberCP/websiteFunctions/templates/websiteFunctions/website.html',
        patch_website_settings_content,
    )
    apply_patch_to_file(
        '/usr/local/CyberCP/websiteFunctions/templates/websiteFunctions/listWebsites.html',
        patch_list_websites_content,
    )
    apply_patch_to_file(
        '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/FileManager.html',
        lambda c: patch_file_manager_content(c, '<title>{% trans "File Manager" %} - DPS Portal</title>'),
    )
    apply_patch_to_file(
        '/usr/local/CyberCP/filemanager/templates/filemanager/index.html',
        lambda c: patch_file_manager_content(c, '<title>{% trans "File Manager" %} - DPS Portal</title>'),
    )

    # 7. Branded DPS.MEDIA Default Landing Pages & Templates
    default_html_dir = '/usr/local/lsws/DEFAULT/html'
    template_index_path = '/usr/local/CyberCP/index.html'
    default_page_html = fetch_repo_file('default_page.html')

    if default_page_html.strip():
        print("[7/8] Applying DPS.MEDIA default landing pages...")
        if os.path.exists(default_html_dir):
            try:
                index_php = os.path.join(default_html_dir, 'index.php')
                index_html = os.path.join(default_html_dir, 'index.html')
                backup_file_once(index_php)
                if os.path.exists(index_php):
                    os.remove(index_php)
                    print("  -> Removed default index.php")
                with open(index_html, 'w', encoding='utf-8') as f:
                    f.write(default_page_html)
                print("  -> Branded DPS index.html written in default OLS directory")
            except Exception as e:
                print(f"  -> Error overwriting OLS landing page: {e}")

        if os.path.exists(template_index_path):
            try:
                backup_file_once(template_index_path)
                with open(template_index_path, 'w', encoding='utf-8') as f:
                    f.write(default_page_html)
                print("  -> Overwrote CyberPanel website template index.html with DPS design")
            except Exception as e:
                print(f"  -> Error overwriting default template index.html: {e}")

        candidate_dirs = []
        try:
            import glob
            candidate_dirs.extend(glob.glob('/home/*/public_html'))
            from websiteFunctions.models import ChildDomains, Websites
            for site in Websites.objects.all():
                candidate_dirs.append(f'/home/{site.domain}/public_html')
            for child in ChildDomains.objects.all():
                if child.path:
                    candidate_dirs.append(child.path)
        except Exception as e:
            print(f"  -> Notice collecting site directories: {e}")

        replaced = update_unmodified_default_sites(default_page_html, candidate_dirs)
        print(f"  -> Updated {len(replaced)} unmodified existing site placeholder page(s).")
    else:
        print("[7/8] Warning: default_page.html content is empty, skipping landing pages.")

    # 8. Restart CyberPanel Service
    print("[8/8] Restarting CyberPanel Service (lscpd)...")
    os.system("systemctl restart lscpd")
    print("==========================================")
    print("  SUCCESS! CyberPanel design applied.     ")
    print("==========================================")


if __name__ == '__main__':
    main()
