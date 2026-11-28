/* Exercise actual guest file operations on a linked overlay and writable saves. */
#include "../src/runtime_file.c"
#include <assert.h>
#include <stdlib.h>
static int32_t guest_errno;
int32_t *runtime_errno(void) { return &guest_errno; }
int32_t runtime_guest_errno(int e) { return e; }
void runtime_memory_cpu_write(uintptr_t address,uint64_t size) { (void)address; (void)size; }
uintptr_t runtime_lookup(const RuntimeExport *table,size_t n,const char *name) {
    for (size_t i=0;i<n;++i) if (!strcmp(table[i].name,name)) return (uintptr_t)table[i].function;
    return 0;
}
/* One descriptor shared by threads: seek+read in one, positioned reads in the other. */
static int shared_fd;
static void *pread_worker(void *arg) {
    (void)arg;
    unsigned char b[64];
    for (int i=0;i<20000;++i) {
        int64_t at=(i*7919)%60000;
        assert(do_pread(shared_fd,b,64,at)==64);
        for (int k=0;k<64;++k) assert(b[k]==(unsigned char)((at+k)%251));
    }
    return NULL;
}
/* A read into a write-protected page (GPU tracking) completes: the runtime's fault handler
 * unprotects on a user-mode write, as this test's handler does. */
