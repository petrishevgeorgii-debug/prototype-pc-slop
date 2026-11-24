/* libSceNpTrophy: the game's own trophy set, kept on this PC like the PS4 keeps it.
 *   /app0/sce_sys/trophy/trophyNN.trp   the set's pictures (PNG): the game's trophy list asks for
 *                                        them, and the unlock pop-up over the game shows them
 *   <user>/trophies/<NP comm id>.txt     what is unlocked: "<id> <unix time>" a line (written here)
 *   <user>/trophies/<NP comm id>.tsv     names, grades and descriptions (scripts/trophies.py: the port's
 *                                        data/trophies, or shadPS4's), Russian ones after the English when
 *                                        the game speaks Russian; without it a trophy is "Trophy N"
 * The set is trophyNN.trp for the context's service label, else the running game's (PROTOTYPE 01,
 * PROTOTYPE 2 02: THEORDER_EBOOT names prototype2_ps4f.elf), else the first one there is; its NP
 * comm id (the name of its files) comes from sce_sys/npbind.dat. One set per process: one game runs.
 * Unlocking every other trophy unlocks the platinum (its grade from the names, else trophy 0), as
 * the console does. */
#define _GNU_SOURCE
#include "runtime.h"
#include "gpu/theordergpu.h"
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

#define TROPHY_INVALID ((int32_t)0x80551604)        /* INVALID_ARGUMENT */
#define TROPHY_SMALL_BUFFER ((int32_t)0x80551605)   /* INSUFFICIENT_BUFFER */
#define TROPHY_NO_ICON ((int32_t)0x80551608)        /* what the port answered before icons existed */
#define TROPHY_BAD_ID ((int32_t)0x8055160A)         /* INVALID_TROPHY_ID */
#define TROPHY_MAX 128
#define RTC_UNIX_EPOCH 62135596800ULL               /* SceRtcTick: microseconds since 0001-01-01 */

enum { GRADE_UNKNOWN, GRADE_PLATINUM, GRADE_GOLD, GRADE_SILVER, GRADE_BRONZE };

typedef struct { uint64_t offset, size; } Entry;
static struct {
    int loaded, count, named;
    char trp[640], id[32], title[128];
    Entry game_icon, icon[TROPHY_MAX];
    unsigned char grade[TROPHY_MAX], hidden[TROPHY_MAX];
    char *name[TROPHY_MAX], *detail[TROPHY_MAX];
    int64_t unlocked[TROPHY_MAX]; /* unix time; 0 locked */
} set;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static int next_id=1;
static int new_id(void) { pthread_mutex_lock(&lock); int id=next_id++; pthread_mutex_unlock(&lock); return id; }

static uint64_t be(const unsigned char *p, int n) { uint64_t v=0; while (n--) v=v<<8|*p++; return v; }

/* The TRP's table: [name 32][offset 8][size 8][flags 4][pad 12] from 0x60, big-endian. */
static int read_trp(const char *path) {
    FILE *f=fopen(path,"rb");
    if (!f) return -1;
    unsigned char head[0x60], e[64];
    int ok=fread(head,1,sizeof(head),f)==sizeof(head) && be(head,4)==0xDCA24D00;
    unsigned entries=ok ? (unsigned)be(head+16,4) : 0, size=ok ? (unsigned)be(head+20,4) : 0;
    if (size!=64) ok=0;
    for (unsigned i=0;ok && i<entries && i<4096;++i) {
        if (fseek(f,0x60+(long)i*64,SEEK_SET) || fread(e,1,64,f)!=64) break;
        char name[33]; memcpy(name,e,32); name[32]=0;
        Entry entry={be(e+32,8),be(e+40,8)};
        unsigned n;
        if (!strcmp(name,"ICON0.PNG")) set.game_icon=entry;
        else if (sscanf(name,"TROP%3u.PNG",&n)==1 && n<TROPHY_MAX) {
            set.icon[n]=entry;
            if ((int)n>=set.count) set.count=(int)n+1;
        }
    }
    fclose(f);
    return ok ? 0 : -1;
}

