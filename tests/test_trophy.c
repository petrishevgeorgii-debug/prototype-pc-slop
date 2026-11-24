/* Trophies (src/runtime_trophy.c): a small trophy set made here; unlocks are kept, the platinum
 * follows the others, icons and names reach the game, the pop-up is asked for. */
#undef NDEBUG /* the checks are asserts; release builds define NDEBUG */
#include "../src/runtime_trophy.c"
#include <assert.h>

static char root[512];
uintptr_t runtime_lookup(const RuntimeExport *table, size_t count, const char *nid) { (void)table; (void)count; (void)nid; return 0; }
const char *runtime_file_user_dir(void) { static char user[600]; snprintf(user,sizeof(user),"%s/user",root); return user; }
int runtime_file_host_path(const char *guest, char *out, size_t size) {
    if (strncmp(guest,"/app0/",6)) return ENOENT;
    snprintf(out,size,"%s/game/%s",root,guest+6);
    return 0;
}
static int popups, popup_id=-1, popup_grade, popup_png;
static char popup_name[64];
void theordergpu_trophy_popup(int id, const char *name, int grade, const void *png, uint64_t size) {
    popups++; popup_id=id; popup_grade=grade; popup_png=png && size==8 && !memcmp(png,"\x89PNG\r\n\x1a\n",8);
    snprintf(popup_name,sizeof(popup_name),"%s",name ? name : "");
}

static void put_be(unsigned char *p, uint64_t v, int n) { while (n--) { p[n]=(unsigned char)v; v>>=8; } }
/* trophy01.trp: ICON0 and TROP000..TROP002, each an 8-byte "PNG". */
static void make_set(void) {
    char path[700];
    snprintf(path,sizeof(path),"%s/game",root); mkdir(path,0755);
    snprintf(path,sizeof(path),"%s/game/sce_sys",root); mkdir(path,0755);
    snprintf(path,sizeof(path),"%s/game/sce_sys/trophy",root); mkdir(path,0755);
    snprintf(path,sizeof(path),"%s/game/sce_sys/trophy/trophy01.trp",root);
    const char *names[]={"TROPCONF.ESFM","ICON0.PNG","TROP000.PNG","TROP001.PNG","TROP002.PNG"};
    unsigned char data[0x60+5*64+5*8]={0};
    put_be(data,0xDCA24D00,4); put_be(data+4,3,4); put_be(data+16,5,4); put_be(data+20,64,4);
    for (int i=0;i<5;++i) {
        unsigned char *e=data+0x60+i*64;
        memcpy(e,names[i],strlen(names[i]));
        put_be(e+32,0x60+5*64+i*8,8); put_be(e+40,8,8);
        memcpy(data+0x60+5*64+i*8,"\x89PNG\r\n\x1a\n",8);
    }
    FILE *f=fopen(path,"wb"); assert(f); fwrite(data,1,sizeof(data),f); fclose(f);
    /* npbind.dat: trophy number 1 is NPWR00001_00. */
    unsigned char bind[0x80+0x180]={0};
    put_be(bind+0x80,0x10,2); put_be(bind+0x82,12,2); memcpy(bind+0x84,"NPWR00001_00",12);
    put_be(bind+0x90,0x11,2); put_be(bind+0x92,12,2); bind[0x94]='1';
    snprintf(path,sizeof(path),"%s/game/sce_sys/npbind.dat",root);
    f=fopen(path,"wb"); assert(f); fwrite(bind,1,sizeof(bind),f); fclose(f);
}

