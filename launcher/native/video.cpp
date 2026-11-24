// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: a film player for the game's own videos (the Web of
// Intrigue's memories and the chapters' films, p1/movies/woi/*.bik, Bink 1, which FFmpeg decodes;
// the story's cutscenes are Bink 2, which it does not). The picture goes into a streaming texture,
// every sound track (a Web of Intrigue video has music and voice apart) into an audio stream of
// its own on one device, mixed by SDL. The clock is the wall's, held while paused.
#include "app.h"

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/imgutils.h>
#include <libavutil/mem.h>
}

#include <vector>

namespace {
struct Audio {
    int index = -1;
    AVCodecContext *ctx = nullptr;
    SDL_AudioStream *stream = nullptr;
};
struct Player {
    AVFormatContext *fmt = nullptr;
    AVCodecContext *vctx = nullptr;
    int vindex = -1;
    std::vector<Audio> audio;
    SDL_AudioDeviceID dev = 0;
    SDL_Texture *tex = nullptr;
    int w = 0, h = 0;
    AVFrame *frame = nullptr, *pending = nullptr;  // decoded and waiting for its time
    bool has_pending = false, eof = false, ended = false, paused = false, shown = false;
    Uint64 start = 0, paused_at = 0;               // the clock (ns)
    double duration = 0, tb = 0, last_pts = 0;
    std::vector<float> mix;
    AVIOContext *io = nullptr;     // a film inside an archive: its bytes read through this
    SDL_IOStream *file = nullptr;
    Sint64 slice_at = 0, slice_len = 0, slice_pos = 0;
};
Player P_, B_;  // the film watched; the wallpaper's
void close_player(Player &P_);

double now_s(Player &p) {
    Uint64 t = p.paused ? p.paused_at : SDL_GetTicksNS();
    return (double)(t - p.start) / 1e9;
}

void push_audio(Player &P_, Audio &a, AVFrame *f) {
    if (!a.stream || f->nb_samples <= 0) return;
    int ch = f->ch_layout.nb_channels, n = f->nb_samples;
    P_.mix.resize((size_t)n * 2);
    auto sample = [&](int c, int i) -> float {
        switch (f->format) {
        case AV_SAMPLE_FMT_FLTP: return ((const float *)f->extended_data[c])[i];
        case AV_SAMPLE_FMT_FLT: return ((const float *)f->extended_data[0])[i * ch + c];
        case AV_SAMPLE_FMT_S16P: return ((const int16_t *)f->extended_data[c])[i] / 32768.f;
        case AV_SAMPLE_FMT_S16: return ((const int16_t *)f->extended_data[0])[i * ch + c] / 32768.f;
        default: return 0.f;
        }
    };
    for (int i = 0; i < n; ++i) {
        float l = sample(0, i), r = ch > 1 ? sample(1, i) : l;
        P_.mix[(size_t)i * 2] = l, P_.mix[(size_t)i * 2 + 1] = r;
    }
    SDL_PutAudioStreamData(a.stream, P_.mix.data(), n * 2 * (int)sizeof(float));
}

void decode_audio(Player &P_, Audio &a, AVPacket *pkt) {
    if (avcodec_send_packet(a.ctx, pkt) < 0) return;
    while (avcodec_receive_frame(a.ctx, P_.frame) == 0) push_audio(P_, a, P_.frame);
}

// The next video frame into P_.pending (reading on, the sound pushed as it comes). False at the end.
bool next_frame(Player &P_) {
    AVPacket *pkt = av_packet_alloc();
    bool got = false;
    while (!got) {
        int r = avcodec_receive_frame(P_.vctx, P_.pending);
        if (r == 0) { got = true; break; }
        if (r == AVERROR_EOF) break;
        if (P_.eof) { avcodec_send_packet(P_.vctx, nullptr); if (avcodec_receive_frame(P_.vctx, P_.pending) == 0) got = true; break; }
        if (av_read_frame(P_.fmt, pkt) < 0) { P_.eof = true; avcodec_send_packet(P_.vctx, nullptr); continue; }
        if (pkt->stream_index == P_.vindex) avcodec_send_packet(P_.vctx, pkt);
        else
            for (auto &a : P_.audio)
                if (a.index == pkt->stream_index) decode_audio(P_, a, pkt);
        av_packet_unref(pkt);
    }
    av_packet_free(&pkt);
    return got;
}

double frame_time(Player &P_, AVFrame *f) {
    int64_t pts = f->best_effort_timestamp != AV_NOPTS_VALUE ? f->best_effort_timestamp : f->pts;
    return pts == AV_NOPTS_VALUE ? P_.last_pts + 1 / 30.0 : pts * P_.tb;
}

void show(Player &P_, AVFrame *f) {
    if (!P_.tex) return;
    if (f->format == AV_PIX_FMT_YUV420P)
        SDL_UpdateYUVTexture(P_.tex, nullptr, f->data[0], f->linesize[0], f->data[1], f->linesize[1], f->data[2], f->linesize[2]);
    P_.shown = true;
}

// A film inside one of the game's archives (p1/*.rcf): "<archive>|<offset>|<length>", read as a file of its own.
int slice_read(void *opaque, uint8_t *buf, int size) {
    Player &p = *(Player *)opaque;
    Sint64 left = p.slice_len - p.slice_pos;
    if (left <= 0) return AVERROR_EOF;
    if (size > left) size = (int)left;
    if (SDL_SeekIO(p.file, p.slice_at + p.slice_pos, SDL_IO_SEEK_SET) < 0) return AVERROR(EIO);
    size_t got = SDL_ReadIO(p.file, buf, (size_t)size);
    if (!got) return AVERROR_EOF;
    p.slice_pos += (Sint64)got;
    return (int)got;
}
int64_t slice_seek(void *opaque, int64_t offset, int whence) {
    Player &p = *(Player *)opaque;
    if (whence & AVSEEK_SIZE) return p.slice_len;
    whence &= ~AVSEEK_FORCE;
    Sint64 to = whence == SEEK_SET ? offset : whence == SEEK_CUR ? p.slice_pos + offset : whence == SEEK_END ? p.slice_len + offset : -1;
    if (to < 0 || to > p.slice_len) return -1;
    p.slice_pos = to;
    return to;
}
bool open_slice(Player &P_, const std::string &spec) {
    size_t a = spec.find('|'), b = spec.find('|', a + 1);
    if (a == std::string::npos || b == std::string::npos) return false;
    P_.slice_at = SDL_strtoll(spec.c_str() + a + 1, nullptr, 10);
    P_.slice_len = SDL_strtoll(spec.c_str() + b + 1, nullptr, 10);
    P_.slice_pos = 0;
    if (P_.slice_at < 0 || P_.slice_len <= 0) return false;
    P_.file = SDL_IOFromFile(spec.substr(0, a).c_str(), "rb");
    if (!P_.file) return false;
    const int size = 64 << 10;
    auto *buffer = (unsigned char *)av_malloc(size);
    if (!buffer) return false;
    P_.io = avio_alloc_context(buffer, size, 0, &P_, slice_read, nullptr, slice_seek);
    if (!P_.io) { av_free(buffer); return false; }
    P_.fmt = avformat_alloc_context();
    if (!P_.fmt) return false;
    P_.fmt->pb = P_.io;
    return true;
}

bool open_player(Player &P_, const std::string &path, bool sound) {
    close_player(P_);
    if (path.find('|') != std::string::npos) {
        if (!open_slice(P_, path)) { close_player(P_); return false; }
        if (avformat_open_input(&P_.fmt, nullptr, nullptr, nullptr) < 0) { P_.fmt = nullptr; close_player(P_); return false; }
    } else if (avformat_open_input(&P_.fmt, path.c_str(), nullptr, nullptr) < 0) return false;
    if (avformat_find_stream_info(P_.fmt, nullptr) < 0) { close_player(P_); return false; }
    for (unsigned i = 0; i < P_.fmt->nb_streams; ++i) {
        AVStream *st = P_.fmt->streams[i];
        const AVCodec *codec = avcodec_find_decoder(st->codecpar->codec_id);
        if (!codec) continue;
        AVCodecContext *ctx = avcodec_alloc_context3(codec);
        if (avcodec_parameters_to_context(ctx, st->codecpar) < 0 || avcodec_open2(ctx, codec, nullptr) < 0) { avcodec_free_context(&ctx); continue; }
        if (st->codecpar->codec_type == AVMEDIA_TYPE_VIDEO && P_.vindex < 0) {
            P_.vindex = (int)i, P_.vctx = ctx, P_.tb = av_q2d(st->time_base);
            P_.w = ctx->width, P_.h = ctx->height;
        } else if (st->codecpar->codec_type == AVMEDIA_TYPE_AUDIO && sound) {
            Audio a;
            a.index = (int)i, a.ctx = ctx;
            P_.audio.push_back(a);
        } else avcodec_free_context(&ctx);
    }
    if (P_.vindex < 0) { close_player(P_); return false; }
    P_.duration = P_.fmt->duration > 0 ? P_.fmt->duration / (double)AV_TIME_BASE : 0;
    P_.tex = SDL_CreateTexture(g_renderer, SDL_PIXELFORMAT_IYUV, SDL_TEXTUREACCESS_STREAMING, P_.w, P_.h);
    if (P_.tex) SDL_SetTextureScaleMode(P_.tex, SDL_SCALEMODE_LINEAR);
    if (sound && !P_.audio.empty() && (SDL_WasInit(SDL_INIT_AUDIO) || SDL_InitSubSystem(SDL_INIT_AUDIO)) && (P_.dev = SDL_OpenAudioDevice(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, nullptr)))
        for (auto &a : P_.audio) {
            SDL_AudioSpec spec{SDL_AUDIO_F32, 2, a.ctx->sample_rate > 0 ? a.ctx->sample_rate : 48000};
            a.stream = SDL_CreateAudioStream(&spec, nullptr);
            if (a.stream && !SDL_BindAudioStream(P_.dev, a.stream)) { SDL_DestroyAudioStream(a.stream); a.stream = nullptr; }
        }
    P_.frame = av_frame_alloc();
    P_.pending = av_frame_alloc();
    P_.has_pending = next_frame(P_);
    P_.start = SDL_GetTicksNS();
    return true;
}

void close_player(Player &P_) {
    for (auto &a : P_.audio) {
        if (a.stream) SDL_DestroyAudioStream(a.stream);
        avcodec_free_context(&a.ctx);
    }
    if (P_.dev) SDL_CloseAudioDevice(P_.dev);
    if (P_.vctx) avcodec_free_context(&P_.vctx);
    if (P_.fmt) avformat_close_input(&P_.fmt);
    if (P_.io) {
        av_freep(&P_.io->buffer);
        avio_context_free(&P_.io);
    }
    if (P_.file) SDL_CloseIO(P_.file);
    if (P_.tex) SDL_DestroyTexture(P_.tex);
    av_frame_free(&P_.frame);
    av_frame_free(&P_.pending);
    P_ = Player();
}

// Shows the frame whose time has come; false once the film is over.
bool tick_player(Player &P_) {
    if (!P_.fmt) return false;
    if (P_.paused) return true;
    double t = now_s(P_);
    if (P_.has_pending && t - frame_time(P_, P_.pending) > 1.0) {  // not drawn for a while (another screen): go on from here
        P_.start = SDL_GetTicksNS() - (Uint64)(frame_time(P_, P_.pending) * 1e9);
        t = now_s(P_);
    }
    int shown = 0;
    while (P_.has_pending && frame_time(P_, P_.pending) <= t && shown < 8) {
        P_.last_pts = frame_time(P_, P_.pending);
        show(P_, P_.pending);
        P_.has_pending = next_frame(P_);
        ++shown;
    }
    if (!P_.has_pending) {
        bool quiet = true;
        for (auto &a : P_.audio) quiet &= !a.stream || SDL_GetAudioStreamQueued(a.stream) == 0;
        if (quiet || t > P_.duration + 0.5) P_.ended = true;
    }
    return !P_.ended;
}
}  // namespace

