import os
import sys
import re
import time
import urllib.request
import shutil

print("==========================================")
print("  DPS.MEDIA CyberPanel Design & Fix Tool  ")
print("  CyberPanel 3.0 & Evergreen Compatible   ")
print("==========================================")

VIEWS_PATH = '/usr/local/CyberCP/baseTemplate/views.py'

# 1. Patch views.py if needed (for older CyberPanel 2.x releases)
if os.path.exists(VIEWS_PATH):
    print("[1/7] Checking and patching views.py...")
    try:
        with open(VIEWS_PATH, 'r', encoding='utf-8') as f:
            content = f.read()

        if "themeCatalog" in content or "headers={'User-Agent': 'CyberPanel'}" in content:
            print("  -> views.py is already compatible.")
        else:
            os.system(f"cp {VIEWS_PATH} {VIEWS_PATH}.bak")
            print("  -> Backup created: views.py.bak")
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
                with open(VIEWS_PATH, 'w', encoding='utf-8') as f:
                    f.write(content)
                print("  -> Patched views.py successfully!")
            else:
                print("  -> Pattern not matched, views.py left intact.")
    except Exception as e:
        print(f"  -> Notice checking views.py: {e}")

# 2. Overwrite CyberPanel 3.0 Brand SVG Assets with DPS.MEDIA SVGs
BRAND_DIR = '/usr/local/CyberCP/baseTemplate/static/baseTemplate/brand'
if os.path.exists(BRAND_DIR):
    print("[2/7] Deploying DPS.MEDIA brand vector assets (CyberPanel 3.0)...")
    
    SVG_LOGO_LIGHT = """<svg xmlns="http://www.w3.org/2000/svg" width="196.19" height="73.4" viewBox="0 0 196.19 73.4" role="img" aria-label="DPS.MEDIA"><defs><style>.cls-1{fill:#30b560;stroke-width:0px;}.cls-2{fill:#151577;stroke-width:0px;}</style></defs><g><path class="cls-2" d="M169.72,2.27c3.67-2.04,8.02-2.46,12.16-2.2,4.9.35,9.75,1.81,13.92,4.37-1.32,2.78-2.67,5.54-3.98,8.32-3.83-2.19-8.09-3.87-12.53-4.26-1.61-.05-3.78.22-4.4,1.95-.59,1.82,1.01,3.34,2.56,3.99,3.66,1.51,7.6,2.24,11.25,3.8,2.25.85,4.19,2.42,5.56,4.36,1.6,2.38,1.76,5.4,1.38,8.15-.54,3.55-3.14,6.56-6.37,8.09-3.98,1.93-8.56,2.26-12.92,1.8-5.48-.68-10.86-2.73-15.12-6.22,1.36-2.71,2.76-5.4,4.07-8.13,3.37,2.86,7.48,4.86,11.82,5.78,2.13.37,4.55.56,6.45-.65,1.63-1.01,1.59-3.56.1-4.66-2.06-1.65-4.81-1.98-7.26-2.76-3.69-1.13-7.78-2.11-10.38-5.15-2.16-2.3-2.56-5.67-2.12-8.66.48-3.37,2.79-6.31,5.79-7.9Z"></path><path class="cls-2" d="M82.28.8c5.99,0,11.98,0,17.98,0,4.79.07,9.65,1.45,13.44,4.4,3.57,2.75,6,6.86,6.76,11.25.99,5.53,0,11.6-3.57,16.1-3.79,4.94-10.14,7.43-16.3,7.63-6.1,0-12.21,0-18.32,0,0-13.13,0-26.26,0-39.38M92.79,9.26c0,7.51,0,15.02,0,22.54,2.38,0,4.76,0,7.14,0,2.65.06,5.33-1.02,7.13-2.94,2.11-2.2,3.04-5.31,3-8.3.04-2.89-.91-5.86-2.91-8.02-1.88-2.09-4.72-3.3-7.55-3.28-2.27,0-4.54,0-6.8,0Z"></path><path class="cls-2" d="M125.32.8c4.6,0,9.19,0,13.79,0,3.12.03,6.29-.2,9.35.56,3.52.75,6.86,2.76,8.72,5.86,2.07,3.52,2.19,7.84,1.37,11.73-.86,4.01-3.81,7.49-7.68,9-4.76,1.95-10.01,1.27-15.02,1.4,0,3.61,0,7.22,0,10.83h-10.52c0-13.13,0-26.26,0-39.38M135.83,9.03c0,4,0,8.01,0,12.02,2.38,0,4.76,0,7.14,0,2.01-.05,4.14-.88,5.2-2.65,1.01-1.78,1.09-4.01.39-5.91-.71-1.89-2.66-3.08-4.63-3.3-2.69-.26-5.4-.11-8.1-.15Z"></path><path class="cls-2" d="M82.13,73.16v-27.82h7.82l6.35,14.32,6.54-14.32h7.56v27.82h-5.71v-18.95l-5.71,12.44h-5.38l-5.75-12.52v19.02h-5.71Z"></path><path class="cls-2" d="M112.85,73.16v-27.82h19.17v5.04h-13.38v6.24h11.65v4.85h-11.65v6.65h13.57v5.04h-19.36Z"></path><path class="cls-2" d="M134.67,73.16v-27.82h10.53c2.26,0,4.24.39,5.96,1.18,1.72.79,3.14,1.85,4.27,3.18,1.13,1.33,1.98,2.82,2.56,4.47.58,1.65.86,3.35.86,5.07s-.29,3.42-.86,5.07c-.58,1.65-1.43,3.15-2.56,4.47-1.13,1.33-2.55,2.39-4.27,3.18-1.72.79-3.7,1.18-5.96,1.18h-10.53ZM144.93,50.42h-4.47v17.59h4.47c1.83,0,3.34-.43,4.53-1.28,1.19-.85,2.08-1.95,2.67-3.31.59-1.35.88-2.76.88-4.21s-.29-2.85-.88-4.19c-.59-1.34-1.48-2.44-2.67-3.31-1.19-.86-2.7-1.3-4.53-1.3Z"></path><path class="cls-2" d="M161.29,73.16v-27.82h5.79v27.82h-5.79Z"></path><path class="cls-2" d="M169.53,73.16l9.47-27.82h7.71l9.47,27.82h-6.09l-1.77-5.45h-10.9l-1.8,5.45h-6.09ZM179.05,62.67h7.67l-3.83-11.62-3.83,11.62Z"></path></g><path class="cls-1" d="M38.36,1.15c10.06,0,20.13,0,30.19,0,1.83-.07,3.48,1.57,3.42,3.41,0,10.07,0,20.11,0,30.18-6.28-.01-11.87-.02-18.15,0,0-3.4,0-6.9,0-10.31,2.94.02,5.21,0,8.15,0-.01-4.41,0-8.68,0-13.09-4.42,0-8.84-.02-13.25,0,.02,12.79,0,25.57,0,38.35-3.45,0-6.9,0-10.36,0-.01-16.18.01-32.36-.01-48.54Z"></path><path class="cls-2" d="M0,4.55C-.04,2.74,1.56,1.11,3.37,1.15c9.97,0,19.93,0,29.9,0,0,6.33,0,11.9,0,18.24h-10.01c0-2.94,0-5.12,0-8.06-4.36,0-8.72,0-13.08,0,0,4.41,0,8.68,0,13.1,2.94,0,5.01.01,7.95,0,0,3.4,0,6.78,0,10.18-6.33-.02-11.8,0-18.13,0C0,24.53,0,14.61,0,4.55Z"></path><path class="cls-2" d="M53.82,39.78c6.28,0,11.88,0,18.16,0,0,10.1,0,20.19,0,30.28.02,1.79-1.6,3.36-3.39,3.32-10.07,0-20.15,0-30.22,0,0-6.28,0-12.43,0-18.71,3.45,0,6.9.01,10.35,0,0,2.89,0,5.64,0,8.53,4.42,0,8.83,0,13.25,0-.01-4.3,0-9.24,0-13.53-2.94,0-5.2-.01-8.14.01-.01-3.51,0-6.38,0-9.89Z"></path><path class="cls-1" d="M23.27,24.43c3.33.02,6.66.02,10,0,.01,16.08,0,32.89,0,48.97-9.96-.03-19.93,0-29.89-.02-1.78.03-3.38-1.55-3.36-3.33-.02-10.09,0-20.18,0-30.27,6.34,0,11.8,0,18.14,0-.01,3.51,0,6.34-.01,9.85-2.94-.03-5,0-7.94-.01,0,4.3,0,9.28,0,13.58,4.36,0,8.73,0,13.09,0-.02-12.68-.01-26.09,0-38.76Z"></path></g></svg>"""

    SVG_LOGO_DARK = SVG_LOGO_LIGHT.replace('fill:#151577', 'fill:#ffffff')

    SVG_SYMBOL = """<svg xmlns="http://www.w3.org/2000/svg" width="74" height="74" viewBox="0 0 74 74" role="img" aria-label="DPS.MEDIA"><defs><style>.cls-1{fill:#30b560;stroke-width:0px;}.cls-2{fill:#151577;stroke-width:0px;}</style></defs><g><path class="cls-1" d="M38.36,1.15c10.06,0,20.13,0,30.19,0,1.83-.07,3.48,1.57,3.42,3.41,0,10.07,0,20.11,0,30.18-6.28-.01-11.87-.02-18.15,0,0-3.4,0-6.9,0-10.31,2.94.02,5.21,0,8.15,0-.01-4.41,0-8.68,0-13.09-4.42,0-8.84-.02-13.25,0,.02,12.79,0,25.57,0,38.35-3.45,0-6.9,0-10.36,0-.01-16.18.01-32.36-.01-48.54Z"></path><path class="cls-2" d="M0,4.55C-.04,2.74,1.56,1.11,3.37,1.15c9.97,0,19.93,0,29.9,0,0,6.33,0,11.9,0,18.24h-10.01c0-2.94,0-5.12,0-8.06-4.36,0-8.72,0-13.08,0,0,4.41,0,8.68,0,13.1,2.94,0,5.01.01,7.95,0,0,3.4,0,6.78,0,10.18-6.33-.02-11.8,0-18.13,0C0,24.53,0,14.61,0,4.55Z"></path><path class="cls-2" d="M53.82,39.78c6.28,0,11.88,0,18.16,0,0,10.1,0,20.19,0,30.28.02,1.79-1.6,3.36-3.39,3.32-10.07,0-20.15,0-30.22,0,0-6.28,0-12.43,0-18.71,3.45,0,6.9.01,10.35,0,0,2.89,0,5.64,0,8.53,4.42,0,8.83,0,13.25,0-.01-4.3,0-9.24,0-13.53-2.94,0-5.2-.01-8.14.01-.01-3.51,0-6.38,0-9.89Z"></path><path class="cls-1" d="M23.27,24.43c3.33.02,6.66.02,10,0,.01,16.08,0,32.89,0,48.97-9.96-.03-19.93,0-29.89-.02-1.78.03-3.38-1.55-3.36-3.33-.02-10.09,0-20.18,0-30.27,6.34,0,11.8,0,18.14,0-.01,3.51,0,6.34-.01,9.85-2.94-.03-5,0-7.94-.01,0,4.3,0,9.28,0,13.58,4.36,0,8.73,0,13.09,0-.02-12.68-.01-26.09,0-38.76Z"></path></g></svg>"""

    SVG_SYMBOL_DARK = SVG_SYMBOL.replace('fill:#151577', 'fill:#ffffff')

    BRAND_FILES = [
        ('cyberpanel-logo.svg', SVG_LOGO_LIGHT),
        ('cyberpanel-logo-reverse.svg', SVG_LOGO_DARK),
        ('cyberpanel-symbol.svg', SVG_SYMBOL),
        ('cyberpanel-symbol-reverse.svg', SVG_SYMBOL_DARK),
        ('favicon.svg', SVG_SYMBOL)
    ]

    for fname, svg_data in BRAND_FILES:
        target_file = os.path.join(BRAND_DIR, fname)
        bak_file = target_file + '.bak'
        if os.path.exists(target_file) and not os.path.exists(bak_file):
            shutil.copy2(target_file, bak_file)
        with open(target_file, 'w', encoding='utf-8') as f:
            f.write(svg_data)
        print(f"  -> Deployed SVG brand asset: {fname}")

