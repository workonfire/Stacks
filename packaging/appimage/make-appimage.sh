#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)

ARCH=${ARCH:-$(uname -m)}
APPIMAGE_ARCH=${APPIMAGE_ARCH:-$ARCH}
WORK_DIR=${WORK_DIR:-/tmp/stacks-appimage}
APPDIR=${APPDIR:-$WORK_DIR/AppDir}
STAGE_OUTPATH=$WORK_DIR/out
FINAL_OUTPATH=${OUTPATH:-$ROOT_DIR/dist}
SHARUN_URL=${SHARUN_URL:-https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/main/useful-tools/quick-sharun.sh}
QUICK_SHARUN=$WORK_DIR/quick-sharun.sh

if [ ! -x /usr/bin/stacks ]; then
	>&2 echo "ERROR: /usr/bin/stacks not found."
	>&2 echo "Install Stacks to /usr first (e.g. via packaging/appimage/get-dependencies.sh in a container)."
	exit 1
fi

if [ -z "${VERSION:-}" ]; then
	VERSION=$(python3 - "$ROOT_DIR/src/stacks/__init__.py" <<-'PY'
		import ast
		import sys

		init_path = sys.argv[1]
		with open(init_path, "r", encoding="utf-8") as fh:
		    tree = ast.parse(fh.read(), filename=init_path)

		for node in tree.body:
		    if isinstance(node, ast.Assign):
		        for target in node.targets:
		            if isinstance(target, ast.Name) and target.id == "__version__":
		                print(ast.literal_eval(node.value))
		                sys.exit(0)
		sys.exit(1)
	PY
	)
fi

VERSION=${VERSION#v}
OUTNAME=${OUTNAME:-Stacks-${VERSION}-${ARCH}.AppImage}

REPO_SLUG=${GITHUB_REPOSITORY:-workonfire/Stacks}
REPO_OWNER=${REPO_SLUG%/*}
REPO_NAME=${REPO_SLUG#*/}
UPINFO=${UPINFO:-gh-releases-zsync|${REPO_OWNER}|${REPO_NAME}|latest|*-${ARCH}.AppImage.zsync}

mkdir -p "$WORK_DIR" "$FINAL_OUTPATH"
rm -rf "$APPDIR" "$STAGE_OUTPATH"
mkdir -p "$STAGE_OUTPATH"

if [ ! -x "$QUICK_SHARUN" ]; then
	echo "Downloading quick-sharun.sh..."
	if command -v wget >/dev/null 2>&1; then
		wget --retry-connrefused --tries=30 "$SHARUN_URL" -O "$QUICK_SHARUN"
	elif command -v curl >/dev/null 2>&1; then
		curl --retry-connrefused --retry 30 -fsSL "$SHARUN_URL" -o "$QUICK_SHARUN"
	else
		>&2 echo "ERROR: Either wget or curl is required to download quick-sharun.sh."
		exit 1
	fi
	chmod +x "$QUICK_SHARUN"
fi

export ARCH
export APPIMAGE_ARCH
export VERSION
export APPDIR
export OUTPATH="$STAGE_OUTPATH"
export OUTNAME
export UPINFO
export DESKTOP=/usr/share/applications/eu.wzium.Stacks.desktop
export ICON=/usr/share/icons/hicolor/scalable/apps/eu.wzium.Stacks.svg
export DEPLOY_PYTHON=1
export DEPLOY_GTK=1
export GTK_DIR=gtk-4.0
export USE_HOST_DRIVERS=1
export GTK_FIX_NONSENSE=1

# Collect explicit libraries and Python C-extensions needed by Stacks:
# - libgtk-4 and libadwaita-1 trigger GTK 4 + GI typelib deployment
# - _ssl and _hashlib are skipped by quick-sharun by default, but required by
#   websockets (multiplayer handshake / wss://) and urllib/ssl
set -- \
	/usr/bin/stacks \
	/usr/lib/libgtk-4.so* \
	/usr/lib/libadwaita-1.so*

for ext in /usr/lib/python*/lib-dynload/_ssl.* /usr/lib/python*/lib-dynload/_hashlib.*; do
	if [ -f "$ext" ]; then
		set -- "$@" "$ext"
	fi
done

echo "Deploying Stacks ${VERSION} (${ARCH}) into ${APPDIR}..."
"$QUICK_SHARUN" "$@"

# Include AppStream metainfo and license file inside AppDir.
if [ -f /usr/share/metainfo/eu.wzium.Stacks.metainfo.xml ]; then
	mkdir -p "$APPDIR/share/metainfo"
	cp -f /usr/share/metainfo/eu.wzium.Stacks.metainfo.xml "$APPDIR/share/metainfo/"
fi

if [ -f /usr/share/licenses/eu.wzium.Stacks/LICENSE ]; then
	mkdir -p "$APPDIR/share/licenses/eu.wzium.Stacks"
	cp -f /usr/share/licenses/eu.wzium.Stacks/LICENSE "$APPDIR/share/licenses/eu.wzium.Stacks/"
fi

echo "Building AppImage ${OUTNAME}..."
"$QUICK_SHARUN" --make-appimage

BUILT_APPIMAGE="$STAGE_OUTPATH/$OUTNAME"
if [ ! -f "$BUILT_APPIMAGE" ]; then
	>&2 echo "ERROR: Expected AppImage was not created at $BUILT_APPIMAGE"
	exit 1
fi

RUN_APPIMAGE_TEST=${RUN_APPIMAGE_TEST:-auto}
if [ "$RUN_APPIMAGE_TEST" = "auto" ]; then
	if command -v xvfb-run >/dev/null 2>&1; then
		RUN_APPIMAGE_TEST=1
	else
		RUN_APPIMAGE_TEST=0
	fi
fi

if [ "$RUN_APPIMAGE_TEST" = 1 ]; then
	echo "Running headless smoke test via quick-sharun --test..."
	(
		cd "$WORK_DIR"
		"$QUICK_SHARUN" --test "$BUILT_APPIMAGE"
	)
	rm -rf "$WORK_DIR/_test-app"
fi

cp -f "$BUILT_APPIMAGE" "$FINAL_OUTPATH/$OUTNAME"
chmod +x "$FINAL_OUTPATH/$OUTNAME"

if [ -f "${BUILT_APPIMAGE}.zsync" ]; then
	cp -f "${BUILT_APPIMAGE}.zsync" "$FINAL_OUTPATH/${OUTNAME}.zsync"
fi

(
	cd "$FINAL_OUTPATH"
	sha256sum "$OUTNAME" > "${OUTNAME}.sha256"
)

if [ -n "${HOST_UID:-}" ] && [ -n "${HOST_GID:-}" ]; then
	chown "$HOST_UID:$HOST_GID" \
		"$FINAL_OUTPATH/$OUTNAME" \
		"$FINAL_OUTPATH/${OUTNAME}.sha256"
	if [ -f "$FINAL_OUTPATH/${OUTNAME}.zsync" ]; then
		chown "$HOST_UID:$HOST_GID" "$FINAL_OUTPATH/${OUTNAME}.zsync"
	fi
fi

echo "AppImage ready:"
ls -lh "$FINAL_OUTPATH/$OUTNAME"*
cat "$FINAL_OUTPATH/${OUTNAME}.sha256"
