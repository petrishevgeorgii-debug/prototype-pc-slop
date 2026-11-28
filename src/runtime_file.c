/* Guest file system: PS4 mount points mapped onto host directories.
 *   /app0, /hostapp  -> game package root (read-only by convention)
 *   /temp0, /download0, /data, and mounts added by SaveData -> user directory
 * Guest descriptors are small integers in our own table; stdio 0-2 pass through.
 * Paths containing ".." components are rejected rather than normalized. */
#define _GNU_SOURCE
#include "runtime.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <unistd.h>
#include <time.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <windows.h>
/* 64-bit sizes and times; directories are never opened as CRT descriptors. */
typedef struct _stat64 HostStat;
#define host_stat(path,s) _stat64(path,s)
#define host_fstat(fd,s) _fstat64(fd,s)
#define host_lseek _lseeki64
#define O_DIRECTORY 0x40000000 /* port marker, removed before _open */
#else
typedef struct stat HostStat;
#define host_stat(path,s) stat(path,s)
#define host_fstat(fd,s) fstat(fd,s)
#define host_lseek lseek
#endif
#define ERR(n) ((int32_t)(UINT32_C(0x80020000)|(n)))
#define MAX_FILES 1024
#define MAX_MOUNTS 16

typedef struct { int64_t sec, nsec; } GuestTimespec;
typedef struct {
    uint32_t dev, ino;
    uint16_t mode, nlink;
    uint32_t uid, gid, rdev;
    GuestTimespec atime, mtime, ctime;
    int64_t size, blocks;
    uint32_t blksize, flags, gen;
    int32_t lspare;
    GuestTimespec birthtime;
} GuestStat;
_Static_assert(sizeof(GuestStat)==120,"FreeBSD stat layout");

typedef struct { char *names; size_t count, *offsets; unsigned char *types; } Listing;
/* A game archive with parts replaced (THEORDER_FILE_OVERRIDES, <path>.patch): reads see the
 * regions' bytes from the patch file and the file grows to vsize. */
typedef struct { uint64_t offset, length, data; } PatchRegion;
/* A view of parts (silent_film: a film without its sound tracks): the file as the game reads it
 * is `mem` (a new header) followed by pieces of the host file, in order: part i shows `length`
 * bytes at `offset` of the view, from `data` of the host file. `parts` set: no regions, fd -1. */
typedef struct { uint64_t offset, length, data; } ViewPart;
typedef struct { int fd; uint64_t base_size, vsize; uint32_t count; PatchRegion *regions; unsigned char *mem;
                 ViewPart *parts; uint32_t part_count; uint64_t mem_size; } Patch;
/* Read-only files keep their own offset (vpos, under io) and are read with pread: games share
 * one descriptor of an archive (art.rcf) between threads, and on Windows a positioned read
 * moves the descriptor's file pointer for a moment, which a read() at the same time would use. */
typedef struct {
    int used, host; Listing *dir; size_t position; char path[512];
    Patch *patch; uint64_t vpos; int tracked; pthread_mutex_t io;
    int listed; /* opened through a list (list_path): its close moves the list on */
    /* for the F10 hang report: the file's reads */
    uint64_t opened_ms, reads, bytes, last_offset, last_size, last_ms; int64_t last_result;
} File;
typedef struct { char guest[64]; char host[512]; } Mount;
static File files[MAX_FILES];
static Mount mounts[MAX_MOUNTS];
static size_t mount_count, opens, reads, writes, missing;
static uint64_t bytes_read;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;

int runtime_file_mount(const char *guest,const char *host) {
    pthread_mutex_lock(&lock);
    for (size_t i=0;i<mount_count;++i) if (!strcmp(mounts[i].guest,guest)) {
        snprintf(mounts[i].host,sizeof(mounts[i].host),"%s",host);
        pthread_mutex_unlock(&lock); return 0;
    }
    if (mount_count==MAX_MOUNTS || strlen(guest)>=64 || strlen(host)>=512) { pthread_mutex_unlock(&lock); return -1; }
    snprintf(mounts[mount_count].guest,64,"%s",guest);
    snprintf(mounts[mount_count].host,512,"%s",host);
    ++mount_count;
    pthread_mutex_unlock(&lock);
    return 0;
}
void runtime_file_unmount(const char *guest) {
    pthread_mutex_lock(&lock);
    for (size_t i=0;i<mount_count;++i) if (!strcmp(mounts[i].guest,guest)) {
        mounts[i]=mounts[--mount_count]; break;
    }
    pthread_mutex_unlock(&lock);
}
static char user_root[512]="user";
const char *runtime_file_user_dir(void) { return user_root; }
void runtime_file_configure(const char *app0,const char *user) {
    char path[600];
    snprintf(user_root,sizeof(user_root),"%s",user);
    runtime_file_mount("/app0",app0);
    runtime_file_mount("/hostapp",app0);
    const char *writable[]={"temp0","download0","data"};
    mkdir(user,0755);
    for (int i=0;i<3;++i) {
        snprintf(path,sizeof(path),"%s/%s",user,writable[i]);
        mkdir(path,0755);
        char guest[32]; snprintf(guest,sizeof(guest),"/%s",writable[i]);
        runtime_file_mount(guest,path);
    }
}
/* THEORDER_FILE_OVERRIDES=<dir>[;<dir>...]: game files the launcher generated (run.py,
 * scripts/proto_prompts.py: the keyboard and mouse button prompts; scripts/proto_menu.py: the
 * Video screen with the port's settings) are read from <dir>/<game path in lower case> instead
 * of the game folder, which is never written; the first folder that has the file wins. Only
 * regular files are replaced. An archive gets <dir>/<game path in lower case>.patch instead:
 * regions replaced and data added at its end (G3PATCH1, open_patch). */
static int override_candidate(const char *relative,const char *suffix,char *out,size_t size) {
    static const char *dirs; static int checked;
    if (!checked) { dirs=getenv("THEORDER_FILE_OVERRIDES"); checked=1; }
    if (!dirs || !*dirs || !relative || !*relative) return -1;
    for (const char *dir=dirs;*dir;) {
        const char *end=strchr(dir,';');
        const size_t length=end ? (size_t)(end-dir) : strlen(dir);
        if (length && (size_t)snprintf(out,size,"%.*s%s%s",(int)length,dir,relative,suffix)<size) {
            for (char *p=out+length;*p;++p) {
                if (*p=='\\') *p='/';
                else if (*p>='A' && *p<='Z') *p=(char)(*p-'A'+'a');
            }
            HostStat st;
            if (!host_stat(out,&st) && S_ISREG(st.st_mode)) return 0;
        }
        if (!end) break;
        dir=end+1;
    }
    return -1;
}
static int override_path(const char *relative,char *out,size_t size) {
    char candidate[1024];
    if (override_candidate(relative,"",candidate,sizeof(candidate)) || strlen(candidate)>=size) return 0;
    static unsigned logged;
    if (__atomic_fetch_add(&logged,1,__ATOMIC_RELAXED)<16) printf("Runtime: %s from the port's overrides\n",relative);
    memcpy(out,candidate,strlen(candidate)+1);
    return 1;
}
static int game_relative(const char *guest,char *out,size_t size);
/* A list (THEORDER_FILE_LISTS=1, <dir>/<game path in lower case>.list among the overrides): the
 * game file is another of the game's own each time it is opened, one of the list's lines (game
 * paths, "/p1/movies/woi/woi_node_101.bik"; # starts a comment). The 2008 beta mod's films: the
 * main menu's ambient film is one of the Web of Intrigue's (scripts/proto_films.py). Between an
 * open and its close every look at the path (stat) sees the same file; the close moves the list
 * on, at random, never to the same line twice running. Nothing is copied or written. */