# 3. Update Database with Custom CSS & Write Local Static CSS File
print("[3/7] Fetching and applying DPS Design CSS...")

CSS_URL = f"https://raw.githubusercontent.com/hienhoceo-dpsmedia/cyberpanel-optimizer/main/dps_design.css?v={int(time.time())}"

try:
    req = urllib.request.Request(CSS_URL, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as response:
        css_content = response.read().decode('utf-8')
except Exception as e:
    print(f"  -> Warning: Failed to fetch online CSS ({e}), using local file if available...")
    css_content = ""

# If online fetch fails, check if local dps_design.css exists
if not css_content.strip() and os.path.exists('dps_design.css'):
    with open('dps_design.css', 'r', encoding='utf-8') as f:
        css_content = f.read()

# Strip non-ASCII characters to prevent MySQL 1366 error
css_content_clean = re.sub(r'[^\x00-\x7F]+', '', css_content)

# Write static file copy for direct inclusion
STATIC_CSS_DIR = '/usr/local/CyberCP/baseTemplate/static/baseTemplate/css'
if os.path.exists(STATIC_CSS_DIR):
    dps_static_css = os.path.join(STATIC_CSS_DIR, 'dps_design.css')
    with open(dps_static_css, 'w', encoding='utf-8') as f:
        f.write(css_content_clean)
    print(f"  -> Saved static CSS to {dps_static_css}")

# Apply to Django Database
sys.path.append('/usr/local/CyberCP')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'CyberCP.settings')

