#!/bin/bash
# CyberPanel DPS.MEDIA Auto Fix & Custom Design Installer
set -e

if [ "$EUID" -ne 0 ]; then
  echo "Error: Please run as root!"
  exit 1
fi

echo "================================================="
echo " Fetching & Executing CyberPanel Design Installer"
echo "================================================="

SHA=""
if command -v git >/dev/null 2>&1; then
  SHA=$(git ls-remote "https://github.com/hienhoceo-dpsmedia/cyberpanel-optimizer.git" refs/heads/main 2>/dev/null | awk '{print $1}' || true)
fi
if [ -z "$SHA" ]; then
  SHA=$(curl -fsSL -H "Accept: application/vnd.github.sha" "https://api.github.com/repos/hienhoceo-dpsmedia/cyberpanel-optimizer/commits/main" 2>/dev/null || true)
fi
REF="${SHA:-main}"
echo " Using repository ref: $REF"

/usr/local/CyberCP/bin/python <(curl -sSL "https://raw.githubusercontent.com/hienhoceo-dpsmedia/cyberpanel-optimizer/$REF/apply_design.py")