typedef struct { char relative[160]; unsigned line, opens, served, count; } ListState;   /* served: the line last closed */
static ListState lists[4];
static _Thread_local int list_used;       /* translate() took the path from a list */
static _Thread_local char list_target[200]; /* ... this line of it */
static _Thread_local int list_off;        /* this thread wants the game's own file (the listed one would not do) */
static int lists_on(void) { static int v; if (!v) { const char *e=getenv("THEORDER_FILE_LISTS"); v=e && e[0]=='1'; } return v; }
static ListState *list_state(const char *relative) {   /* under lock */
    for (int i=0;i<4;++i) if (!strcmp(lists[i].relative,relative)) return &lists[i];
    for (int i=0;i<4;++i) if (!lists[i].relative[0] && strlen(relative)<sizeof(lists[i].relative)) {
        snprintf(lists[i].relative,sizeof(lists[i].relative),"%s",relative);
        lists[i].line=(unsigned)time(NULL)*2654435761u>>8;   /* another start each run */
        return &lists[i];
    }
    return NULL;
}
/* The list's line `wanted` (modulo its lines) into `line`; returns how many lines it has. */
static unsigned list_line(const char *path,unsigned wanted,char *line,size_t size) {
    FILE *f=fopen(path,"r");
    if (!f) return 0;
    char row[512]; unsigned count=0;
    for (int pass=0;pass<2;++pass) {
        unsigned n=0;
        rewind(f);
        while (fgets(row,sizeof(row),f)) {
            size_t len=strlen(row);
            while (len && (row[len-1]=='\n' || row[len-1]=='\r' || row[len-1]==' ')) row[--len]=0;
            if (!len || row[0]=='#' || row[0]!='/' || strstr(row,"..")) continue;
            if (pass && n==wanted%count) { snprintf(line,size,"%s",row); fclose(f); return count; }
            ++n;
        }
        if (!pass) count=n;
        if (!count) break;
    }
    fclose(f);
    return 0;
}
static int list_path(const char *host,const char *relative,char *out,size_t size) {
    char list[1024], line[512];
    if (list_off || !lists_on() || override_candidate(relative,".list",list,sizeof(list))) return 0;
    pthread_mutex_lock(&lock);
    ListState *state=list_state(relative);
    const unsigned wanted=state ? state->line : 0;
    pthread_mutex_unlock(&lock);
    if (!state) return 0;
    /* The line asked for, or the next whose file this copy of the game has. */
    const unsigned count=list_line(list,wanted,line,sizeof(line));
    const unsigned served=state->count==count && state->opens ? state->served : ~0u;
    for (int pass=0;pass<2;++pass) for (unsigned step=0;step<count && step<64;++step) {
        char target[1100]; HostStat st;
        /* (stepping past a missing file must not land on the film just shown, if another can be) */
        if (!pass && step && (wanted+step)%count==served) continue;
        if (step && !list_line(list,wanted+step,line,sizeof(line))) break;
        if ((size_t)snprintf(target,sizeof(target),"%s%s",host,line)>=sizeof(target) || strlen(target)>=size ||
            host_stat(target,&st) || !S_ISREG(st.st_mode)) continue;
        if (step) { pthread_mutex_lock(&lock); if (state->line==wanted) state->line=wanted+step; pthread_mutex_unlock(&lock); }
        memcpy(out,target,strlen(target)+1);
        snprintf(list_target,sizeof(list_target),"%.199s",line);
        list_used=1;
        return 1;
    }
    return 0;   /* none of them: the game's own file */
}
/* The close of a file taken from a list: the list moves on (see above). */
static void list_advance(const char *guest) {
    char relative[1024], list[1024], line[8];
    if (game_relative(guest,relative,sizeof(relative)) || override_candidate(relative,".list",list,sizeof(list))) return;
    const unsigned count=list_line(list,0,line,sizeof(line));
    pthread_mutex_lock(&lock);
    ListState *state=list_state(relative);
    if (state && count) { state->served=state->line%count; state->count=count; }
    if (state && count>1) {
        static unsigned seed;
        seed=seed*1664525u+1013904223u+(unsigned)time(NULL)+state->opens;
        state->line=(state->line%count+1+(seed>>8)%(count-1))%count;   /* another line */
    }
    if (state) ++state->opens;
    pthread_mutex_unlock(&lock);
}
/* The path under the game mount ("/p1/art.rcf") of a guest path, or -1. */
static int game_relative(const char *guest,char *out,size_t size) {
    if (!guest || !*guest) return -1;
    const char *rest=NULL;
    if (guest[0]!='/') { snprintf(out,size,"/%s",guest); return 0; }
    if (!strncmp(guest,"/app0/",6)) rest=guest+5;
    else if (!strncmp(guest,"/hostapp/",9)) rest=guest+8;
    if (!rest) return -1;
    snprintf(out,size,"%s",rest);
    return 0;
}
static void free_patch(Patch *p) { if (p) { if (p->fd>=0) close(p->fd); free(p->regions); free(p->mem); free(p->parts); free(p); } }
/* The patch of a game file whose host copy has `base_size` bytes, or NULL. Layout (little
 * endian): "G3PATCH1", u64 base size, u64 new size, u32 count, u32 0, count x {u64 offset,
 * u64 length, u64 position of the bytes in this file}. A patch made for another size is ignored. */
static Patch *open_patch(const char *guest,uint64_t base_size) {
    char relative[1024], path[1100];
    if (game_relative(guest,relative,sizeof(relative)) || override_candidate(relative,".patch",path,sizeof(path)))
        return NULL;
#ifdef _WIN32
    int fd=open(path,O_RDONLY|O_BINARY);
#else
    int fd=open(path,O_RDONLY|O_CLOEXEC);
#endif
    if (fd<0) return NULL;
    unsigned char head[32];
    Patch *p=calloc(1,sizeof(*p));
    if (!p) { close(fd); return NULL; }
    p->fd=fd;
    if (pread(fd,head,32,0)!=32 || memcmp(head,"G3PATCH1",8)) { free_patch(p); return NULL; }
    memcpy(&p->base_size,head+8,8); memcpy(&p->vsize,head+16,8); memcpy(&p->count,head+24,4);
    if (p->base_size!=base_size || p->count>4096 || p->vsize<base_size) {
        printf("Runtime: %s: patch for another version of the file, ignored\n",relative);
        free_patch(p); return NULL;
    }
    p->regions=calloc(p->count ? p->count : 1,sizeof(PatchRegion));
    if (!p->regions || pread(fd,p->regions,sizeof(PatchRegion)*p->count,32)!=(ssize_t)(sizeof(PatchRegion)*p->count)) {
        free_patch(p); return NULL;
    }
    static unsigned logged;
    if (__atomic_fetch_add(&logged,1,__ATOMIC_RELAXED)<16)
        printf("Runtime: %s with %u parts from the port's overrides\n",relative,p->count);
    return p;
}
/* A film taken from a list plays as the menu's silent background. The game's ambient film has
 * no sound tracks and its player has nothing to play one with there (b65 gave the tracks numbers
 * nobody asks for: the player still walked them and crashed on its first frame). So the game is
 * shown the film without its tracks: a Bink 1 film (BIKf..BIKi) is a header (the tracks' count at
 * 40, then 12 bytes a track), a table of the frames' places, and the frames, each starting with
 * every track's packet (its length, then its bytes) before the picture. The view: the header
 * with no tracks, a new table, and each frame's picture from where it lies in the file. The film
 * itself is only read. NULL: not such a film (the caller then opens the game's own file). */
