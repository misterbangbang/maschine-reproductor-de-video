#!/bin/sh
set -eu
tar -xf ffmpeg-7.1.3.tar.xz
cd ffmpeg-7.1.3
./configure --disable-everything --disable-autodetect --disable-network --disable-doc --disable-debug --disable-x86asm --disable-ffplay --disable-ffprobe --enable-ffmpeg --enable-static --disable-shared --enable-avcodec --enable-avformat --enable-avfilter --enable-swscale --enable-swresample --enable-demuxer=mov,matroska,avi,mpegts,mpegvideo,mp3 --enable-decoder=h264,hevc,mpeg4,aac,mp3,pcm_s16le,pcm_s24le,pcm_f32le,vp8,vp9,opus,vorbis,mpeg2video --enable-parser=h264,hevc,mpeg4video,aac,mpegaudio,vp8,vp9,opus,mpegvideo --enable-encoder=rawvideo,pcm_s16le --enable-muxer=rawvideo,pcm_s16le --enable-protocol=file,pipe --enable-filter=scale,pad,fps,format,aformat,aresample,anull,null --extra-ldflags=-static --extra-cflags='-O2'
make -j8 ffmpeg