try:
    import django
    django.setup()
    from baseTemplate.models import CyberPanelCosmetic

    cosmetic, created = CyberPanelCosmetic.objects.get_or_create(pk=1)
    cosmetic.MainDashboardCSS = css_content_clean.strip()
    cosmetic.save()
    print("  -> Custom CSS applied to CyberPanel Database successfully!")
except Exception as e:
    print(f"  -> Error updating database: {e}")
    sys.exit(1)

# 4. Deploy Custom DPS Shield Login Template
LOGIN_TEMPLATE_PATH = '/usr/local/CyberCP/loginSystem/templates/loginSystem/login.html'
if os.path.exists(os.path.dirname(LOGIN_TEMPLATE_PATH)):
    print("[4/7] Deploying DPS Shield Login Template (https://dps.media/dps-media/)...")
    login_html_content = ""

    # Check if local login.html exists
    if os.path.exists('login.html'):
        try:
            with open('login.html', 'r', encoding='utf-8') as f:
                login_html_content = f.read()
        except Exception as e:
            print(f"  -> Notice reading local login.html: {e}")

    # If local not found, fetch online from GitHub repo
    if not login_html_content.strip():
        LOGIN_HTML_URL = f"https://raw.githubusercontent.com/hienhoceo-dpsmedia/cyberpanel-optimizer/main/login.html?v={int(time.time())}"
        try:
            req = urllib.request.Request(LOGIN_HTML_URL, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=10) as response:
                login_html_content = response.read().decode('utf-8')
        except Exception as e:
            print(f"  -> Warning: Failed to fetch online login.html ({e})")

    if login_html_content.strip():
        bak_file = LOGIN_TEMPLATE_PATH + '.bak'
        if not os.path.exists(bak_file) and os.path.exists(LOGIN_TEMPLATE_PATH):
            shutil.copy2(LOGIN_TEMPLATE_PATH, bak_file)
            print(f"  -> Backup created: {bak_file}")

        with open(LOGIN_TEMPLATE_PATH, 'w', encoding='utf-8') as f:
            f.write(login_html_content)
        print("  -> Deployed DPS Shield Login Template successfully!")
    else:
        print("  -> Warning: login.html content is empty, skipping template replacement.")