static uint32_t le32(const unsigned char *p) { return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24; }
static void put32(unsigned char *p,uint32_t v) { p[0]=(unsigned char)v; p[1]=(unsigned char)(v>>8); p[2]=(unsigned char)(v>>16); p[3]=(unsigned char)(v>>24); }
static Patch *silent_film(int host,uint64_t size) {
    unsigned char head[44];
    if (size<64 || pread(host,head,44,0)!=44 || memcmp(head,"BIK",3) || head[3]<'f' || head[3]>'i') return NULL;
    const uint32_t frames=le32(head+8), tracks=le32(head+40);
    if (!frames || frames>1000000 || tracks>8) return NULL;
    const uint64_t table=44+12ull*tracks, first=table+4ull*(frames+1);
    if (first>size) return NULL;
    unsigned char *places=malloc(4ull*(frames+1));
    Patch *p=calloc(1,sizeof(*p));
    if (!places || !p) { free(places); free(p); return NULL; }
    p->fd=-1; p->base_size=size;
    p->mem_size=44+4ull*(frames+1);
    p->mem=malloc(p->mem_size);
    p->parts=calloc(frames,sizeof(ViewPart));
    int ok=p->mem && p->parts && pread(host,places,4ull*(frames+1),(int64_t)table)==(ssize_t)(4ull*(frames+1));
    uint64_t at=p->mem_size, largest=0;
    for (uint32_t i=0;ok && i<frames;++i) {
        const uint32_t start=le32(places+4*i), end=le32(places+4*(i+1));
        uint64_t from=start&~1u; const uint64_t to=end&~1u;      /* (bit 0: a key frame) */
        if (from<first || to>size || to<from) { ok=0; break; }
        for (uint32_t t=0;t<tracks;++t) {                        /* past each track's packet */
            unsigned char length[4];
            if (from+4>to || pread(host,length,4,(int64_t)from)!=4) { ok=0; break; }
            from+=4+(uint64_t)le32(length);
            if (from>to) { ok=0; break; }
        }
        if (!ok) break;
        p->parts[i]=(ViewPart){at,to-from,from};
        put32(p->mem+44+4*i,(uint32_t)at|(start&1u));
        if (to-from>largest) largest=to-from;
        at+=to-from;
    }
    free(places);
    if (!ok || at>0xfffffff0u) { free_patch(p); return NULL; }
    memcpy(p->mem,head,44);
    put32(p->mem+4,(uint32_t)at-8);                               /* the file's size less 8 */
    put32(p->mem+12,(uint32_t)largest);                           /* the largest frame */
    put32(p->mem+40,0);                                           /* no sound tracks */
    put32(p->mem+44+4*frames,(uint32_t)at);
    p->part_count=frames;
    p->vsize=at;
    return p;
}
/* A positioned read into guest memory. Pages the GPU tracks are write-protected and may be
 * protected again between touch_for_write and the kernel's copy: the read then fails (EFAULT)
 * or stops short at that page, and the game takes the file as broken and retries it for ever
 * (endless loading screens). The rest is read into a host buffer and copied in user mode,
 * where a protected page goes through the fault handler. */