/* npbind.dat: entries of 0x180 bytes from 0x80, tag 0x10 the NP comm id, 0x11 its trophy number. */
static void np_comm_id(int number) {
    char path[640];
    snprintf(set.id,sizeof(set.id),"trophy%02d",number);
    if (runtime_file_host_path("/app0/sce_sys/npbind.dat",path,sizeof(path))) return;
    FILE *f=fopen(path,"rb");
    if (!f) return;
    unsigned char data[0x80+16*0x180];
    size_t n=fread(data,1,sizeof(data),f);
    fclose(f);
    for (size_t at=0x80;at+0x30<=n;at+=0x180) {
        const unsigned char *e=data+at;
        if (be(e,2)!=0x10 || be(e+16,2)!=0x11) continue;
        size_t id_len=(size_t)be(e+2,2), num_len=(size_t)be(e+18,2);
        if (id_len>12 || num_len>12) continue;
        char id[16]={0}, num[16]={0};
        memcpy(id,e+4,id_len); memcpy(num,e+20,num_len);
        if (atoi(num)==number && id[0]) { snprintf(set.id,sizeof(set.id),"%s",id); return; }
    }
}

static void user_path(char *out, size_t size, const char *suffix) {
    snprintf(out,size,"%s/trophies/%s%s",runtime_file_user_dir(),set.id,suffix);
}

static char *field(char **line) {
    char *start=*line, *tab=strchr(start,'\t');
    if (tab) { *tab=0; *line=tab+1; } else *line=start+strlen(start);
    return start;
}
/* The game's language is Russian (THEORDER_LANGUAGE 8): the names' Russian columns. */
static int russian(void) { const char *lang=getenv("THEORDER_LANGUAGE"); return lang && !strcmp(lang,"8"); }
static void read_names(void) {
    char path[700], line[4096];
    const int ru=russian();
    user_path(path,sizeof(path),".tsv");
    FILE *f=fopen(path,"rb");
    if (!f) return;
    while (fgets(line,sizeof(line),f)) {
        line[strcspn(line,"\r\n")]=0;
        char *p=line, *first=field(&p);
        if (!strcmp(first,"title")) {
            const char *en=field(&p), *other=field(&p);
            snprintf(set.title,sizeof(set.title),"%s",ru && *other ? other : en);
            continue;
        }
        char *end; long id=strtol(first,&end,10);
        if (*end || id<0 || id>=TROPHY_MAX) continue;
        const char *grade=field(&p), *hidden=field(&p), *name=field(&p), *detail=field(&p);
        const char *name_ru=field(&p), *detail_ru=field(&p);
        if (ru && *name_ru) { name=name_ru; detail=*detail_ru ? detail_ru : detail; }
        set.grade[id]=*grade=='P' ? GRADE_PLATINUM : *grade=='G' ? GRADE_GOLD : *grade=='S' ? GRADE_SILVER :
                      *grade=='B' ? GRADE_BRONZE : GRADE_UNKNOWN;
        set.hidden[id]=*hidden=='1';
        free(set.name[id]); free(set.detail[id]);
        set.name[id]=strdup(name); set.detail[id]=strdup(detail);
        if ((int)id>=set.count) set.count=(int)id+1;
        set.named=1;
    }
    fclose(f);
}

static void read_unlocked(void) {
    char path[700], line[128];
    user_path(path,sizeof(path),".txt");
    FILE *f=fopen(path,"rb");
    if (!f) return;
    while (fgets(line,sizeof(line),f)) {
        int id; long long when;
        if (sscanf(line,"%d %lld",&id,&when)==2 && id>=0 && id<TROPHY_MAX && when>0) set.unlocked[id]=when;
    }
    fclose(f);
}
static void write_unlocked(void) {
    char dir[700], path[700], temp[720];
    snprintf(dir,sizeof(dir),"%s/trophies",runtime_file_user_dir());
    mkdir(dir,0755);
    user_path(path,sizeof(path),".txt");
    snprintf(temp,sizeof(temp),"%s.new",path);
    FILE *f=fopen(temp,"wb");
    if (!f) { printf("Runtime: trophies: cannot write %s (%s)\n",path,strerror(errno)); return; }
    for (int i=0;i<TROPHY_MAX;++i) if (set.unlocked[i]) fprintf(f,"%d %lld\n",i,(long long)set.unlocked[i]);
    fclose(f);
    remove(path);
    rename(temp,path);
}

