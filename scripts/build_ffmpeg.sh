#!/usr/bin/env bash
# Shotmill - local screenshot and screen recorder.
# Copyright (C) 2026 Shotmill contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# Builds the minimal static ffmpeg.exe bundled with Shotmill: FFmpeg with
# x264, zlib (for PNG) and only the formats, codecs and filters Shotmill uses.
# Cross-compiles for Windows x64 on Linux with MinGW-w64.
#
# Requirements (Debian/Ubuntu): git make nasm pkg-config xz-utils mingw-w64
#
# Output:
#   vendor/ffmpeg/ffmpeg.exe         the program
#   vendor/ffmpeg/BUILDINFO.txt      source commits and configuration
#   vendor/sources/*.tar.xz          corresponding source code
set -euo pipefail

FFMPEG_VERSION=9.0.3
FFMPEG_REPO=https://github.com/FFmpeg/FFmpeg.git
FFMPEG_REF=refs/tags/n$FFMPEG_VERSION
FFMPEG_COMMIT=76c070aa057b590b75343e848f8b98b03c496572

X264_REPO=https://code.videolan.org/videolan/x264.git
X264_REF=refs/heads/stable
X264_COMMIT=b35605ace3ddf7c1a5d67a2eb553f034aef41d55

ZLIB_VERSION=1.3.2
ZLIB_REPO=https://github.com/madler/zlib.git
ZLIB_REF=refs/tags/v$ZLIB_VERSION
ZLIB_COMMIT=da607da739fa6047df13e66a2af6b8bec7c2a498

HOST=x86_64-w64-mingw32
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-$ROOT/build/ffmpeg}
OUT=$ROOT/vendor/ffmpeg
SOURCES=$ROOT/vendor/sources
PREFIX=$WORK/prefix
JOBS=$(nproc 2>/dev/null || echo 4)

# Fetch exactly one commit and refuse anything else.
fetch() {
    local dir=$WORK/$1 repo=$2 ref=$3 commit=$4
    rm -rf "$dir"
    mkdir -p "$dir"
    git -C "$dir" init -q
    git -C "$dir" fetch -q --depth 1 "$repo" "$commit" 2>/dev/null \
        || git -C "$dir" fetch -q --depth 1 "$repo" "$ref"
    git -C "$dir" checkout -q FETCH_HEAD
    local got
    got=$(git -C "$dir" rev-parse HEAD)
    if [ "$got" != "$commit" ]; then
        echo "$1: expected commit $commit, got $got" >&2
        exit 1
    fi
}

archive() {
    local dir=$WORK/$1 name=$2
    git -C "$dir" archive --format=tar --prefix="$name/" HEAD | xz -9 > "$SOURCES/$name.tar.xz"
}

FFMPEG_CONFIG=(
    --prefix="$PREFIX"
    --target-os=mingw32
    --arch=x86_64
    --cross-prefix=$HOST-
    --pkg-config=pkg-config
    --pkg-config-flags=--static
    --extra-cflags="-I$PREFIX/include"
    --extra-ldflags="-L$PREFIX/lib -static"
    --enable-gpl
    --enable-libx264
    --enable-zlib
    --enable-static
    --disable-shared
    --disable-autodetect
    --enable-w32threads
    --disable-debug
    --disable-doc
    --disable-ffplay
    --disable-ffprobe
    --disable-network
    --disable-avdevice
    --disable-everything
    --enable-protocol=file,pipe,fd
    --enable-demuxer=rawvideo,wav,mov,image2,image_png_pipe
    --enable-muxer=mp4,mov,gif,image2,wav,rawvideo,null
    --enable-decoder=rawvideo,pcm_s16le,png,h264,aac
    --enable-encoder=libx264,aac,gif,png,pcm_s16le,rawvideo
    --enable-parser=h264,png,aac
    --enable-filter=overlay,amix,alimiter,aformat,aresample,format,scale,palettegen,paletteuse,split,select,null,anull,fps,setpts,asetpts,trim,atrim,copy
)

rm -rf "$OUT" "$SOURCES"
mkdir -p "$WORK" "$OUT" "$SOURCES"

echo "=== Fetching sources"
fetch x264 "$X264_REPO" "$X264_REF" "$X264_COMMIT"
fetch zlib "$ZLIB_REPO" "$ZLIB_REF" "$ZLIB_COMMIT"
fetch ffmpeg "$FFMPEG_REPO" "$FFMPEG_REF" "$FFMPEG_COMMIT"
archive x264 "x264-${X264_COMMIT:0:10}"
archive zlib "zlib-$ZLIB_VERSION"
archive ffmpeg "ffmpeg-$FFMPEG_VERSION"
cp "$0" "$SOURCES/build_ffmpeg.sh"

echo "=== Building zlib"
(
    cd "$WORK/zlib"
    make -f win32/Makefile.gcc PREFIX=$HOST- -j"$JOBS" libz.a
    mkdir -p "$PREFIX/include" "$PREFIX/lib"
    cp zlib.h zconf.h "$PREFIX/include/"
    cp libz.a "$PREFIX/lib/"
)

echo "=== Building x264"
(
    cd "$WORK/x264"
    ./configure --host=$HOST --cross-prefix=$HOST- --prefix="$PREFIX" \
        --enable-static --disable-cli --disable-opencl --enable-strip \
        --bit-depth=8 --chroma-format=420
    make -j"$JOBS"
    make install
)

echo "=== Building FFmpeg"
(
    cd "$WORK/ffmpeg"
    PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig" ./configure "${FFMPEG_CONFIG[@]}"
    # configure only warns about unknown or unusable components, so check
    # that everything Shotmill needs is actually enabled.
    missing=()
    grep -q '^#define CONFIG_ZLIB 1$' config.h || missing+=(zlib)
    for option in "${FFMPEG_CONFIG[@]}"; do
        case $option in
            --enable-protocol=*|--enable-demuxer=*|--enable-muxer=*|\
            --enable-decoder=*|--enable-encoder=*|--enable-parser=*|--enable-filter=*)
                type=${option#--enable-}
                type=${type%%=*}
                IFS=, read -ra names <<< "${option#*=}"
                for name in "${names[@]}"; do
                    macro="CONFIG_${name^^}_${type^^}"
                    grep -q "^#define $macro 1$" config_components.h || missing+=("$name $type")
                done
                ;;
        esac
    done
    if [ ${#missing[@]} -gt 0 ]; then
        printf 'Not enabled: %s\n' "${missing[@]}" >&2
        exit 1
    fi
    make -j"$JOBS"
    $HOST-strip -o "$OUT/ffmpeg.exe" ffmpeg.exe
)

{
    echo "FFmpeg $FFMPEG_VERSION  $FFMPEG_REPO  $FFMPEG_COMMIT"
    echo "x264 stable  $X264_REPO  $X264_COMMIT"
    echo "zlib $ZLIB_VERSION  $ZLIB_REPO  $ZLIB_COMMIT"
    echo "Compiler: $($HOST-gcc --version | head -n 1)"
    echo
    echo "FFmpeg configuration:"
    printf '  %s\n' "${FFMPEG_CONFIG[@]}"
} > "$OUT/BUILDINFO.txt"
cp "$OUT/BUILDINFO.txt" "$SOURCES/BUILDINFO.txt"

ls -l "$OUT" "$SOURCES"
echo "=== Done: $OUT/ffmpeg.exe"