static unsigned bounced_reads;
static int64_t guest_pread(int host,void *buffer,uint64_t size,uint64_t offset) {
    ssize_t n=pread(host,buffer,size,(int64_t)offset);
    if (n<0 && errno!=EFAULT) return -errno;
    uint64_t done=n<0 ? 0 : (uint64_t)n;
    if (done==size || (n==0 && size)) return (int64_t)done;
    enum { CHUNK=1<<20 };
    char *bounce=malloc(CHUNK);
    if (!bounce) return done ? (int64_t)done : -ENOMEM;
    while (done<size) {
        const uint64_t want=size-done<CHUNK ? size-done : CHUNK;
        ssize_t r=pread(host,bounce,want,(int64_t)(offset+done));
        if (r<=0) break;
        memcpy((char *)buffer+done,bounce,(size_t)r);
        done+=(uint64_t)r;
        if ((uint64_t)r<want) break;
    }
    free(bounce);
    if (done>(n<0 ? 0 : (uint64_t)n) && __atomic_fetch_add(&bounced_reads,1,__ATOMIC_RELAXED)<32)
        printf("Runtime: a read into protected memory (%llu bytes) completed through a host buffer\n",
               (unsigned long long)size);
    return (int64_t)done;
}
static int64_t patched_pread(const Patch *p,int host,void *buffer,uint64_t size,uint64_t offset) {
    if (offset>=p->vsize) return 0;
    uint64_t n=size<p->vsize-offset ? size : p->vsize-offset;
    if (p->parts) {   /* a view of parts: its header from memory, then the pieces of the file */
        uint64_t done=0;
        if (offset<p->mem_size) {
            done=n<p->mem_size-offset ? n : p->mem_size-offset;
            memcpy(buffer,p->mem+offset,(size_t)done);
        }
        uint32_t lo=0, hi=p->part_count;                          /* the part that holds offset+done */
        while (lo<hi) {
            const uint32_t mid=lo+(hi-lo)/2;
            if (p->parts[mid].offset+p->parts[mid].length<=offset+done) lo=mid+1; else hi=mid;
        }
        for (uint32_t i=lo;done<n && i<p->part_count;++i) {
            const ViewPart *part=&p->parts[i];
            if (!part->length) continue;
            const uint64_t skip=offset+done-part->offset;
            const uint64_t take=n-done<part->length-skip ? n-done : part->length-skip;
            const int64_t r=guest_pread(host,(char *)buffer+done,take,part->data+skip);
            if (r<0) return done ? (int64_t)done : r;
            done+=(uint64_t)r;
            if ((uint64_t)r<take) break;
        }
        return (int64_t)done;
    }
    uint64_t from_base=offset<p->base_size ? (n<p->base_size-offset ? n : p->base_size-offset) : 0;
    if (from_base) {
        int64_t r=guest_pread(host,buffer,from_base,offset);
        if (r<0) return r;
        if ((uint64_t)r<from_base) n=from_base=(uint64_t)r;
    }
    if (n>from_base) memset((char *)buffer+from_base,0,n-from_base);
    for (uint32_t i=0;i<p->count;++i) {
        const PatchRegion *r=&p->regions[i];
        uint64_t lo=offset>r->offset ? offset : r->offset;
        uint64_t hi=offset+n<r->offset+r->length ? offset+n : r->offset+r->length;
        if (lo>=hi) continue;
        if (p->mem) memcpy((char *)buffer+(lo-offset),p->mem+r->data+(lo-r->offset),(size_t)(hi-lo));
        else if (guest_pread(p->fd,(char *)buffer+(lo-offset),hi-lo,r->data+(lo-r->offset))!=(int64_t)(hi-lo)) return -EIO;
    }
    return (int64_t)n;
}
/* Resolve a guest path to a host path; returns 0 or a host errno. */
static int translate(const char *guest,char *out,size_t size) {
    if (!guest || !*guest) return ENOENT;
    char buffer[1024];
    if (guest[0]!='/') snprintf(buffer,sizeof(buffer),"/app0/%s",guest);
    else snprintf(buffer,sizeof(buffer),"%s",guest);
    for (const char *p=buffer;(p=strstr(p,".."));p+=2)
        if ((p==buffer || p[-1]=='/') && (p[2]==0 || p[2]=='/')) return EACCES;
    pthread_mutex_lock(&lock);
    size_t best=0; const Mount *m=NULL;
    for (size_t i=0;i<mount_count;++i) {
        size_t n=strlen(mounts[i].guest);
        if (!strncmp(buffer,mounts[i].guest,n) && (buffer[n]=='/' || !buffer[n]) && n>best) { best=n; m=&mounts[i]; }
    }
    int result=0;
    const int game_mount=m && (!strcmp(m->guest,"/app0") || !strcmp(m->guest,"/hostapp"));
    char host[512]="";
    if (!m) result=ENOENT;
    else if ((size_t)snprintf(out,size,"%s%s",m->host,buffer+best)>=size) result=ENAMETOOLONG;
    else snprintf(host,sizeof(host),"%s",m->host);
    pthread_mutex_unlock(&lock);
    if (result==ENOENT) fprintf(stderr,"Runtime: no mount for guest path %s\n",guest);
    list_used=0;
    if (!result && game_mount && !override_path(buffer+best,out,size)) list_path(host,buffer+best,out,size);
    return result;
}
int runtime_file_host_path(const char *guest,char *out,size_t size) {
    return translate(guest,out,size);
}
static int host_flags(int flags) {
    int r;
    switch (flags&3) { case 0: r=O_RDONLY; break; case 1: r=O_WRONLY; break; default: r=O_RDWR; }
    if (flags&0x4) r|=O_NONBLOCK;
    if (flags&0x8) r|=O_APPEND;
    if (flags&0x80) r|=O_SYNC;
    if (flags&0x200) r|=O_CREAT;
    if (flags&0x400) r|=O_TRUNC;
    if (flags&0x800) r|=O_EXCL;
    if (flags&0x20000) r|=O_DIRECTORY;
#ifdef _WIN32
    r|=O_BINARY;
#endif
    return r|O_CLOEXEC;
}
static void free_listing(Listing *l) { if (l) { free(l->names); free(l->offsets); free(l->types); free(l); } }
static Listing *list_directory(const char *path) {
    DIR *d=opendir(path);
    if (!d) return NULL;
    Listing *l=calloc(1,sizeof(*l));
    size_t capacity=0,bytes=0,cap_names=0;
    struct dirent *e;
    while (l && (e=readdir(d))) {
        size_t n=strlen(e->d_name)+1;
        if (l->count==capacity) {
            capacity=capacity ? capacity*2 : 64;
            l->offsets=realloc(l->offsets,capacity*sizeof(size_t));
            l->types=realloc(l->types,capacity);
        }
        if (bytes+n>cap_names) { cap_names=(bytes+n)*2; l->names=realloc(l->names,cap_names); }
        if (!l->offsets || !l->types || !l->names) { fputs("Out of memory listing directory\n",stderr); exit(1); }
        memcpy(l->names+bytes,e->d_name,n);
        l->offsets[l->count]=bytes;
#ifdef _WIN32
        /* MinGW's dirent has no d_type. */
        char child[1100]; HostStat entry;
        snprintf(child,sizeof(child),"%s/%s",path,e->d_name);
        l->types[l->count]=host_stat(child,&entry) ? 0 : S_ISDIR(entry.st_mode) ? 4 : S_ISREG(entry.st_mode) ? 8 : 0;
#else
        unsigned char type=e->d_type;
        if (type==DT_LNK || type==DT_UNKNOWN) {
            struct stat entry;
            if (!fstatat(dirfd(d),e->d_name,&entry,0))
                type=S_ISDIR(entry.st_mode) ? DT_DIR : S_ISREG(entry.st_mode) ? DT_REG : type;
        }
        l->types[l->count]=type==DT_DIR ? 4 : type==DT_REG ? 8 : type==DT_LNK ? 10 : 0;
#endif
        ++l->count; bytes+=n;
    }
    closedir(d);
    return l;
}
static void convert_stat(const HostStat *s,GuestStat *g) {
    memset(g,0,sizeof(*g));
    g->dev=(uint32_t)s->st_dev; g->ino=(uint32_t)s->st_ino;
    g->nlink=(uint16_t)s->st_nlink;
    g->size=s->st_size;
#ifdef _WIN32
    /* FreeBSD mode bits: directories rwxr-xr-x, files rw-r--r--. */
    g->mode=(uint16_t)(S_ISDIR(s->st_mode) ? 0040755 : 0100644);
    g->blocks=(s->st_size+511)/512; g->blksize=4096;
    g->atime=(GuestTimespec){s->st_atime,0};
    g->mtime=(GuestTimespec){s->st_mtime,0};
    g->ctime=(GuestTimespec){s->st_ctime,0};
#else
    g->mode=(uint16_t)s->st_mode;
    g->blocks=s->st_blocks; g->blksize=(uint32_t)s->st_blksize;
    g->atime=(GuestTimespec){s->st_atim.tv_sec,s->st_atim.tv_nsec};
    g->mtime=(GuestTimespec){s->st_mtim.tv_sec,s->st_mtim.tv_nsec};
    g->ctime=(GuestTimespec){s->st_ctim.tv_sec,s->st_ctim.tv_nsec};
#endif
    g->birthtime=g->ctime;
}
static File *get(int fd) {
    if (fd<3 || fd>=MAX_FILES || !files[fd].used) return NULL;
    return &files[fd];
}
/* THEORDER_AUDIO_TRACE=1: sound file opens and failed reads (missing game sounds). */
static int audio_trace(void) { static int v=-1; if (v<0) { const char *e=getenv("THEORDER_AUDIO_TRACE"); v=e && e[0]=='1'; } return v; }
/* Game mounts (including linked mod overlays) are read-only. Saves use other mounts. */
static int game_path(const char *p) {
    if (!p || !*p) return 0;
    if (*p!='/') return 1;
    return (!strncmp(p,"/app0",5) && (!p[5] || p[5]=='/')) ||
           (!strncmp(p,"/hostapp",8) && (!p[8] || p[8]=='/'));
}
static int try_fallback_path(const char *in_path, char *out_path, size_t out_size) {
    /* If an asset was requested under /gpu/ (or /GPU/) 2690af50a36aa2b1 and not found,
     * fall back to /primary/3861c21fc34b7612/ where primary package assets reside. */
    const char *p = strstr(in_path, "/ps4/gpu/2690af50a36aa2b1/");
    if (!p) p = strstr(in_path, "/ps4/GPU/2690af50a36aa2b1/");
    if (!p) p = strstr(in_path, "\\ps4\\gpu\\2690af50a36aa2b1\\");
    if (!p) p = strstr(in_path, "\\ps4\\GPU\\2690af50a36aa2b1\\");
    if (p) {
        size_t prefix_len = (size_t)(p - in_path);
        char sep = p[0];
        const char *suffix = p + strlen("/ps4/gpu/2690af50a36aa2b1/");
        snprintf(out_path, out_size, "%.*s%cps4%cprimary%c3861c21fc34b7612%c%s",
                 (int)prefix_len, in_path, sep, sep, sep, sep, suffix);
        HostStat st;
        if (host_stat(out_path, &st) == 0 && S_ISREG(st.st_mode)) return 1;
    }
    return 0;
}
static int try_case_fallback(const char *in_path, char *out_path, size_t out_size) {
    /* Case-sensitivity fallback for host filesystems: /ps4/gpu/ <-> /ps4/GPU/ */
    const char *p = strstr(in_path, "/ps4/gpu/");
    if (p) {
        size_t prefix_len = (size_t)(p - in_path);
        const char *suffix = p + strlen("/ps4/gpu/");
        snprintf(out_path, out_size, "%.*s/ps4/GPU/%s", (int)prefix_len, in_path, suffix);
        HostStat st;
        if (host_stat(out_path, &st) == 0) return 1;
    }
    p = strstr(in_path, "/ps4/GPU/");
    if (p) {
        size_t prefix_len = (size_t)(p - in_path);
        const char *suffix = p + strlen("/ps4/GPU/");
        snprintf(out_path, out_size, "%.*s/ps4/gpu/%s", (int)prefix_len, in_path, suffix);
        HostStat st;
        if (host_stat(out_path, &st) == 0) return 1;
    }
    return 0;
}
/* All operations return >=0 or -(host errno); wrappers adapt the convention. */
static int64_t do_open_impl(const char *guest,int flags,int mode) {
    if (game_path(guest) && (flags & (3|0x8|0x200|0x400|0x800))) return -EROFS;
    char path[1024];
    int e=translate(guest,path,sizeof(path));
    if (e) return -e;
#ifdef _WIN32
    /* Windows cannot open a directory as a CRT descriptor: directories are listings only. */
    (void)mode;
    HostStat s;
    Listing *dir=NULL;
    int host=-1;
    if (!host_stat(path,&s) && S_ISDIR(s.st_mode)) {
        if (flags&3) return -EISDIR;
        if (!(dir=list_directory(path))) return -EACCES;
    } else if (flags&0x20000) {
        e=errno==ENOENT ? ENOENT : ENOTDIR;
        if (e==ENOENT) { ++missing; printf("Runtime: open(%s) -> not found\n",guest); }
        return -e;
    } else {
        host=open(path,host_flags(flags)&~O_DIRECTORY,_S_IREAD|_S_IWRITE);
        if (host<0 && errno==ENOENT) {
            char fallback[1024];
            if (try_fallback_path(path,fallback,sizeof(fallback)) || try_case_fallback(path,fallback,sizeof(fallback))) {
                host=open(fallback,host_flags(flags)&~O_DIRECTORY,_S_IREAD|_S_IWRITE);
                if (host>=0) printf("Runtime: fallback asset open(%s) -> %s\n",guest,fallback);
            }
        }
        if (host<0) {
            e=errno;
            if (e==ENOENT) { ++missing; printf("Runtime: open(%s) -> not found\n",guest); }
            return -e;
        }
        if (host_fstat(host,&s)) memset(&s,0,sizeof(s));
    }
#else
    int host=open(path,host_flags(flags),mode ? mode : 0644);
    if (host<0 && errno==ENOENT) {
        char fallback[1024];
        if (try_fallback_path(path,fallback,sizeof(fallback)) || try_case_fallback(path,fallback,sizeof(fallback))) {
            host=open(fallback,host_flags(flags),mode ? mode : 0644);
            if (host>=0) printf("Runtime: fallback asset open(%s) -> %s\n",guest,fallback);
        }
    }
    if (host<0) {
        e=errno;
        if (e==ENOENT) { ++missing; printf("Runtime: open(%s) -> not found\n",guest); }
        return -e;
    }
    struct stat s;
    Listing *dir=NULL;
    if (!fstat(host,&s) && S_ISDIR(s.st_mode)) dir=list_directory(path);
#endif
    pthread_mutex_lock(&lock);
    int fd=-1;
    for (int i=3;i<MAX_FILES;++i) if (!files[i].used) { fd=i; break; }
    if (fd<0) { pthread_mutex_unlock(&lock); if (host>=0) close(host); free_listing(dir); return -EMFILE; }
    files[fd]=(File){.used=1,.host=host,.dir=dir};
    snprintf(files[fd].path,sizeof(files[fd].path),"%s",guest);
    ++opens;
    pthread_mutex_unlock(&lock);
    if (audio_trace() && strstr(guest,"sound/")) printf("Audio trace: open(%s) -> fd %d, %lld bytes\n",guest,fd,(long long)s.st_size);
    const char *mod_trace=getenv("THEORDER_MOD_TRACE"), *mod_root=getenv("THEORDER_MODS_DIR");
    if (mod_trace && mod_trace[0]=='1' && mod_root) {
        char actual[PATH_MAX],root[PATH_MAX];
        static unsigned traced;
        if (realpath(path,actual) && realpath(mod_root,root)) {
            size_t n=strlen(root);
            if (!strncmp(actual,root,n) && (actual[n]=='/' || actual[n]=='\\') &&
                __atomic_fetch_add(&traced,1,__ATOMIC_RELAXED)<32)
                printf("Mods: open %s -> %s\n",guest,actual);
        }
    }
    return fd;
}
static int64_t do_close(int fd) {
    if (fd>=0 && fd<3) return 0;
    pthread_mutex_lock(&lock);
    File *f=get(fd);
    if (!f) { pthread_mutex_unlock(&lock); return -EBADF; }
    if (f->host>=0) close(f->host);
    free_listing(f->dir);
    free_patch(f->patch);
    if (f->tracked) pthread_mutex_destroy(&f->io);
    char listed[512]="";
    if (f->listed) snprintf(listed,sizeof(listed),"%s",f->path);
    *f=(File){0};
    pthread_mutex_unlock(&lock);
    if (listed[0]) list_advance(listed);
    return 0;
}
static int host_fd(int fd) {
    if (fd>=0 && fd<3) return fd;
    File *f=get(fd);
    return f ? f->host : -1;
}
#ifdef _WIN32
/* The CRT reads and writes at most INT_MAX bytes per call. */
static ssize_t host_read(int h,void *buffer,uint64_t size) { return read(h,buffer,(unsigned)(size>0x7ffff000 ? 0x7ffff000 : size)); }
static ssize_t host_write(int h,const void *buffer,uint64_t size) { return write(h,buffer,(unsigned)(size>0x7ffff000 ? 0x7ffff000 : size)); }
#else
#define host_read read
#define host_write write
#endif
/* Pages of the destination may be write-protected for GPU tracking: the kernel's copy then
 * fails with EFAULT instead of faulting to our handler. A user-mode write to each page first
 * goes through the handler, which unprotects it (and records the upcoming write). */