/* Which trophyNN.trp: the label's, the game's, any. lock held. */
static void load_set(uint32_t label) {
    if (set.loaded) return;
    set.loaded=1;
    const char *eboot=getenv("THEORDER_EBOOT");
    int game=eboot && strstr(eboot,"prototype2") ? 2 : 1;
    int tries[]={(int)label,game,0,1,2,3}, number=-1;
    for (size_t i=0;i<sizeof(tries)/sizeof(*tries) && number<0;++i) {
        char guest[64];
        if (tries[i]<0 || tries[i]>99) continue;
        snprintf(guest,sizeof(guest),"/app0/sce_sys/trophy/trophy%02d.trp",tries[i]);
        if (!runtime_file_host_path(guest,set.trp,sizeof(set.trp)) && !read_trp(set.trp)) number=tries[i];
    }
    if (number<0) {
        set.trp[0]=0;
        printf("Runtime: trophies: no trophy set for service label %u: unlocks are kept without pictures\n",label);
        number=game;
    }
    np_comm_id(number);
    read_names();
    read_unlocked();
    int unlocked=0;
    for (int i=0;i<set.count;++i) unlocked+=set.unlocked[i]!=0;
    printf("Runtime: trophies: set %s (trophy%02d, label %u): %d trophies, %d unlocked%s\n",set.id,number,label,
           set.count,unlocked,set.named ? "" : "; no names (the launcher's trophy key or shadPS4 files give them)");
}

/* A picture from the TRP (malloc'd); NULL when there is none. */
static unsigned char *read_png(const Entry *entry, uint64_t *size) {
    *size=0;
    if (!set.trp[0] || !entry->size || entry->size>(16u<<20)) return NULL;
    FILE *f=fopen(set.trp,"rb");
    if (!f) return NULL;
    unsigned char *data=malloc(entry->size);
    if (data && (fseek(f,(long)entry->offset,SEEK_SET) || fread(data,1,entry->size,f)!=entry->size)) { free(data); data=NULL; }
    fclose(f);
    if (data) *size=entry->size;
    return data;
}

static int platinum_id(void) {
    for (int i=0;i<set.count;++i) if (set.grade[i]==GRADE_PLATINUM) return i;
    return set.named || set.count<2 ? -1 : 0;
}

/* lock held */
static void announce(int id) {
    uint64_t size;
    unsigned char *png=read_png(&set.icon[id],&size);
    int grade=set.grade[id] ? set.grade[id] : id==platinum_id() ? GRADE_PLATINUM : GRADE_UNKNOWN;
    theordergpu_trophy_popup(id,set.name[id],grade,png,size);
    free(png);
}

static ABI int32_t trophy_context(int32_t *ctx,int32_t user,uint32_t label,uint64_t options) {
    (void)user; (void)options;
    if (!ctx) return TROPHY_INVALID;
    pthread_mutex_lock(&lock); load_set(label); pthread_mutex_unlock(&lock);
    *ctx=new_id(); return 0;
}
static ABI int32_t trophy_handle(int32_t *handle) { if (!handle) return TROPHY_INVALID; *handle=new_id(); return 0; }
static ABI int32_t trophy_register(int32_t ctx,int32_t handle,uint64_t options) { (void)ctx; (void)handle; (void)options; return 0; }

