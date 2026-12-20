#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)

# Guard against accidentally replacing host system packages on a workstation.
if [ "${ALLOW_HOST_INSTALL:-0}" != 1 ] \
	&& [ ! -f /.dockerenv ] \
	&& [ ! -f /run/.containerenv ] \
	&& [ "${CI:-}" != "true" ] \
	&& [ "${GITHUB_ACTIONS:-}" != "true" ]; then
	>&2 echo "ERROR: get-dependencies.sh installs system and debloated packages into /usr."
	>&2 echo "Run it inside an Arch Linux container, or set ALLOW_HOST_INSTALL=1 to override."
	exit 1
fi

DEBLOATED_PKGS_URL=${DEBLOATED_PKGS_URL:-https://raw.githubusercontent.com/pkgforge-dev/Anylinux-AppImages/main/useful-tools/get-debloated-pkgs.sh}
WORK_DIR=${WORK_DIR:-/tmp/stacks-appimage}
STACKSLIB_REPO=${STACKSLIB_REPO:-https://github.com/workonfire/stackslib.git}

mkdir -p "$WORK_DIR"

echo "Installing Arch Linux build and runtime dependencies..."
pacman -Syu --noconfirm --needed \
	adwaita-icon-theme \
	appstream \
	binutils \
	curl \
	desktop-file-utils \
	file \
	gdk-pixbuf2 \
	gettext \
	git \
	gobject-introspection \
	gtk4 \
	hicolor-icon-theme \
	libadwaita \
	librsvg \
	meson \
	ninja \
	patchelf \
	pkgconf \
	python \
	python-cairo \
	python-gobject \
	python-websockets \
	strace \
	wget \
	xorg-server-xvfb

# Resolve expected stackslib version from src/stacks/__init__.py unless overridden.
if [ -z "${STACKSLIB_VERSION:-}" ]; then
	STACKSLIB_VERSION=$(python3 - "$ROOT_DIR/src/stacks/__init__.py" "${VERSION:-}" <<-'PY'
		import ast
		import sys

		init_path, requested_version = sys.argv[1], sys.argv[2]
		with open(init_path, "r", encoding="utf-8") as fh:
		    tree = ast.parse(fh.read(), filename=init_path)

		app_version = None
		mapping = {}
		for node in tree.body:
		    if isinstance(node, ast.Assign):
		        for target in node.targets:
		            if isinstance(target, ast.Name) and target.id == "__version__":
		                app_version = ast.literal_eval(node.value)
		            elif isinstance(target, ast.Name) and target.id == "STACKSLIB_VERSIONS":
		                mapping = ast.literal_eval(node.value)
		    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
		        if node.target.id == "STACKSLIB_VERSIONS" and node.value is not None:
		            mapping = ast.literal_eval(node.value)

		resolved = (
		    mapping.get(requested_version)
		    or mapping.get(app_version)
		    or "1.2.2"
		)
		print(resolved)
	PY
	)
fi

echo "Building and installing stackslib (${STACKSLIB_VERSION}) into /usr..."
rm -rf "$WORK_DIR/stackslib" "$WORK_DIR/stackslib-build"
git clone --depth 1 --branch "$STACKSLIB_VERSION" "$STACKSLIB_REPO" "$WORK_DIR/stackslib"
meson setup "$WORK_DIR/stackslib-build" "$WORK_DIR/stackslib" --prefix=/usr
meson install -C "$WORK_DIR/stackslib-build"

echo "Building, testing, and installing Stacks into /usr..."
rm -rf "$WORK_DIR/stacks-build"
meson setup "$WORK_DIR/stacks-build" "$ROOT_DIR" --prefix=/usr
meson compile -C "$WORK_DIR/stacks-build"
meson test -C "$WORK_DIR/stacks-build" --print-errorlogs
meson install -C "$WORK_DIR/stacks-build"

echo "Installing debloated Arch packages for smaller AppImage..."
wget --retry-connrefused --tries=30 "$DEBLOATED_PKGS_URL" -O "$WORK_DIR/get-debloated-pkgs.sh"
chmod +x "$WORK_DIR/get-debloated-pkgs.sh"
"$WORK_DIR/get-debloated-pkgs.sh" \
	gtk4-mini \
	glycin-mini \
	icu-mini \
	libxml2-mini

echo "Dependencies and Stacks installed to /usr successfully."
