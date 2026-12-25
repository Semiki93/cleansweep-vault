#!/bin/sh
# Packs dist/CleanSweepVault into a .deb: build_deb.sh VERSION
set -eu
cd "$(dirname "$0")/.."
version=$1
root=build/deb
rm -rf "$root"
mkdir -p "$root/DEBIAN" "$root/opt" "$root/usr/bin" "$root/usr/share/applications" \
  "$root/usr/share/icons/hicolor/scalable/apps" \
  "$root/usr/share/doc/cleansweep-vault" release
cp -r dist/CleanSweepVault "$root/opt/cleansweep-vault"
ln -s /opt/cleansweep-vault/CleanSweepVault "$root/usr/bin/cleansweep-vault"
cp LICENSE "$root/usr/share/doc/cleansweep-vault/copyright"
cp cleansweep/web/icon.svg "$root/usr/share/icons/hicolor/scalable/apps/cleansweep-vault.svg"

cat > "$root/usr/share/applications/cleansweep-vault.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=CleanSweep Vault
Comment=Safely free up disk space
Exec=/usr/bin/cleansweep-vault
Icon=cleansweep-vault
Categories=Utility;
Terminal=false
EOF

cat > "$root/DEBIAN/control" <<EOF
Package: cleansweep-vault
Version: $version
Architecture: amd64
Maintainer: Semiki93 <Semiki93@users.noreply.github.com>
Installed-Size: $(du -sk "$root/opt" | cut -f1)
Depends: libc6 (>= 2.35), xdg-utils
Section: utils
Priority: optional
Description: Safe disk cleanup for personal folders
 Finds clutter and duplicate files and moves them to the Trash after review.
EOF

chmod -R u+rwX,go+rX,go-w "$root"
dpkg-deb --root-owner-group --build "$root" "release/cleansweep-vault_${version}_amd64.deb"