static ABI int32_t trophy_unlock(int32_t ctx,int32_t handle,int32_t id,int32_t *platinum) {
    (void)ctx; (void)handle;
    if (platinum) *platinum=-1;
    if (id<0 || id>=TROPHY_MAX) return TROPHY_BAD_ID;
    pthread_mutex_lock(&lock);
    load_set(0);
    if (set.unlocked[id]) {
        pthread_mutex_unlock(&lock);
        printf("Runtime: trophy %d was already unlocked\n",id);
        return 0;
    }
    set.unlocked[id]=(int64_t)time(NULL);
    if (id>=set.count) set.count=id+1;
    printf("Runtime: trophy %d unlocked%s%s\n",id,set.name[id] ? ": " : "",set.name[id] ? set.name[id] : "");
    announce(id);
    /* Every other trophy: the platinum comes with it. */
    int plat=platinum_id(), all=plat>=0 && !set.unlocked[plat];
    for (int i=0;all && i<set.count;++i) if (i!=plat && !set.unlocked[i]) all=0;
    if (all) {
        set.unlocked[plat]=set.unlocked[id];
        if (platinum) *platinum=plat;
        printf("Runtime: platinum trophy %d unlocked\n",plat);
        announce(plat);
    }
    write_unlocked();
    pthread_mutex_unlock(&lock);
    return 0;
}

/* The game's structures, each led by its size (filled as far as that size reaches). */
static uint64_t struct_size(const void *p) { uint64_t size; memcpy(&size,p,8); return size<4096 ? size : 0; }
static void put32(void *p, uint64_t size, size_t at, uint32_t value) { if (at+4<=size) memcpy((char *)p+at,&value,4); }
static void put_text(void *p, uint64_t size, size_t at, size_t max, const char *text) {
    if (!text || at+max>size) return;
    snprintf((char *)p+at,max,"%s",text);
}
static void clear(void *p, uint64_t size) { if (p && size>8) memset((char *)p+8,0,size-8); }

static ABI int32_t trophy_game_info(int32_t ctx,int32_t handle,void *details,void *data) {
    (void)ctx; (void)handle;
    uint32_t total[5]={0}, got[5]={0}, unlocked=0;
    pthread_mutex_lock(&lock);
    load_set(0);
    int plat=platinum_id();
    for (int i=0;i<set.count;++i) {
        int grade=set.grade[i] ? set.grade[i] : i==plat ? GRADE_PLATINUM : GRADE_BRONZE;
        total[grade]++;
        if (set.unlocked[i]) { got[grade]++; unlocked++; }
    }
    if (details) {
        uint64_t size=struct_size(details);
        clear(details,size);
        put32(details,size,12,(uint32_t)set.count);
        for (int g=1;g<=4;++g) put32(details,size,12+4*g,total[g]);
        put_text(details,size,32,128,set.title);
    }
    if (data) {
        uint64_t size=struct_size(data);
        clear(data,size);
        put32(data,size,8,unlocked);
        for (int g=1;g<=4;++g) put32(data,size,8+4*g,got[g]);
        put32(data,size,28,set.count ? unlocked*100u/(uint32_t)set.count : 0);
    }
    pthread_mutex_unlock(&lock);
    return 0;
}
static ABI int32_t trophy_info(int32_t ctx,int32_t handle,int32_t id,void *details,void *data) {
    (void)ctx; (void)handle;
    if (id<0 || id>=TROPHY_MAX) return TROPHY_BAD_ID;
    pthread_mutex_lock(&lock);
    load_set(0);
    if (details) {
        uint64_t size=struct_size(details);
        clear(details,size);
        put32(details,size,8,(uint32_t)id);
        put32(details,size,12,set.grade[id] ? set.grade[id] : id==platinum_id() ? GRADE_PLATINUM : GRADE_BRONZE);
        put32(details,size,16,(uint32_t)-1); /* no group */
        if (size>20) ((unsigned char *)details)[20]=set.hidden[id];
        put_text(details,size,24,128,set.name[id]);
        put_text(details,size,152,1024,set.detail[id]);
    }
    if (data) {
        uint64_t size=struct_size(data);
        clear(data,size);
        put32(data,size,8,(uint32_t)id);
        if (size>12) ((unsigned char *)data)[12]=set.unlocked[id]!=0;
        if (size>=24 && set.unlocked[id]) {
            uint64_t tick=((uint64_t)set.unlocked[id]+RTC_UNIX_EPOCH)*1000000ULL;
            memcpy((char *)data+16,&tick,8);
        }
    }
    pthread_mutex_unlock(&lock);
    return 0;
}
static ABI int32_t trophy_unlock_state(int32_t ctx,int32_t handle,uint32_t *flags,uint32_t *count) {
    if (!flags || !count) return TROPHY_INVALID;
    if (ctx<=0 || handle<=0) return TROPHY_INVALID;
    memset(flags,0,16);
    pthread_mutex_lock(&lock);
    load_set(0);
    for (int i=0;i<set.count;++i) if (set.unlocked[i]) flags[i>>5]|=1u<<(i&31);
    *count=(uint32_t)set.count;
    pthread_mutex_unlock(&lock);
    return 0;
}
static ABI int32_t trophy_group_info(int32_t ctx,int32_t handle,int32_t group,void *details,void *data) {
    (void)ctx; (void)handle; (void)group;
    if (details) clear(details,struct_size(details));
    if (data) clear(data,struct_size(data));
    return 0;
}
static ABI int32_t trophy_group_icon(int32_t ctx,int32_t handle,int32_t group,void *buffer,uint64_t *size) {
    (void)ctx; (void)handle; (void)group; (void)buffer; if (size) *size=0;
    return TROPHY_NO_ICON;
}