static void touch_for_write(void *buffer,uint64_t size) {
    if (!size) return;
    runtime_memory_cpu_write((uintptr_t)buffer,size);
    uintptr_t p=(uintptr_t)buffer & ~(uintptr_t)4095, end=(uintptr_t)buffer+size;
    for (; p<end; p+=4096) {
        volatile unsigned char *b=(volatile unsigned char *)(p<(uintptr_t)buffer ? (uintptr_t)buffer : p);
        *b=*b;
    }
}
static uint64_t now_ms(void);
/* Records a read for the hang report (racy counters: diagnostics only). */
static void note_read(File *f,uint64_t offset,uint64_t size,int64_t result) {
    if (!f) return;
    ++f->reads; if (result>0) f->bytes+=(uint64_t)result;
    f->last_offset=offset; f->last_size=size; f->last_result=result; f->last_ms=now_ms();
}
/* Failed reads of game files are logged: the game retries a file it cannot read for ever. */
static void read_failed(const File *f,uint64_t size,int64_t error) {
    static unsigned logged;
    if (__atomic_fetch_add(&logged,1,__ATOMIC_RELAXED)<32)
        printf("Runtime: read of %s (%llu bytes) failed: errno %lld\n",f ? f->path : "?",
               (unsigned long long)size,(long long)-error);
}
static int64_t do_read(int fd,void *buffer,uint64_t size) {
    int h=host_fd(fd);
    if (h<0) return -EBADF;
    touch_for_write(buffer,size);
    File *pf=fd>=3 ? get(fd) : NULL;
    if (pf && pf->tracked) {
        pthread_mutex_lock(&pf->io);
        int64_t r;
        const uint64_t at=pf->vpos;
        if (pf->patch) r=patched_pread(pf->patch,h,buffer,size,pf->vpos);
        else r=guest_pread(h,buffer,size,pf->vpos);
        if (r>0) pf->vpos+=(uint64_t)r;
        note_read(pf,at,size,r);
        pthread_mutex_unlock(&pf->io);
        if (r>0) { __atomic_add_fetch(&reads,1,__ATOMIC_RELAXED); __atomic_add_fetch(&bytes_read,(uint64_t)r,__ATOMIC_RELAXED); }
        if (r<0) read_failed(pf,size,r);
        return r;
    }
    ssize_t n=host_read(h,buffer,size);
    if (n<0 && errno==EFAULT) { /* protected guest memory: as guest_pread, from the current offset */
        const int64_t at=host_lseek(h,0,SEEK_CUR);
        const int64_t r=at<0 ? -EFAULT : guest_pread(h,buffer,size,(uint64_t)at);
        if (r>=0) { host_lseek(h,at+r,SEEK_SET); n=(ssize_t)r; } else errno=(int)-r;
    }
    if (n<0) { read_failed(pf,size,-errno); return -errno; }
    __atomic_add_fetch(&reads,1,__ATOMIC_RELAXED); __atomic_add_fetch(&bytes_read,(uint64_t)n,__ATOMIC_RELAXED);
    return n;
}
static int64_t do_pread(int fd,void *buffer,uint64_t size,int64_t offset) {
    int h=host_fd(fd);
    if (h<0) return -EBADF;
    touch_for_write(buffer,size);
    File *pf=fd>=3 ? get(fd) : NULL;
    if (offset<0) return -EINVAL;
    if (pf && pf->patch) {
        const int64_t r=patched_pread(pf->patch,h,buffer,size,(uint64_t)offset);
        note_read(pf,(uint64_t)offset,size,r);
        return r;
    }
    const int64_t n=guest_pread(h,buffer,size,(uint64_t)offset);
    note_read(pf,(uint64_t)offset,size,n);
    if (n<0) { read_failed(pf,size,n); return n; }
    __atomic_add_fetch(&reads,1,__ATOMIC_RELAXED); __atomic_add_fetch(&bytes_read,(uint64_t)n,__ATOMIC_RELAXED);
    return n;
}
/* The game's console lines: one said over and over (Red Dead Redemption 2 retrying a load
 * prints the same error millions of times, gigabytes of log) is written once and counted. */