int main(void) {
    snprintf(root,sizeof(root),"out/trophy-data");
    mkdir("out",0755); mkdir(root,0755);
    char path[700];
    snprintf(path,sizeof(path),"%s/user",root); mkdir(path,0755);
    snprintf(path,sizeof(path),"%s/user/trophies",root); mkdir(path,0755);
    snprintf(path,sizeof(path),"%s/user/trophies/NPWR00001_00.txt",root); remove(path);
    make_set();
    /* Names from the launcher: trophy 0 is the platinum. */
    snprintf(path,sizeof(path),"%s/user/trophies/NPWR00001_00.tsv",root);
    FILE *f=fopen(path,"wb"); assert(f);
    fputs("title\tTest Game\tТест\n0\tP\t0\tAll of them\tEvery trophy\tВсе\tВсё\n1\tG\t0\tFirst\tThe first one\tПервый\tПервый трофей\n2\tB\t1\tSecond\tA secret\n",f);
    fclose(f);

    int32_t ctx=0, handle=0, platinum=0;
    uint32_t flags[4]={~0u,~0u,~0u,~0u}, count=0;
    assert(trophy_context(&ctx,1,1,0)==0 && ctx>0 && trophy_handle(&handle)==0 && handle>0);
    assert(!strcmp(set.id,"NPWR00001_00") && set.count==3 && set.named);
    assert(trophy_unlock_state(ctx,handle,flags,&count)==0 && !flags[0] && !flags[3] && count==3);
    assert(trophy_unlock_state(ctx,handle,NULL,&count)==TROPHY_INVALID && trophy_release(0)==TROPHY_INVALID);

    /* Icons: the size first, then the bytes; a short buffer is refused. */
    uint64_t size=0; unsigned char icon[16];
    assert(trophy_icon(ctx,handle,1,NULL,&size)==0 && size==8);
    size=4; assert(trophy_icon(ctx,handle,1,icon,&size)==TROPHY_SMALL_BUFFER && size==8);
    assert(trophy_icon(ctx,handle,1,icon,&size)==0 && !memcmp(icon+1,"PNG",3));
    size=sizeof(icon); assert(trophy_game_icon(ctx,handle,icon,&size)==0 && size==8);
    assert(trophy_icon(ctx,handle,9,NULL,&size)==TROPHY_NO_ICON && size==0);

    /* Unlocks: the pop-up, the platinum after the last other one, kept on disk. */
    assert(trophy_unlock(ctx,handle,1,&platinum)==0 && platinum==-1);
    assert(popups==1 && popup_id==1 && popup_grade==GRADE_GOLD && popup_png && !strcmp(popup_name,"First"));
    assert(trophy_unlock(ctx,handle,1,&platinum)==0 && popups==1);
    assert(trophy_unlock(ctx,handle,2,&platinum)==0 && platinum==0);
    assert(popups==3 && popup_id==0 && popup_grade==GRADE_PLATINUM && !strcmp(popup_name,"All of them"));
    assert(trophy_unlock_state(ctx,handle,flags,&count)==0 && flags[0]==7 && count==3);

    unsigned char details[1184]={0}, data[32]={0};
    uint64_t n=sizeof(details); memcpy(details,&n,8); n=sizeof(data); memcpy(data,&n,8);
    uint32_t v;
    assert(trophy_game_info(ctx,handle,details,data)==0);
    memcpy(&v,details+12,4); assert(v==3);
    memcpy(&v,details+16,4); assert(v==1); /* one platinum */
    assert(!strcmp((char *)details+32,"Test Game"));
    memcpy(&v,data+8,4); assert(v==3);
    memcpy(&v,data+28,4); assert(v==100);

    unsigned char trophy[1176]={0}, state[24]={0};
    n=sizeof(trophy); memcpy(trophy,&n,8); n=sizeof(state); memcpy(state,&n,8);
    assert(trophy_info(ctx,handle,2,trophy,state)==0);
    memcpy(&v,trophy+12,4); assert(v==GRADE_BRONZE && trophy[20]==1);
    assert(!strcmp((char *)trophy+24,"Second") && !strcmp((char *)trophy+152,"A secret"));
    uint64_t tick; memcpy(&tick,state+16,8);
    assert(state[12]==1 && tick>RTC_UNIX_EPOCH*1000000ULL);

    /* A new run reads them back. */
    memset(&set,0,sizeof(set));
    assert(trophy_context(&ctx,1,1,0)==0);
    assert(trophy_unlock_state(ctx,handle,flags,&count)==0 && flags[0]==7);

    /* No names: trophy 0 counts as the platinum. */
    remove(path);
    snprintf(path,sizeof(path),"%s/user/trophies/NPWR00001_00.txt",root); remove(path);
    memset(&set,0,sizeof(set));
    assert(trophy_context(&ctx,1,7,0)==0 && !set.named && set.count==3); /* label 7: the game's set */
    assert(trophy_unlock(ctx,handle,2,&platinum)==0 && platinum==-1 && popup_grade==GRADE_UNKNOWN && !popup_name[0]);
    assert(trophy_unlock(ctx,handle,1,&platinum)==0 && platinum==0 && popup_grade==GRADE_PLATINUM);
    /* Russian: the Russian columns where there are some. */
    putenv((char *)"THEORDER_LANGUAGE=8");
    snprintf(path,sizeof(path),"%s/user/trophies/NPWR00001_00.tsv",root);
    f=fopen(path,"wb"); assert(f);
    fputs("title\tTest Game\tТест\n1\tG\t0\tFirst\tThe first one\tПервый\tПервый трофей\n2\tB\t0\tSecond\tTwo\n",f);
    fclose(f);
    memset(&set,0,sizeof(set));
    assert(trophy_context(&ctx,1,1,0)==0);
    assert(!strcmp(set.title,"Тест") && !strcmp(set.name[1],"Первый") && !strcmp(set.detail[1],"Первый трофей"));
    assert(!strcmp(set.name[2],"Second"));
    puts("trophy test: ok");
    return 0;
}
