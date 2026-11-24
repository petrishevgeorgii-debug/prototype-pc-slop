/* The launcher's sounds: tracks of the game's sound banks as stereo WAVs
 * (theorder-probe --extract-audio <bank.p3d> <out dir> <name>...: the soundtrack player, the main
 * menu music, front_end_sounds.p3d's front_end_surround, and the menus' sounds, boot_strap.p3d's
 * ui_fe_ht_tab, ui_fe_ht_nav...). --menu-music <bank> <name> <out.wav> writes one.
 *
 * A bank is a P3D file of AudioFile chunks (0xFE000000): the name twice, the codec ("mp3"), the
 * sample rate, the sample count, the data size, the channel count, then the data: each channel an
 * MPEG-1 layer III stream of its own, interleaved in 1024-byte blocks (channel 0's first block,
 * channel 1's, ...). Six channels are front left and right, an effects channel, the centre and the
 * left and right surrounds (by how they correlate); they are mixed down to two. */
#define _GNU_SOURCE
#include "runtime.h"
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BLOCK 1024

static uint32_t le32(const unsigned char *p) { return p[0]|p[1]<<8|p[2]<<16|(uint32_t)p[3]<<24; }

static unsigned char *read_file(const char *path, size_t *size) {
    FILE *f=fopen(path,"rb");
    if (!f) return NULL;
    fseek(f,0,SEEK_END);
    long n=ftell(f);
    fseek(f,0,SEEK_SET);
    unsigned char *data=n>0 ? malloc((size_t)n) : NULL;
    if (data && fread(data,1,(size_t)n,f)!=(size_t)n) { free(data); data=NULL; }
    fclose(f);
    *size=data ? (size_t)n : 0;
    return data;
}

/* The named AudioFile: its data (inside `file`), size, channel count and sample rate. */
static const unsigned char *find_track(const unsigned char *file, size_t size, const char *name, uint32_t *bytes, uint32_t *channels,
                                       uint32_t *rate) {
    size_t want=strlen(name);
    for (size_t pos=12; pos+12<=size;) {
        uint32_t id=le32(file+pos), total=le32(file+pos+8);
        if (total<12 || pos+total>size) break;
        const unsigned char *c=file+pos;
        /* After "AudioFile": a 2, the name's length and the name. */
        if (id==0xFE000000 && total>64 && !memcmp(c+20,"AudioFile",9) && le32(c+34)==want && !memcmp(c+38,name,want)) {
            for (uint32_t at=38; at+8<total; ++at) {
                /* An MPEG audio frame header (not one of the header's own bytes that look like it):
                 * a layer, a bit rate and a sample rate. */
                if (c[at]==0xFF && (c[at+1]&0xE0)==0xE0 && at>=8 && ((c[at+1]>>1)&3)!=0 && (c[at+2]>>4)!=0 &&
                    (c[at+2]>>4)!=15 && ((c[at+2]>>2)&3)!=3) {
                    uint32_t n=le32(c+at-8), ch=le32(c+at-4), r=at>=16 ? le32(c+at-16) : 48000;
                    if ((ch<1 || ch>8) && at>=20) { n=le32(c+at-12); ch=le32(c+at-8); r=le32(c+at-20); } /* a field before the data (0x40, 0x60...) */
                    if (ch<1 || ch>8) return NULL;
                    if (n>total-at) n=total-at; /* a size counted from before the data */
                    *bytes=n; *channels=ch;
                    *rate=r==44100 || r==32000 || r==22050 || r==24000 ? r : 48000;
                    return c+at;
                }
            }
            return NULL;
        }
        pos+=total;
    }
    return NULL;
}

/* One channel: its blocks joined, decoded to mono float. */
static float *decode_channel(const unsigned char *data, uint32_t bytes, uint32_t channels, uint32_t index, size_t *samples) {
    size_t cap=0, len=0;
    unsigned char *stream=NULL;
    for (uint32_t at=index*BLOCK; at<bytes; at+=channels*BLOCK) {
        uint32_t n=bytes-at<BLOCK ? bytes-at : BLOCK;
        if (len+n>cap) { cap=(len+n)*2; stream=realloc(stream,cap); }
        memcpy(stream+len,data+at,n);
        len+=n;
    }
    Mp3Decoder *dec=runtime_mp3_open();
    float *out=NULL, pcm[1152*2];
    size_t out_len=0, out_cap=0;
    for (size_t at=0; dec && at+4<=len;) {
        Mp3Frame f;
        if (runtime_mp3_parse(stream+at,(uint32_t)(len-at),0,1,&f) || !f.frame_size || at+f.frame_size>len) break;
        int ch=0, n=runtime_mp3_decode(dec,stream+at,(int)f.frame_size,pcm,1152,&ch);
        at+=f.frame_size;
        if (n<=0) continue;
        if (out_len+(size_t)n>out_cap) { out_cap=(out_len+n)*2; out=realloc(out,out_cap*sizeof(float)); }
        for (int s=0;s<n;++s) out[out_len++]=pcm[s*(ch>0 ? ch : 1)];
    }
    runtime_mp3_close(dec);
    free(stream);
    *samples=out_len;
    return out;
}