/* An icon: its size when buffer is NULL, else the PNG when it fits. */
static int32_t give_icon(const Entry *entry, void *buffer, uint64_t *size) {
    if (!size) return TROPHY_INVALID;
    pthread_mutex_lock(&lock);
    load_set(0);
    uint64_t length;
    unsigned char *png=read_png(entry,&length);
    pthread_mutex_unlock(&lock);
    if (!png) { *size=0; return TROPHY_NO_ICON; }
    int32_t result=0;
    if (buffer && *size<length) result=TROPHY_SMALL_BUFFER;
    else if (buffer) memcpy(buffer,png,length);
    *size=length;
    free(png);
    return result;
}
static ABI int32_t trophy_game_icon(int32_t ctx,int32_t handle,void *buffer,uint64_t *size) {
    (void)ctx; (void)handle; return give_icon(&set.game_icon,buffer,size);
}
static ABI int32_t trophy_icon(int32_t ctx,int32_t handle,int32_t id,void *buffer,uint64_t *size) {
    (void)ctx; (void)handle;
    if (id<0 || id>=TROPHY_MAX) return TROPHY_BAD_ID;
    return give_icon(&set.icon[id],buffer,size);
}
static ABI int32_t trophy_release(int32_t id) { return id>0 ? 0 : TROPHY_INVALID; }

static const RuntimeExport exports[]={
    {"sceNpTrophyCreateContext",trophy_context}, {"sceNpTrophyCreateHandle",trophy_handle},
    {"sceNpTrophyRegisterContext",trophy_register}, {"sceNpTrophyUnlockTrophy",trophy_unlock},
    {"sceNpTrophyGetGameInfo",trophy_game_info}, {"sceNpTrophyGetTrophyInfo",trophy_info},
    {"sceNpTrophyGetTrophyUnlockState",trophy_unlock_state},
    {"sceNpTrophyGetGroupInfo",trophy_group_info}, {"sceNpTrophyGetGroupIcon",trophy_group_icon},
    {"sceNpTrophyGetGameIcon",trophy_game_icon}, {"sceNpTrophyGetTrophyIcon",trophy_icon},
    {"sceNpTrophyAbortHandle",trophy_release}, {"sceNpTrophyDestroyHandle",trophy_release},
    {"sceNpTrophyDestroyContext",trophy_release},
};
uintptr_t runtime_trophy_resolve(const char *name) { return RUNTIME_LOOKUP(exports,name); }