#include <signal.h>
#include <sys/mman.h>
static char *guarded;
static void unprotect(int sig, siginfo_t *info, void *ctx) {
    (void)sig; (void)ctx;
    char *page=(char *)((uintptr_t)info->si_addr & ~(uintptr_t)4095);
    mprotect(page,4096,PROT_READ|PROT_WRITE);
}
static void test_protected_read(const char *game) {
    char path[600]; snprintf(path,sizeof(path),"%s/protected.bin",game);
    FILE *f=fopen(path,"wb"); assert(f);
    for (int i=0;i<3*4096;++i) fputc(i%253,f);
    assert(!fclose(f));
    struct sigaction sa={0}; sa.sa_sigaction=unprotect; sa.sa_flags=SA_SIGINFO;
    assert(!sigaction(SIGSEGV,&sa,NULL));
    guarded=mmap(NULL,3*4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    assert(guarded!=MAP_FAILED);
    int fd=(int)do_open("/app0/protected.bin",0,0); assert(fd>=3);
    /* protect the middle page after touch_for_write would have run: read with pread directly
       into it fails in the kernel; guest_pread must complete it */
    assert(!mprotect(guarded+4096,4096,PROT_READ));
    assert(guest_pread(files[fd].host,guarded,3*4096,0)==3*4096);
    for (int i=0;i<3*4096;++i) assert((unsigned char)guarded[i]==(unsigned char)(i%253));
    /* a short read at the end is not an error */
    char tail[100]; assert(do_pread(fd,tail,100,3*4096-40)==40);
    assert(!do_close(fd) && !unlink(path));
    munmap(guarded,3*4096);
    signal(SIGSEGV,SIG_DFL);
}
static void test_shared_reads(const char *game) {
    char path[600]; snprintf(path,sizeof(path),"%s/shared.bin",game);
    FILE *f=fopen(path,"wb"); assert(f);
    for (int i=0;i<65536;++i) fputc(i%251,f);
    assert(!fclose(f));
    shared_fd=(int)do_open("/app0/shared.bin",0,0); assert(shared_fd>=3);
    pthread_t t; assert(!pthread_create(&t,NULL,pread_worker,NULL));
    unsigned char b[32];
    for (int i=0;i<20000;++i) {
        int64_t at=(i*104729)%60000;
        assert(do_lseek(shared_fd,at,0)==at);
        assert(do_read(shared_fd,b,32)==32);
        for (int k=0;k<32;++k) assert(b[k]==(unsigned char)((at+k)%251));
        assert(do_lseek(shared_fd,0,1)==at+32);
    }
    assert(!pthread_join(t,NULL));
    assert(do_lseek(shared_fd,-10,2)==65526);
    assert(do_read(shared_fd,b,32)==10);
    assert(!do_close(shared_fd) && !unlink(path));
}
int main(void) {
    char root[]="/tmp/port-mod-files-XXXXXX";
    assert(mkdtemp(root));
    char game[512],user[512],source[512],link[512];
    snprintf(game,sizeof(game),"%s/game",root);
    snprintf(user,sizeof(user),"%s/user",root);
    snprintf(source,sizeof(source),"%s/mod.dcx",root);
    snprintf(link,sizeof(link),"%s/game/asset.dcx",root);
    assert(!mkdir(game,0755));
    FILE *f=fopen(source,"w"); assert(f); assert(fputs("modded",f)>=0); assert(!fclose(f));
    assert(!symlink(source,link));
    runtime_file_configure(game,user);
    /* THEORDER_FILE_OVERRIDES: a generated file (lower-case path) replaces the game's. */
    char overrides[512], ov_dir[600], ov_file[700], game_dir[600], game_file[700];
    snprintf(overrides,sizeof(overrides),"%s/ov",root);
    snprintf(ov_dir,sizeof(ov_dir),"%s/hud",overrides);
    snprintf(ov_file,sizeof(ov_file),"%s/text.rz",ov_dir);
    snprintf(game_dir,sizeof(game_dir),"%s/HUD",game);
    snprintf(game_file,sizeof(game_file),"%s/Text.rz",game_dir);
    assert(!mkdir(overrides,0755) && !mkdir(ov_dir,0755) && !mkdir(game_dir,0755));
    f=fopen(ov_file,"w"); assert(f); assert(fputs("generated",f)>=0); assert(!fclose(f));
    f=fopen(game_file,"w"); assert(f); assert(fputs("orig",f)>=0); assert(!fclose(f));
    setenv("THEORDER_FILE_OVERRIDES",overrides,1);
    int ov=(int)do_open("/app0/HUD/Text.rz",0,0); assert(ov>=3);
    char ov_content[16]={0}; assert(do_read(ov,ov_content,9)==9 && !strcmp(ov_content,"generated"));
    GuestStat ov_info; assert(!do_stat("/app0/HUD/Text.rz",&ov_info) && ov_info.size==9);
    assert(!do_close(ov));
    /* An archive with a .patch: two bytes replaced, four added past its end. */
    char arc[700], patch[700];
    snprintf(arc,sizeof(arc),"%s/arc.rcf",game);
    snprintf(patch,sizeof(patch),"%s/arc.rcf.patch",overrides);
    f=fopen(arc,"wb"); assert(f); assert(fwrite("0123456789",1,10,f)==10); assert(!fclose(f));
    f=fopen(patch,"wb"); assert(f);
    const uint64_t head[3]={10,16,0}; /* base size, new size, count (u32) + pad */
    uint64_t counted[3]; memcpy(counted,head,sizeof(head)); counted[2]=2;
    assert(fwrite("G3PATCH1",1,8,f)==8 && fwrite(counted,8,3,f)==3);
    const uint64_t regions[6]={2,2,80, 12,4,82};
    assert(fwrite(regions,8,6,f)==6 && fwrite("ABWXYZ",1,6,f)==6 && !fclose(f));
    int pf=(int)do_open("/app0/arc.rcf",0,0); assert(pf>=3);
    char got[32]={0};
    assert(do_read(pf,got,32)==16 && !memcmp(got,"01AB456789\0\0WXYZ",16));
    assert(do_lseek(pf,-4,2)==12);
    memset(got,0,sizeof(got)); assert(do_read(pf,got,8)==4 && !memcmp(got,"WXYZ",4));
    memset(got,0,sizeof(got)); assert(do_pread(pf,got,3,1)==3 && !memcmp(got,"1AB",3));
    GuestStat ps; assert(!do_fstat(pf,&ps) && ps.size==16);
    assert(!do_stat("/app0/arc.rcf",&ps) && ps.size==16);
    assert(!do_close(pf));
    assert(!unlink(patch) && !unlink(arc));
    /* A list: the game's file is another of the game's own at each open (the 2008 beta mod's
     * films in the main menu), the same one from an open to its close, and a Bink 1 film is
     * shown without its sound tracks: the header says none, the frames are their pictures. */
    {
        char movies[700], films[700], own[700], list_dir[700], list[800], name[800];
        snprintf(movies,sizeof(movies),"%s/Movies",game);
        snprintf(films,sizeof(films),"%s/Movies/woi",game);
        snprintf(own,sizeof(own),"%s/Movies/Ambient.bik",game);
        snprintf(list_dir,sizeof(list_dir),"%s/movies",overrides);
        snprintf(list,sizeof(list),"%s/ambient.bik.list",list_dir);
        assert(!mkdir(movies,0755) && !mkdir(films,0755) && !mkdir(list_dir,0755));
        f=fopen(own,"wb"); assert(f); assert(fwrite("OWN!",1,4,f)==4); assert(!fclose(f));
        /* A film: 3 frames, 2 sound tracks. Frame i: track 0's packet (5 bytes), track 1's (none
         * in frame 1), then its picture: 6+i bytes of the letter 'a'+film, the frame's number first. */
        size_t film_size[3]={0};
        for (int i=0;i<3;++i) {
            unsigned char film[400]={0}; size_t at=44+24+16;
            memcpy(film,"BIKi",4); film[8]=3; film[40]=2; film[60]=0; film[64]=1;   /* (the tracks' numbers at 60) */
            for (int k=0;k<3;++k) {
                const uint32_t place=(uint32_t)at|(k==0);                 /* the first is a key frame */
                memcpy(film+44+24+4*k,&place,4);
                film[at]=5; at+=4; memcpy(film+at,"SOUND",5); at+=5;      /* track 0 */
                if (k!=1) { film[at]=3; at+=4; memcpy(film+at,"VOX",3); at+=3; } else at+=4;   /* track 1 */
                film[at++]=(unsigned char)k;
                for (int b=0;b<5+k;++b) film[at++]=(unsigned char)('a'+i);
            }
            const uint32_t end=(uint32_t)at; memcpy(film+44+24+12,&end,4);
            const uint32_t whole=end-8; memcpy(film+4,&whole,4);
            film_size[i]=at;
            snprintf(name,sizeof(name),"%s/film%d.bik",films,i);
            f=fopen(name,"wb"); assert(f); assert(fwrite(film,1,at,f)==at); assert(!fclose(f));
        }
        snprintf(name,sizeof(name),"%s/notafilm.bik",films);
        f=fopen(name,"wb"); assert(f); assert(fwrite("KB2i-another-kind-of-film-the-view-cannot-take-the-sound-out-of....",1,64,f)==64); assert(!fclose(f));
        f=fopen(list,"w"); assert(f);
        assert(fputs("# films\n/Movies/woi/film0.bik\n/Movies/woi/film1.bik\r\n/Movies/woi/film2.bik\n/Movies/woi/gone.bik\n/../x\n/Movies/woi/notafilm.bik\n",f)>=0);
        assert(!fclose(f));
        /* without THEORDER_FILE_LISTS the game's own */
        int own_fd=(int)do_open("/app0/Movies/Ambient.bik",0,0); assert(own_fd>=3);
        char four[8]={0}; assert(do_read(own_fd,four,4)==4 && !memcmp(four,"OWN!",4)); assert(!do_close(own_fd));
        setenv("THEORDER_FILE_LISTS","1",1);
        int seen[3]={0}, last=-1, own_seen=0;
        for (int i=0;i<60;++i) {
            GuestStat before; assert(!do_stat("/app0/Movies/Ambient.bik",&before));
            int fd=(int)do_open("/app0/Movies/Ambient.bik",0,0); assert(fd>=3);
            unsigned char film[400]; int64_t n=do_read(fd,film,400);
            if (n==4) {   /* the line that is no such film: the game's own file, whole */
                assert(!memcmp(film,"OWN!",4) && before.size==4); ++own_seen; assert(!do_close(fd)); last=-1; continue;
            }
            /* the header with no tracks, the table, the three pictures: 44 + 16 + (6+7+8) */
            assert(n==81 && before.size==81 && !memcmp(film,"BIKi",4) && film[8]==3 && film[40]==0);
            uint32_t whole, largest, places[4]; memcpy(&whole,film+4,4); memcpy(&largest,film+12,4); memcpy(places,film+44,16);
            assert(whole==81-8 && largest==8);
            assert(places[0]==(60|1) && places[1]==66 && places[2]==73 && places[3]==81);
            const int which=film[61]-'a'; assert(which>=0 && which<3);
            for (int k=0, at=60;k<3;++k) {
                assert(film[at++]==k);
                for (int b=0;b<5+k;++b) assert(film[at++]=='a'+which);
            }
            GuestStat during; assert(!do_fstat(fd,&during) && during.size==81);
            assert(!do_stat("/app0/Movies/Ambient.bik",&during) && during.size==81);
            unsigned char part[12]; assert(do_pread(fd,part,12,64)==12);     /* across two frames */
            assert(part[0]=='a'+which && part[1]=='a'+which && part[2]==1 && part[3]=='a'+which && part[9]==2);
            assert(do_pread(fd,part,12,75)==6 && do_pread(fd,part,4,81)==0);
            assert(do_lseek(fd,-8,2)==73 && do_read(fd,part,12)==8 && part[0]==2);
            assert(!do_close(fd));
            assert(which!=last);                                         /* never the same film twice running */
            last=which; ++seen[which];
        }
        assert(seen[0] && seen[1] && seen[2] && own_seen && own_seen<30);
        /* the films themselves are as they were */
        snprintf(name,sizeof(name),"%s/film1.bik",films);
        f=fopen(name,"rb"); assert(f); unsigned char raw[400]; assert(fread(raw,1,400,f)==film_size[1]); assert(!fclose(f));
        assert(raw[40]==2 && raw[64]==1 && !memcmp(raw+88,"SOUND",5));
        for (int i=0;i<3;++i) { snprintf(name,sizeof(name),"%s/film%d.bik",films,i); assert(!unlink(name)); }
        snprintf(name,sizeof(name),"%s/notafilm.bik",films); assert(!unlink(name));
        assert(!unlink(list) && !rmdir(list_dir) && !unlink(own) && !rmdir(films) && !rmdir(movies));
        unsetenv("THEORDER_FILE_LISTS");
    }
    assert(!unlink(ov_file) && !rmdir(ov_dir) && !rmdir(overrides) && !unlink(game_file) && !rmdir(game_dir));
    for (int i=0;i<3;++i) {
        const char *path=i==0 ? "/app0/asset.dcx" : i==1 ? "/hostapp/asset.dcx" : "asset.dcx";
        int fd=(int)do_open(path,0,0); assert(fd>=3);
        char content[8]={0}; assert(do_read(fd,content,6)==6 && !strcmp(content,"modded"));
        GuestStat info; assert(!do_stat(path,&info) && info.size==6);
        assert(!do_close(fd));
        assert(do_open(path,2,0)==-EROFS);
        assert(do_open(path,0x400,0)==-EROFS);
        assert(do_truncate(path,0)==-EROFS);
        assert(path_op(path,2,0)==-EROFS);
        assert(do_rename(path,"/data/moved")==-EROFS);
    }
    /* An exact-file mount replaces one asset; its siblings under /app0 still come from the game. */
    char replacement[512], other[512];
    snprintf(replacement,sizeof(replacement),"%s/replacement.dcx",root);
    snprintf(other,sizeof(other),"%s/game/other.dcx",root);
    f=fopen(replacement,"w"); assert(f); assert(fputs("exact",f)>=0); assert(!fclose(f));
    f=fopen(other,"w"); assert(f); assert(fputs("plain",f)>=0); assert(!fclose(f));
    assert(!runtime_file_mount("/app0/asset.dcx",replacement));
    int exact=(int)do_open("/app0/asset.dcx",0,0); assert(exact>=3);
    char exact_content[8]={0}; assert(do_read(exact,exact_content,5)==5 && !strcmp(exact_content,"exact"));
    GuestStat exact_info; assert(!do_stat("/app0/asset.dcx",&exact_info) && exact_info.size==5);
    assert(!do_close(exact));
    assert(do_open("/app0/asset.dcx",2,0)==-EROFS);
    int sibling=(int)do_open("/app0/other.dcx",0,0); assert(sibling>=3);
    char sibling_content[8]={0}; assert(do_read(sibling,sibling_content,5)==5 && !strcmp(sibling_content,"plain"));
    assert(!do_close(sibling));
    runtime_file_unmount("/app0/asset.dcx");
    int dir=(int)do_open("/app0",0x20000,0); assert(dir>=3);
    char entries[1024]; int64_t count=do_getdents(dir,entries,sizeof(entries),NULL); assert(count>0);
    int found=0;
    for (int64_t p=0;p<count;) {
        uint16_t length; memcpy(&length,entries+p+4,2);
        assert(length);
        if (!strcmp(entries+p+8,"asset.dcx")) { assert(entries[p+6]==8); found=1; }
        p+=length;
    }
    assert(found && !do_close(dir));
    test_shared_reads(game);
    test_protected_read(game);
    int save=(int)do_open("/data/test-save",0x202,0644); assert(save>=3);
    assert(do_write(save,"save",4)==4 && !do_close(save));
    assert(!path_op("/data/test-save",2,0));
    assert(!unlink(link) && !unlink(other) && !unlink(source) && !unlink(replacement) && !rmdir(game));
    const char *dirs[]={"temp0","download0","data"};
    for (int i=0;i<3;++i) { char p[1024]; snprintf(p,sizeof(p),"%s/%s",user,dirs[i]); assert(!rmdir(p)); }
    assert(!rmdir(user) && !rmdir(root));
    puts("Protected guest memory: reads complete through a host buffer PASS");
    puts("Shared descriptor: seek+read and positioned reads from two threads PASS");
    puts("Guest mod files: reads, stat, merged listing, readonly assets and writable saves PASS");
}