# 5. White-Label HTML Templates (Title, Cleaners & Clean Nav)
print("[5/7] White-labeling HTML templates...")
TEMPLATES_TO_PATCH = [
    {
        'path': '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/index.html',
        'target': r'<title>.*?</title>',
        'replacement': '<title>{% block title %}DPS Portal{% endblock %}</title>'
    },
    {
        'path': '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/homePage.html',
        'target': r'',
        'replacement': ''
    },
    {
        'path': '/usr/local/CyberCP/baseTemplate/templates/baseTemplate/FileManager.html',
        'target': r'<title>.*?</title>',
        'replacement': '<title>{% trans "File Manager" %} - DPS Portal</title>'
    },
    {
        'path': '/usr/local/CyberCP/filemanager/templates/filemanager/index.html',
        'target': r'<title>.*?</title>',
        'replacement': '<title>{% trans "File Manager" %} - DPS Portal</title>'
    }
]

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

for t in TEMPLATES_TO_PATCH:
    path = t['path']
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()

            modified = False
            bak_path = path + ".bak"
            if not os.path.exists(bak_path):
                shutil.copy2(path, bak_path)
                print(f"  -> Backup created: {os.path.basename(bak_path)}")

            # Update Title tag
            if t['target'] and re.search(t['target'], content, flags=re.IGNORECASE | re.DOTALL):
                new_content = re.sub(t['target'], t['replacement'], content, flags=re.IGNORECASE | re.DOTALL)
                if new_content != content:
                    content = new_content
                    modified = True

            # Remove WordPress sidebar menu item from index.html (redirects to /websites/pricing)
            if 'index.html' in path:
                wp_menu_pattern = r'<a\s+href="{% url \'ListWPSites\' %}"\s+class="menu-item">.*?</a>\s*'
                if re.search(wp_menu_pattern, content, flags=re.DOTALL):
                    content = re.sub(wp_menu_pattern, '<!-- WordPress menu hidden by DPS -->\n', content, flags=re.DOTALL)
                    modified = True
                    print("  -> Removed WordPress menu item from index.html")

            # Remove Recent SSH Logs tab button from homePage.html
            if 'homePage.html' in path:
                ssh_tab_pattern = r'<button\s+class="activity-tab"[^>]*id="tab-ssh-logs"[^>]*>.*?</button>\s*'
                if re.search(ssh_tab_pattern, content, flags=re.DOTALL):
                    content = re.sub(ssh_tab_pattern, '<!-- tab-ssh-logs hidden by DPS -->\n', content, flags=re.DOTALL)
                    modified = True
                    print("  -> Removed Recent SSH Logs tab button from homePage.html")

            # Inject Title Cleaner script
            if '</head>' in content and 'cleanTitle' not in content:
                content = content.replace('</head>', TITLE_CLEANER_JS)
                modified = True
                print(f"  -> Injected Title Cleaner into {os.path.basename(path)}")

            # For File Manager templates, ensure custom CSS is injected
            if ('FileManager.html' in path or 'filemanager/index.html' in path) and 'dps_design.css' not in content:
                css_inject = """
    <!-- DPS.MEDIA Custom File Manager Design -->
    <link rel="stylesheet" href="{% static 'baseTemplate/css/dps_design.css' %}">
</head>
"""
                content = content.replace('</head>', css_inject)
                modified = True
                print(f"  -> Injected Custom CSS loader into {os.path.basename(path)}")

            if modified:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"  -> Template updated: {os.path.basename(path)}")
            else:
                print(f"  -> Template already up to date: {os.path.basename(path)}")
        except Exception as e:
            print(f"  -> Error patching template {os.path.basename(path)}: {e}")
    else:
        print(f"  -> Template not found: {path}")