static int console_repeat(int h,const void *buffer,uint64_t size) {
    static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
    static char last[512];
    static uint64_t last_size, repeats;
    static int enabled=-1; /* THEORDER_BRINGUP=1 only: PROTOTYPE's log stays as the game writes it */
    if (enabled<0) { const char *v=getenv("THEORDER_BRINGUP"); enabled=v && *v && *v!='0'; }
    if (!enabled || (h!=1 && h!=2) || size>sizeof(last)) return 0;
    pthread_mutex_lock(&lock);
    int same=size==last_size && !memcmp(last,buffer,(size_t)size);
    if (same) {
        if (++repeats%1000000==0) {
            char note[96];
            int k=snprintf(note,sizeof(note),"(the line above, %llu times so far)\n",(unsigned long long)repeats);
            host_write(h,note,(size_t)k);
        }
    } else {
        if (repeats) {
            char note[96];
            int k=snprintf(note,sizeof(note),"(the line above, %llu more times)\n",(unsigned long long)repeats);
            host_write(h,note,(size_t)k);
        }
        memcpy(last,buffer,(size_t)size);
        last_size=size;
        repeats=0;
    }
    pthread_mutex_unlock(&lock);
    return same;
}
static int64_t do_write(int fd,const void *buffer,uint64_t size) {
    int h=host_fd(fd);
    if (h<0) return -EBADF;
    if (console_repeat(h,buffer,size)) { __atomic_add_fetch(&writes,1,__ATOMIC_RELAXED); return (int64_t)size; }
    ssize_t n=host_write(h,buffer,size);
    if (n<0) return -errno;
    __atomic_add_fetch(&writes,1,__ATOMIC_RELAXED);
    return n;
}
static int64_t do_pwrite(int fd,const void *buffer,uint64_t size,int64_t offset) {
    int h=host_fd(fd);
    if (h<0) return -EBADF;
    ssize_t n=pwrite(h,buffer,size,offset);
    return n<0 ? -errno : n;
}
static int64_t do_lseek(int fd,int64_t offset,int whence) {
    File *f=get(fd);
    if (!f) return -EBADF;
    if (whence<0 || whence>2) return -EINVAL;
    if (f->dir) {
        /* Directory offsets are entry indices for getdirentries. */
        if (whence==0 && offset>=0) { f->position=(size_t)offset; return offset; }
        return -EINVAL;
    }
    if (f->tracked) {
        int64_t end=0;
        if (whence==2) {
            HostStat st;
            if (f->patch) end=(int64_t)f->patch->vsize;
            else if (host_fstat(f->host,&st)) return -errno;
            else end=(int64_t)st.st_size;
        }
        pthread_mutex_lock(&f->io);
        const int64_t base=whence==0 ? 0 : whence==1 ? (int64_t)f->vpos : end;
        int64_t r=-EINVAL;
        if (base+offset>=0) { f->vpos=(uint64_t)(base+offset); r=(int64_t)f->vpos; }
        pthread_mutex_unlock(&f->io);
        return r;
    }
    int64_t r=host_lseek(f->host,offset,whence);
    return r<0 ? -errno : r;
}
static int64_t do_fstat(int fd,GuestStat *out) {
    int h=host_fd(fd);
    HostStat s;
#ifdef _WIN32
    if (h<0) { /* directory: a listing only, stat the path it was opened with */
        File *f=get(fd); char path[1024];
        if (!f || !f->dir) return -EBADF;
        if (!out) return -EFAULT;
        if (translate(f->path,path,sizeof(path)) || host_stat(path,&s)) return -EBADF;
        convert_stat(&s,out); return 0;
    }
#else
    if (h<0) return -EBADF;
#endif
    if (!out) return -EFAULT;
    if (host_fstat(h,&s)) return -errno;
    convert_stat(&s,out);
    File *pf=fd>=3 ? get(fd) : NULL;
    if (pf && pf->patch) out->size=(int64_t)pf->patch->vsize;
    return 0;
}
static int64_t do_stat_impl(const char *guest,GuestStat *out) {
    char path[1024]; HostStat s;
    int e=translate(guest,path,sizeof(path));
    if (e) return -e;
    if (!out) return -EFAULT;
    if (host_stat(path,&s)) {
        char fallback[1024];
        if (try_fallback_path(path,fallback,sizeof(fallback)) || try_case_fallback(path,fallback,sizeof(fallback))) {
            if (host_stat(fallback,&s)==0) {
                convert_stat(&s,out);
                return 0;
            }
        }
        return -errno;
    }
    convert_stat(&s,out);
    if (S_ISREG(s.st_mode) && list_used) {
        /* A film from a list: its size as it will be shown (silent_film), else the game's own file's. */
#ifdef _WIN32
        int fd=open(path,O_RDONLY|O_BINARY);
#else
        int fd=open(path,O_RDONLY|O_CLOEXEC);
#endif
        Patch *p=fd>=0 ? silent_film(fd,(uint64_t)s.st_size) : NULL;
        if (fd>=0) close(fd);
        if (p) { out->size=(int64_t)p->vsize; free_patch(p); return 0; }
        list_off=1;
        const int64_t own=do_stat_impl(guest,out);
        list_off=0;
        return own;
    }
    if (S_ISREG(s.st_mode)) {
        Patch *p=open_patch(guest,(uint64_t)s.st_size);
        if (p) { out->size=(int64_t)p->vsize; free_patch(p); }
    }
    return 0;
}
/* PROTO_TRACE_FILES=1 prints every guest open/stat and its result. */
static int trace_files(void) { static int t=-1; if (t<0) { const char *e=getenv("PROTO_TRACE_FILES"); t=e && *e=='1'; } return t; }
/* The last opens, for the F10 hang report. */
enum { RECENT_OPENS=24 };
static struct { char path[160]; int64_t result; uint64_t ms; } recent[RECENT_OPENS];
static unsigned recent_next;
static uint64_t now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return (uint64_t)t.tv_sec*1000+(uint64_t)t.tv_nsec/1000000; }
void runtime_file_report_recent(void) {
    pthread_mutex_lock(&lock);
    const uint64_t now=now_ms();
    for (unsigned i=0;i<RECENT_OPENS;++i) {
        unsigned n=(recent_next+i)%RECENT_OPENS;
        if (recent[n].path[0])
            fprintf(stderr,"  opened %s -> %lld, %.1f s ago\n",recent[n].path,(long long)recent[n].result,
                    (double)(now-recent[n].ms)/1000.0);
    }
    /* the files open now and how far they were read (a load waiting on a file stops early) */
    for (int fd=3;fd<MAX_FILES;++fd) {
        const File *f=&files[fd];
        if (!f->used || f->dir) continue;
        HostStat st; long long size=-1;
        if (f->host>=0 && !host_fstat(f->host,&st)) size=(long long)st.st_size;
        if (f->patch) size=(long long)f->patch->vsize;
        fprintf(stderr,"  open fd %d %s: size %lld, position %llu, %llu reads (%llu bytes), opened %.1f s ago",
                fd,f->path,size,(unsigned long long)f->vpos,(unsigned long long)f->reads,
                (unsigned long long)f->bytes,(double)(now-f->opened_ms)/1000.0);
        if (f->reads)
            fprintf(stderr,"; last read %llu bytes at %llu -> %lld, %.1f s ago",(unsigned long long)f->last_size,
                    (unsigned long long)f->last_offset,(long long)f->last_result,(double)(now-f->last_ms)/1000.0);
        fputc('\n',stderr);
    }
    pthread_mutex_unlock(&lock);
}
int runtime_file_stalled(unsigned ms,char *path,size_t size) {
    int found=0;
    pthread_mutex_lock(&lock);
    const uint64_t now=now_ms();
    for (int fd=3;fd<MAX_FILES && !found;++fd) {
        const File *f=&files[fd];
        const size_t n=strlen(f->path);
        if (!f->used || f->dir || !f->tracked || !f->reads || n<3 || strcmp(f->path+n-3,".rz")) continue;
        HostStat st;
        if (f->host<0 || host_fstat(f->host,&st) || f->bytes>=(uint64_t)st.st_size) continue;
        if (now-f->last_ms<ms || now-f->opened_ms<ms) continue;
        snprintf(path,size,"%s",f->path);
        found=1;
    }
    pthread_mutex_unlock(&lock);
    return found;
}
static int64_t do_close(int fd);
static int64_t do_open(const char *guest,int flags,int mode) {
    int64_t r=do_open_impl(guest,flags,mode);
    if (r>=3) {
        File *f=get((int)r);
        HostStat st;
        if (f && f->host>=0 && !f->dir && !(flags & 3) && !host_fstat(f->host,&st) && S_ISREG(st.st_mode)) {
            int listed=list_used;   /* (this thread's translate() for this open) */
            Patch *p=NULL;
            if (listed) {
                p=silent_film(f->host,(uint64_t)st.st_size);
                static unsigned logged;
                if (__atomic_fetch_add(&logged,1,__ATOMIC_RELAXED)<24) {
                    if (p) printf("Runtime: %s is %s this time (a list of the port's), shown without its sound tracks: %llu of %lld bytes\n",
                                  guest,list_target,(unsigned long long)p->vsize,(long long)st.st_size);
                    else printf("Runtime: %s: %s is not a film that can be shown without its sound, the game's own file instead\n",
                                guest,list_target);
                }
                if (!p) {   /* the game's own file after all (and another line next time) */
                    do_close((int)r);
                    list_advance(guest);
                    list_off=1;
                    r=do_open_impl(guest,flags,mode);
                    list_off=0;
                    f=r>=3 ? get((int)r) : NULL;
                    listed=0;
                    if (!f || f->host<0 || host_fstat(f->host,&st)) f=NULL;
                }
            }
            if (f && !listed && game_path(guest)) p=open_patch(guest,(uint64_t)st.st_size);
            if (f) {
            pthread_mutex_lock(&lock);
            pthread_mutex_init(&f->io,NULL);
            f->listed=listed;
            f->patch=p; f->vpos=0; f->tracked=1;
            f->opened_ms=now_ms();
            pthread_mutex_unlock(&lock);
            }
        }
    }
    pthread_mutex_lock(&lock);
    snprintf(recent[recent_next].path,sizeof(recent[recent_next].path),"%s",guest ? guest : "");
    recent[recent_next].result=r;
    recent[recent_next].ms=now_ms();
    recent_next=(recent_next+1)%RECENT_OPENS;
    pthread_mutex_unlock(&lock);
    if (trace_files()) printf("File: open %s flags=0x%x -> %lld\n",guest,flags,(long long)r);
    return r;
}
static int64_t do_stat(const char *guest,GuestStat *out) {
    int64_t r=do_stat_impl(guest,out);
    if (trace_files()) printf("File: stat %s -> %lld\n",guest,(long long)r);
    return r;
}
static int64_t do_getdents(int fd,char *buffer,uint64_t size,int64_t *basep) {
    pthread_mutex_lock(&lock);
    File *f=get(fd);
    int64_t result=0;
    if (!f) result=-EBADF;
    else if (!f->dir) result=-EINVAL;
    else if (!buffer) result=-EFAULT;
    else if (size<512) result=-EINVAL;
    else {
        if (basep) *basep=(int64_t)f->position;
        uint64_t written=0;
        while (f->position<f->dir->count) {
            const char *name=f->dir->names+f->dir->offsets[f->position];
            size_t n=strlen(name); if (n>255) n=255;
            uint16_t reclen=(uint16_t)((8+n+1+7)&~(size_t)7);
            if (written+reclen>size) break;
            char *p=buffer+written;
            memset(p,0,reclen);
            uint32_t ino=(uint32_t)f->position+1;
            memcpy(p,&ino,4); memcpy(p+4,&reclen,2);
            p[6]=(char)f->dir->types[f->position]; p[7]=(char)n;
            memcpy(p+8,name,n);
            written+=reclen; ++f->position;
        }
        result=(int64_t)written;
    }
    pthread_mutex_unlock(&lock);
    return result;
}
static int64_t path_op(const char *guest,int op,int mode) {
    if (game_path(guest)) return -EROFS;
    char path[1024];
    int e=translate(guest,path,sizeof(path));
    if (e) return -e;
    int r= op==0 ? mkdir(path,mode ? mode : 0755) : op==1 ? rmdir(path) : unlink(path);
    return r ? -errno : 0;
}
static int64_t do_rename(const char *from,const char *to) {
    if (game_path(from) || game_path(to)) return -EROFS;
    char a[1024],b[1024];
    int e=translate(from,a,sizeof(a));
    if (!e) e=translate(to,b,sizeof(b));
    if (e) return -e;
#ifdef _WIN32
    /* POSIX rename replaces an existing target; the CRT's fails. */
    return MoveFileExA(a,b,MOVEFILE_REPLACE_EXISTING) ? 0 : -compat_errno_from_win32(GetLastError());
#else
    return rename(a,b) ? -errno : 0;
#endif
}
static int64_t do_ftruncate(int fd,int64_t length) {
    int h=host_fd(fd);
    if (h<0) return -EBADF;
#ifdef _WIN32
    return _chsize_s(h,length) ? -errno : 0;
#else
    return ftruncate(h,length) ? -errno : 0;
#endif
}
static int64_t do_truncate(const char *guest,int64_t length) {
    if (game_path(guest)) return -EROFS;
    char path[1024];
    int e=translate(guest,path,sizeof(path));
    if (e) return -e;
#ifdef _WIN32
    int h=open(path,O_RDWR|O_BINARY);
    if (h<0) return -errno;
    int r=_chsize_s(h,length) ? -errno : 0;
    close(h);
    return r;
#else
    return truncate(path,length) ? -errno : 0;
#endif
}
static int64_t do_fsync(int fd) { int h=host_fd(fd); if (h<0) return -EBADF; return fsync(h) ? -errno : 0; }
static int64_t do_access(const char *guest,int mode) {
    char path[1024];
    int e=translate(guest,path,sizeof(path));
    if (e) return -e;
#ifdef _WIN32
    return access(path,mode&6) ? -errno : 0; /* X_OK is invalid for the CRT */
#else
    return access(path,mode&7) ? -errno : 0;
#endif
}