static void put16(FILE *f, uint16_t v) { fputc(v&255,f); fputc(v>>8,f); }
static void put32(FILE *f, uint32_t v) { put16(f,(uint16_t)v); put16(f,(uint16_t)(v>>16)); }

static int extract(const unsigned char *file, size_t size, const char *name, const char *out_path) {
    uint32_t bytes=0, channels=0, rate=48000;
    const unsigned char *data=find_track(file,size,name,&bytes,&channels,&rate);
    if (!data) { fprintf(stderr,"Music: no MP3 track %s\n",name); return 1; }
    float *ch[8]={0};
    size_t len=SIZE_MAX;
    for (uint32_t c=0;c<channels;++c) {
        size_t n;
        ch[c]=decode_channel(data,bytes,channels,c,&n);
        if (n<len) len=n;
    }
    if (!len || len==SIZE_MAX) { fprintf(stderr,"Music: %s did not decode\n",name); return 1; }
    /* Down to stereo, then to 16 bits (scaled down only where the mix would clip). */
    float *mix=malloc(len*2*sizeof(float)), peak=1e-6f;
    for (size_t s=0;s<len;++s) {
        float l, r;
        if (channels>=6) {
            float effects=0.5f*ch[2][s], centre=0.707f*ch[3][s];
            l=ch[0][s]+centre+effects+0.707f*ch[4][s];
            r=ch[1][s]+centre+effects+0.707f*ch[5][s];
        } else if (channels>=2) { l=ch[0][s]; r=ch[1][s]; }
        else l=r=ch[0][s];
        mix[s*2]=l; mix[s*2+1]=r;
        if (fabsf(l)>peak) peak=fabsf(l);
        if (fabsf(r)>peak) peak=fabsf(r);
    }
    for (uint32_t c=0;c<channels;++c) free(ch[c]);
    FILE *f=fopen(out_path,"wb");
    if (!f) { fprintf(stderr,"Music: cannot write %s\n",out_path); free(mix); return 1; }
    uint32_t data_bytes=(uint32_t)(len*4);
    fwrite("RIFF",1,4,f); put32(f,36+data_bytes); fwrite("WAVEfmt ",1,8,f);
    put32(f,16); put16(f,1); put16(f,2); put32(f,rate); put32(f,rate*4); put16(f,4); put16(f,16);
    fwrite("data",1,4,f); put32(f,data_bytes);
    const float gain=peak>0.98f ? 0.98f/peak : 1.0f;
    for (size_t s=0;s<len*2;++s) {
        float v=mix[s]*gain*32767.0f;
        put16(f,(uint16_t)(int16_t)(v>32767 ? 32767 : v<-32768 ? -32768 : v));
    }
    fclose(f);
    free(mix);
    printf("Music: %s: %u channels, %u Hz, %.1f s written to %s\n",name,channels,rate,len/(double)rate,out_path);
    return 0;
}

int runtime_menu_music(const char *bank, const char *name, const char *out_path) {
    size_t size;
    unsigned char *file=read_file(bank,&size);
    if (!file) { fprintf(stderr,"Music: cannot read %s\n",bank); return 1; }
    int r=extract(file,size,name,out_path);
    free(file);
    return r;
}

/* Several tracks of one bank into <dir>/<name>.wav; "*" lists the bank's tracks (one name a line). */
int runtime_audio_extract(const char *bank, const char *dir, const char *const *names, int count) {
    size_t size;
    unsigned char *file=read_file(bank,&size);
    if (!file) { fprintf(stderr,"Music: cannot read %s\n",bank); return 1; }
    int failed=0;
    for (int i=0;i<count;++i) {
        if (!strcmp(names[i],"*")) {
            for (size_t pos=12; pos+12<=size;) {
                uint32_t id=le32(file+pos), total=le32(file+pos+8);
                if (total<12 || pos+total>size) break;
                const unsigned char *c=file+pos;
                if (id==0xFE000000 && total>64 && !memcmp(c+20,"AudioFile",9)) {
                    uint32_t n=le32(c+34);
                    if (n<200 && 38+n<total) printf("Track: %.*s %u\n",(int)n,(const char *)c+38,total);
                }
                pos+=total;
            }
            continue;
        }
        char out[1024];
        snprintf(out,sizeof(out),"%s/%s.wav",dir,names[i]);
        failed|=extract(file,size,names[i],out);
    }
    free(file);
    return failed;
}