# 6. Remove Default Landing Pages & Templates
DEFAULT_HTML_DIR = '/usr/local/lsws/DEFAULT/html'
TEMPLATE_INDEX_PATH = '/usr/local/CyberCP/index.html'

if os.path.exists(DEFAULT_HTML_DIR) or os.path.exists(TEMPLATE_INDEX_PATH):
    print("[6/7] Overwriting default landing pages and templates...")

    # Overwrite OpenLiteSpeed default landing page
    if os.path.exists(DEFAULT_HTML_DIR):
        try:
            index_php = os.path.join(DEFAULT_HTML_DIR, 'index.php')
            index_html = os.path.join(DEFAULT_HTML_DIR, 'index.html')

            if os.path.exists(index_php) and not os.path.exists(index_php + '.bak'):
                shutil.copy2(index_php, index_php + '.bak')
            if os.path.exists(index_php):
                os.remove(index_php)
                print("  -> Removed default index.php")

            with open(index_html, 'w', encoding='utf-8') as f:
                f.write('<html><head><title>Not Found</title></head><body><h1>404 Not Found</h1></body></html>\n')
            print("  -> Generic index.html written in default OLS directory")
        except Exception as e:
            print(f"  -> Error overwriting OLS landing page: {e}")

    # Overwrite CyberPanel new website index.html template
    if os.path.exists(TEMPLATE_INDEX_PATH):
        try:
            if not os.path.exists(TEMPLATE_INDEX_PATH + '.bak'):
                shutil.copy2(TEMPLATE_INDEX_PATH, TEMPLATE_INDEX_PATH + '.bak')

            generic_template = """<!DOCTYPE html>
<html>
<head>
    <title>Website Under Construction</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; text-align: center; padding: 150px; background-color: #f7f9fb; color: #202938; }
        h1 { font-size: 50px; font-weight: 300; margin-bottom: 10px; }
        p { font-size: 20px; color: #6b7783; margin-top: 0; }
    </style>
</head>
<body>
    <h1>Website Under Construction</h1>
    <p>Please upload your website files to the public_html directory.</p>
</body>
</html>
"""
            with open(TEMPLATE_INDEX_PATH, 'w', encoding='utf-8') as f:
                f.write(generic_template)
            print("  -> Overwrote default CyberPanel website template index.html")
        except Exception as e:
            print(f"  -> Error overwriting default template index.html: {e}")
else:
    print("  -> Default landing pages not found (skipping).")

# 7. Restart CyberPanel Service
print("[7/7] Restarting CyberPanel Service (lscpd)...")
os.system("systemctl restart lscpd")
print("==========================================")
print("  SUCCESS! CyberPanel design applied.     ")
print("==========================================")