/* Convention adapters: sceKernel* -> Orbis error codes, POSIX -> -1 + errno. */
static int64_t sce(int64_t r) { return r<0 ? ERR(runtime_guest_errno((int)-r)) : r; }
static int64_t posix(int64_t r) { if (r<0) { *runtime_errno()=runtime_guest_errno((int)-r); return -1; } return r; }
#define PAIR(name,params,args) \
    static ABI int64_t sce_##name params { return sce(do_##name args); } \
    static ABI int64_t posix_##name params { return posix(do_##name args); }
PAIR(open,(const char *p,int f,int m),(p,f,m))
PAIR(close,(int fd),(fd))
PAIR(read,(int fd,void *b,uint64_t n),(fd,b,n))
PAIR(pread,(int fd,void *b,uint64_t n,int64_t o),(fd,b,n,o))
PAIR(write,(int fd,const void *b,uint64_t n),(fd,b,n))
PAIR(pwrite,(int fd,const void *b,uint64_t n,int64_t o),(fd,b,n,o))
PAIR(lseek,(int fd,int64_t o,int w),(fd,o,w))
PAIR(fstat,(int fd,GuestStat *s),(fd,s))
PAIR(stat,(const char *p,GuestStat *s),(p,s))
PAIR(getdents,(int fd,char *b,uint64_t n,int64_t *base),(fd,b,n,base))
PAIR(rename,(const char *a,const char *b),(a,b))
PAIR(ftruncate,(int fd,int64_t l),(fd,l))
PAIR(truncate,(const char *p,int64_t l),(p,l))
PAIR(fsync,(int fd),(fd))
static ABI int64_t posix_access(const char *p,int m) { return posix(do_access(p,m)); }
static ABI int64_t sce_mkdir(const char *p,int m) { return sce(path_op(p,0,m)); }
static ABI int64_t posix_mkdir(const char *p,int m) { return posix(path_op(p,0,m)); }
static ABI int64_t sce_rmdir(const char *p) { return sce(path_op(p,1,0)); }
static ABI int64_t posix_rmdir(const char *p) { return posix(path_op(p,1,0)); }
static ABI int64_t sce_unlink(const char *p) { return sce(path_op(p,2,0)); }
static ABI int64_t posix_unlink(const char *p) { return posix(path_op(p,2,0)); }
static ABI int32_t sce_check_reachability(const char *p) {
    GuestStat s; return (int32_t)sce(do_stat(p,&s));
}