bool video_open(const std::string &path) { return open_player(P_, path, true); }
void video_close() { close_player(P_); }
bool video_active() { return P_.fmt != nullptr; }
bool video_ended() { return P_.ended; }
bool video_tick() { return tick_player(P_); }

// The wallpaper's film: silent, its own clock.
bool wall_film_open(const std::string &path) { return open_player(B_, path, false); }
void wall_film_close() { close_player(B_); }
bool wall_film_tick() { return tick_player(B_); }
SDL_Texture *wall_film_texture(int *w, int *h) {
    *w = B_.w, *h = B_.h;
    return B_.shown ? B_.tex : nullptr;
}

SDL_Texture *video_texture(int *w, int *h) {
    *w = P_.w, *h = P_.h;
    return P_.shown ? P_.tex : nullptr;
}
float video_position() { return P_.fmt ? (float)ImClamp(now_s(P_), 0.0, P_.duration > 0 ? P_.duration : 1e9) : 0; }
float video_duration() { return (float)P_.duration; }
bool video_paused() { return P_.paused; }

void video_pause(bool on) {
    if (!P_.fmt || on == P_.paused) return;
    if (on) {
        P_.paused_at = SDL_GetTicksNS();
        if (P_.dev) SDL_PauseAudioDevice(P_.dev);
    } else {
        P_.start += SDL_GetTicksNS() - P_.paused_at;
        if (P_.dev) SDL_ResumeAudioDevice(P_.dev);
    }
    P_.paused = on;
}

void video_seek(float seconds) {
    if (!P_.fmt) return;
    double target = ImClamp((double)seconds, 0.0, P_.duration > 1 ? P_.duration - 0.5 : 0.0);
    if (av_seek_frame(P_.fmt, -1, (int64_t)(target * AV_TIME_BASE), AVSEEK_FLAG_BACKWARD) < 0) return;
    avcodec_flush_buffers(P_.vctx);
    for (auto &a : P_.audio) {
        avcodec_flush_buffers(a.ctx);
        if (a.stream) SDL_ClearAudioStream(a.stream);
    }
    P_.eof = P_.ended = false;
    // Up to the target: frames decoded and dropped, their sound too.
    P_.has_pending = next_frame(P_);
    while (P_.has_pending && frame_time(P_, P_.pending) < target - 0.04) {
        show(P_, P_.pending);
        P_.has_pending = next_frame(P_);
    }
    for (auto &a : P_.audio)
        if (a.stream) SDL_ClearAudioStream(a.stream);
    Uint64 now = SDL_GetTicksNS();
    P_.start = now - (Uint64)(target * 1e9);
    if (P_.paused) P_.paused_at = now;
}
