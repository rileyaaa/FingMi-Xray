#!/bin/bash -e

. ../../include/path.sh
. ../../include/depinfo.sh
. ../../include/cmake-android.sh

if [ "$1" == "build" ]; then
	# Only a clean, fixed FFmpeg source build may use this overlay.
	test "$(git rev-parse HEAD^{tree})" = 7ea728c5d575ad2aad9524cb67a5fa025233c5ff
	test -z "$(git status --porcelain --untracked-files=all)"
	test "$(git hash-object configure)" = ec3bc586e623ac2c4a0bcf05ecfbef374b7e45dc
	git diff --quiet HEAD -- .
	test ! -e "_build$ndk_suffix"
	test ! -e "_build_arcdav3a$ndk_suffix"
	unexpected=$(find -P "$prefix_dir" \( -iname '*arcdav3a*' -o -iname '*avs3a*' \) -print -quit)
	test -z "$unexpected"
	echo 'FFMPEG_NO_AV3A_SOURCE_GUARD'
elif [ "$1" == "clean" ]; then
	rm -rf _build$ndk_suffix
	exit 0
else
	exit 255
fi

mkdir -p _build$ndk_suffix
cd _build$ndk_suffix

cpu=armv7-a
[[ "$ndk_triple" == "aarch64"* ]] && cpu=armv8-a
[[ "$ndk_triple" == "x86_64"* ]] && cpu=generic
[[ "$ndk_triple" == "i686"* ]] && cpu="i686 --disable-asm"

cpuflags=
[[ "$ndk_triple" == "arm"* ]] && cpuflags="$cpuflags -mfpu=neon -mcpu=cortex-a8"

audio_filters=(acompressor alimiter dynaudnorm equalizer pan silenceremove stereotools volume)
audio_filter_args=()
for filter in "${audio_filters[@]}"; do
	audio_filter_args+=(--enable-filter="$filter")
done

if ! grep -q -- "--enable-libarcdav3a" ../configure; then
	echo "Pinned FFmpeg AV3A disable-option identity missing." >&2
	exit 1
fi
if ! grep -q -- "--enable-libuavs3d" ../configure; then
	echo "FFmpeg source does not contain libuavs3d support." >&2
	exit 1
fi

# AV3A is not authorized for this distribution. Do not build or install it.

args=(
	--target-os=android --enable-cross-compile
	--cross-prefix=$ndk_triple- --cc=$CC --pkg-config=pkg-config --nm=llvm-nm
	--ar=$AR --ranlib=$RANLIB
	--arch=${ndk_triple%%-*} --cpu=$cpu
	--extra-cflags="-I$prefix_dir/include $cpuflags" --extra-ldflags="-L$prefix_dir/lib"

	--enable-{jni,mediacodec,mbedtls,libdav1d,libxml2,libaribcaption,libuavs3d} --disable-libarcdav3a --disable-decoder=libarcdav3a --disable-vulkan
	--enable-{static,shared,pic,gpl,version3}

	# disable unneeded parts
	--disable-{stripping,doc,programs}
	# to keep the build lean we disable some feature quite aggressively:
	# - muxers, encoders: mpv-android does not have any way to use these
	# - devices: no practical use on Android
	--disable-{muxers,encoders,devices}
	# useful to taking screenshots
	--enable-encoder=mjpeg,png
	# required by TV audio settings through mpv's lavfi audio filter chain
	"${audio_filter_args[@]}"
	# useful for the `dump-cache` command and mpv audio passthrough
	--enable-muxer=mov,matroska,mpegts,spdif
)
../configure "${args[@]}"
# Refuse any enabled AV3A library/decoder before compilation.
grep -Fx '#define CONFIG_LIBARCDAV3A 0' config.h
grep -Fx '#define CONFIG_LIBARCDAV3A_DECODER 0' config_components.h

make -j$cores
make DESTDIR="$prefix_dir" install

# Keep the individual shared builds as the exact public symbol/version reference.
# Only the aggregate library is installed for mpv and the Media3 consumers.
pkg-config --libs --static libavdevice libavfilter libavformat libavcodec \
	libswresample libswscale libavutil > ffmpeg-shared.libs
if grep -Eqi 'arcdav3a|avs3a' ffmpeg-shared.libs; then
	echo 'Unauthorized AV3A static link input detected.' >&2
	exit 1
fi
python3 ../../../include/ffmpeg-shared.py link --build-dir "$PWD" \
	--prefix "$prefix_dir" --cxx "$CXX" --ldflags="$LDFLAGS" \
	--libs-file ffmpeg-shared.libs
