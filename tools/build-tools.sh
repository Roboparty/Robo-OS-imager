#!/usr/bin/env bash
# Build/install the catalog vendor tools into tools/linux (Linux).
# Versions/commits come from tools/tools.lock.json.
#
#   tools/build-tools.sh                 # build all
#   tools/build-tools.sh --only qdl,xfel # subset
#   tools/build-tools.sh --check         # report what is available
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOCK="$ROOT/tools/tools.lock.json"
PREFIX="${ROOT}/tools/linux"
BUILD="${ROOT}/tools/_build"
JOBS="$(nproc 2>/dev/null || echo 4)"
ONLY=""
CHECK=0

ALL=(rkdeveloptool xfel qdl spd_dump tegrarcm mtkclient edl pyamlboot snagboot
     bmaptool flashrom heimdall uuu rpiboot fastboot dfu-util sunxi-fel)

usage() {
  sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --only) ONLY="$2"; shift 2 ;;
    --check) CHECK=1; shift ;;
    -j|--jobs) JOBS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

want() {
  [ -z "$ONLY" ] && return 0
  case ",$ONLY," in *",$1,"*) return 0 ;; esac
  return 1
}

exe_for() {
  case "$1" in
    rkdeveloptool) echo rkdeveloptool ;;
    xfel) echo xfel ;; qdl) echo qdl ;; spd_dump) echo spd_dump ;; tegrarcm) echo tegrarcm ;;
    mtkclient) echo mtk ;; edl) echo edl ;; pyamlboot) echo boot-g12.py ;; snagboot) echo snagrecover ;;
    bmaptool) echo bmaptool ;; flashrom) echo flashrom ;; heimdall) echo heimdall ;;
    uuu) echo uuu ;; rpiboot) echo rpiboot ;; fastboot) echo fastboot ;;
    dfu-util) echo dfu-util ;; sunxi-fel) echo sunxi-fel ;;
  esac
}

found() {
  [ -x "$PREFIX/$1" ] && return 0
  command -v "$1" >/dev/null 2>&1 && return 0
  return 1
}

check() {
  local fail=0 e
  printf "%-16s %s\n" "TOOL" "STATUS"
  for t in "${ALL[@]}"; do
    want "$t" || continue
    e="$(exe_for "$t")"
    if found "$e"; then printf "%-16s OK (%s)\n" "$t" "$e"
    else printf "%-16s MISSING (%s)\n" "$t" "$e"; fail=1; fi
  done
  return $fail
}

SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo -n"
apt_install() { $SUDO apt-get install -y "$@" >/dev/null; }

lock_source() {
  python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['source'][sys.argv[2]][sys.argv[3]])" "$LOCK" "$1" "$2"
}
lock_pip() {
  python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['pip'][sys.argv[2]][sys.argv[3]])" "$LOCK" "$1" "$2"
}
lock_apt() {
  python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['apt'][sys.argv[2]])" "$LOCK" "$1"
}

ensure_build_deps() {
  apt_install build-essential git cmake pkg-config autoconf automake libtool \
    libusb-1.0-0-dev libudev-dev libxml2-dev libzip-dev meson ninja-build \
    libssl-dev libpopt-dev libcrypto++-dev
}

clone_pin() { # dir repo commit
  local dir="$1" repo commit
  repo="$(lock_source "$2" repo)"; commit="$(lock_source "$2" commit)"
  [ -d "$dir/.git" ] || git clone "$repo" "$dir"
  git -C "$dir" fetch --quiet origin || true
  git -C "$dir" checkout -q "$commit"
}

link_bins() {
  local b
  for b in "$@"; do
    [ -x "$PREFIX/venv/bin/$b" ] && ln -sf "$PREFIX/venv/bin/$b" "$PREFIX/$b"
  done
}

ensure_venv() {
  [ -x "$PREFIX/venv/bin/pip" ] || python3 -m venv "$PREFIX/venv"
  "$PREFIX/venv/bin/pip" install -q --upgrade pip
}

# ---- builders -------------------------------------------------------------
do_rkdeveloptool() {
  ensure_build_deps; local d="$BUILD/rkdeveloptool"
  clone_pin "$d" rkdeveloptool
  ( cd "$d" && ./autogen.sh && ./configure && make -j"$JOBS" )
  install -m 0755 "$d/rkdeveloptool" "$PREFIX/rkdeveloptool"
}
do_xfel() {
  ensure_build_deps; local d="$BUILD/xfel"
  clone_pin "$d" xfel
  ( cd "$d" && make -j"$JOBS" )
  install -m 0755 "$d/xfel" "$PREFIX/xfel"
}
do_qdl() {
  ensure_build_deps; local d="$BUILD/qdl"
  clone_pin "$d" qdl
  rm -rf "$d/build"
  ( cd "$d" && meson setup build && ninja -C build )
  install -m 0755 "$d/build/qdl" "$PREFIX/qdl"
}
do_spd_dump() {
  ensure_build_deps; local d="$BUILD/spreadtrum_flash"
  clone_pin "$d" spd_dump
  ( cd "$d" && make -j"$JOBS" )
  install -m 0755 "$d/spd_dump" "$PREFIX/spd_dump"
}
do_tegrarcm() {
  ensure_build_deps; local d="$BUILD/tegrarcm"
  clone_pin "$d" tegrarcm
  ( cd "$d" && ./autogen.sh && ./configure && make -j"$JOBS" )
  install -m 0755 "$d/src/tegrarcm" "$PREFIX/tegrarcm"
}

do_mtkclient() {
  ensure_venv
  "$PREFIX/venv/bin/pip" install -q "$(lock_pip mtkclient spec)"
  link_bins mtk mtk_gui
}
do_edl() {
  ensure_venv
  "$PREFIX/venv/bin/pip" install -q "$(lock_pip edl spec)"
  link_bins edl
  "$PREFIX/venv/bin/python" "$ROOT/tools/fix_edl_moduletype.py" || true
}
do_pyamlboot() {
  ensure_venv
  "$PREFIX/venv/bin/pip" install -q "$(lock_pip pyamlboot spec)"
  link_bins boot-g12.py boot.py
}
do_snagboot() {
  ensure_venv
  "$PREFIX/venv/bin/pip" install -q "$(lock_pip snagboot spec)"
  link_bins snagrecover snagflash snagfactory
}

do_bmaptool()   { apt_install "$(lock_apt bmaptool)"; }
do_flashrom()   { apt_install "$(lock_apt flashrom)"; }
do_heimdall()   { apt_install "$(lock_apt heimdall)"; }
do_uuu()        { apt_install "$(lock_apt uuu)"; }
do_rpiboot()    { apt_install "$(lock_apt rpiboot)"; }
do_fastboot()   { apt_install "$(lock_apt fastboot)"; }
do_dfu_util()   { apt_install "$(lock_apt dfu-util)"; }
do_sunxi_fel()  { apt_install "$(lock_apt sunxi-fel)"; }

# ---- main -----------------------------------------------------------------
if [ "$CHECK" -eq 1 ]; then
  check
  exit $?
fi

mkdir -p "$PREFIX" "$BUILD"
fail=0
for t in "${ALL[@]}"; do
  want "$t" || continue
  echo "== $t =="
  fn="do_${t//-/_}"
  if declare -F "$fn" >/dev/null; then
    if ! "$fn"; then echo "  FAILED: $t" >&2; fail=1; fi
  else
    echo "  no builder for $t" >&2; fail=1
  fi
done

echo
check || fail=1
exit $fail