static const RuntimeExport exports[]={
    {"sceKernelOpen",sce_open}, {"open",posix_open}, {"_open",posix_open},
    {"sceKernelClose",sce_close}, {"close",posix_close}, {"_close",posix_close},
    {"sceKernelRead",sce_read}, {"read",posix_read}, {"_read",posix_read},
    {"sceKernelPread",sce_pread}, {"pread",posix_pread},
    {"sceKernelWrite",sce_write}, {"write",posix_write}, {"_write",posix_write},
    {"sceKernelPwrite",sce_pwrite}, {"pwrite",posix_pwrite},
    {"sceKernelLseek",sce_lseek}, {"lseek",posix_lseek},
    {"sceKernelFstat",sce_fstat}, {"fstat",posix_fstat},
    {"sceKernelStat",sce_stat}, {"stat",posix_stat},
    {"sceKernelGetdirentries",sce_getdents}, {"getdirentries",posix_getdents},
    {"sceKernelRename",sce_rename}, {"rename",posix_rename},
    {"sceKernelFtruncate",sce_ftruncate}, {"ftruncate",posix_ftruncate},
    {"sceKernelTruncate",sce_truncate}, {"truncate",posix_truncate},
    {"sceKernelFsync",sce_fsync}, {"fsync",posix_fsync},
    {"access",posix_access}, {"sceKernelCheckReachability",sce_check_reachability},
    {"sceKernelMkdir",sce_mkdir}, {"mkdir",posix_mkdir},
    {"sceKernelRmdir",sce_rmdir}, {"rmdir",posix_rmdir},
    {"sceKernelUnlink",sce_unlink}, {"unlink",posix_unlink},
};
uintptr_t runtime_file_resolve(const char *name) { return RUNTIME_LOOKUP(exports,name); }
/* Host-side helpers for other modules (e.g. SaveData, Fios). */
int64_t runtime_file_open(const char *p,int f,int m) { return do_open(p,f,m); }
int64_t runtime_file_close(int fd) { return do_close(fd); }
int64_t runtime_file_read(int fd,void *b,uint64_t n) { return do_read(fd,b,n); }
int64_t runtime_file_pread(int fd,void *b,uint64_t n,int64_t o) { return do_pread(fd,b,n,o); }
int64_t runtime_file_write(int fd,const void *b,uint64_t n) { return do_write(fd,b,n); }
int64_t runtime_file_lseek(int fd,int64_t o,int w) { return do_lseek(fd,o,w); }
int64_t runtime_file_stat(const char *p,void *s) { return do_stat(p,s); }
int64_t runtime_file_fstat(int fd,void *s) { return do_fstat(fd,s); }
int64_t runtime_file_getdents(int fd,char *b,uint64_t n,int64_t *base) { return do_getdents(fd,b,n,base); }
int runtime_file_translate(const char *guest,char *out,size_t size) { return translate(guest,out,size); }
void runtime_file_report(void) {
    printf("Runtime: files opened=%zu, reads=%zu (%llu bytes), writes=%zu, not found=%zu\n",
           opens,reads,(unsigned long long)bytes_read,writes,missing);
}

