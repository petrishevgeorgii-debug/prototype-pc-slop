// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: what b11 adds to the game-style menus (included by
// proto.cpp inside its namespace). The launcher's own preferences and counters (more.json in the
// launcher's preferences folder), the statistics and the launcher's achievements, the looks
// (themes, effects, the wallpaper), comfort (motion, contrast, sound), the command palette (Ctrl+K),
// the console (~), the mini-games and the Laboratory screen. Every text here is the port's own.

std::string L(const char *r, const char *e) { return ru() ? r : e; }
// b15's hundred (proto_hundred.inc, included after the games).
void hundred_settings(Content &c, const std::string &cat);
void hundred_lab(Content &c, const std::string &cat);
void hundred_second(float dt);
void hundred_first_frame();
void hundred_track_played();
void hundred_main();
void hundred_skyline();
void hundred_keys();
void hundred_section_keys(Content &c, int &sel);
void hundred_decorate(const std::string &screen, Content &c);
void hundred_pet(ImVec2 c, float r);
bool pet_asleep();
void quest_bump(const char *counter, double n);
void remember_for_undo(const std::string &key);
std::string more_next_starred();
extern bool g_wall_next;
bool hundred_console(const std::string &cmd, const std::string &arg);
bool rk(ImGuiKey k, bool repeat = false) { return ImGui::IsKeyPressed(k, repeat); }
long long now_s() { return (long long)time(nullptr); }
struct tm local_tm(long long when) {
    time_t tt = (time_t)when;
    struct tm v;
#ifdef _WIN32
    localtime_s(&v, &tt);
#else
    localtime_r(&tt, &v);
#endif
    return v;
}
std::string day_key(long long when) {
    struct tm v = local_tm(when);
    char b[16];
    strftime(b, sizeof b, "%Y-%m-%d", &v);
    return b;
}
std::string lower8(const std::string &s) {
    std::string o;
    const char *p = s.c_str(), *e = p + s.size();
    while (p < e) {
        unsigned c;
        int k = ImTextCharFromUtf8(&c, p, e);
        if (!k) k = 1;
        if (c >= 'A' && c <= 'Z') c += 32;
        else if (c >= 0x410 && c <= 0x42F) c += 0x20;
        else if (c == 0x401) c = 0x451;
        char b[5];
        o.append(b, ImTextCharToUtf8(b, c));
        p += k;
    }
    return o;
}
std::string hms(long long s) {
    char b[32];
    if (s >= 3600) snprintf(b, sizeof b, "%lld%s %02lld%s", s / 3600, ru() ? "Ч" : "H", (s / 60) % 60, ru() ? "М" : "M");
    else snprintf(b, sizeof b, "%lld%s %02lld%s", s / 60, ru() ? "М" : "M", s % 60, ru() ? "С" : "S");
    return b;
}
unsigned hash32(const std::string &s) {
    unsigned h = 2166136261u;
    for (char ch : s) h = (h ^ (unsigned char)ch) * 16777619u;
    return h;
}

// ---------------------------------------------------------------- the launcher's own preferences
Json g_pf;
bool g_pf_loaded = false, g_pf_dirty = false;
float g_pf_at = 0;
std::string pf_path() {
    char *d = SDL_GetPrefPath("PROTOTYPE", "launcher");
    std::string f = d ? std::string(d) + "more.json" : std::string();
    SDL_free(d);
    return f;
}
void pf_load() {
    if (g_pf_loaded) return;
    g_pf_loaded = true;
    size_t n = 0;
    if (void *d = SDL_LoadFile(pf_path().c_str(), &n)) {
        g_pf = Json::parse(std::string((const char *)d, n));
        SDL_free(d);
    }
    if (g_pf.kind != Json::Object) g_pf = Json::object();
}
void pf_save() {
    if (!g_pf_loaded) return;
    std::string s = g_pf.dump(), path = pf_path();
    if (!path.empty()) SDL_SaveFile(path.c_str(), s.data(), s.size());
    g_pf_dirty = false;
    g_pf_at = g_time;
}
const Json &PF(const std::string &k) { pf_load(); return g_pf[k]; }
void setPF(const std::string &k, Json v) { pf_load(); g_pf.set(k, std::move(v)); g_pf_dirty = true; }
bool on(const char *k, bool def = false) { const Json &j = PF(k); return j.is_null() ? def : j.truthy(); }
int pint(const std::string &k, int def = 0) { const Json &j = PF(k); return j.kind == Json::Number ? j.integer() : def; }
double pnum(const std::string &k, double def = 0) { const Json &j = PF(k); return j.kind == Json::Number ? j.num() : def; }
std::string pstr(const std::string &k, const std::string &def = "") { const Json &j = PF(k); return j.kind == Json::String ? j.str() : def; }
void bump(const std::string &k, double n = 1) { setPF(k, Json(pnum(k) + n)); }
// A map in the preferences: {id: value}; null removes.
const Json &pmap(const std::string &m, const std::string &id) { return PF(m)[id]; }
void set_in(const std::string &m, const std::string &id, Json v) {
    pf_load();
    Json o = g_pf[m];
    if (o.kind != Json::Object) o = Json::object();
    if (v.is_null()) {
        for (size_t i = 0; i < o.o.size(); ++i)
            if (o.o[i].first == id) { o.o.erase(o.o.begin() + (long)i); break; }
    } else o.set(id, std::move(v));
    g_pf.set(m, o);
    g_pf_dirty = true;
}
size_t map_size(const std::string &m) { return PF(m).kind == Json::Object ? PF(m).o.size() : 0; }
void push_list(const std::string &k, Json v, size_t keep) {
    pf_load();
    Json a = g_pf[k];
    if (a.kind != Json::Array) a = Json::array();
    a.push(std::move(v));
    if (a.a.size() > keep) a.a.erase(a.a.begin(), a.a.begin() + (long)(a.a.size() - keep));
    g_pf.set(k, a);
    g_pf_dirty = true;
}

// ---------------------------------------------------------------- modals of their own (the palette, the console, the games...)
enum Modal { M_NONE, M_PALETTE, M_CONSOLE, M_GAME, M_TEXT, M_CREDITS, M_INFO, M_WEB, M_VIS, M_BOOT };
Modal g_modal = M_NONE;
float g_modal_t0 = 0;
bool more_modal() { return g_modal != M_NONE; }
void modal(Modal m) {
    if (m != M_NONE && g_modal == M_NONE) SDL_StartTextInput(app_window());
    if (m == M_NONE && g_modal != M_NONE) SDL_StopTextInput(app_window());
    g_modal = m;
    g_modal_t0 = g_time;
}

// A line of text being typed (the palette, the console, the journal, notes).
struct Typing {
    std::string text;
    bool enter = false, escape = false;
    void feed(int limit = 120) {
        enter = escape = false;
        auto chars = [](const std::string &s) { int n = 0; for (unsigned char c : s) n += (c & 0xc0) != 0x80; return n; };
        for (ImWchar ch : ImGui::GetIO().InputQueueCharacters)
            if (ch >= 32 && ch != '`' && ch != 0x451 && chars(text) < limit) {
                char buf[5];
                text.append(buf, ImTextCharToUtf8(buf, ch));
            }
        if (rk(ImGuiKey_Backspace, true) && !text.empty()) {
            size_t i = text.size() - 1;
            while (i > 0 && ((unsigned char)text[i] & 0xc0) == 0x80) --i;
            text.erase(i);
        }
        enter = rk(ImGuiKey_Enter) || rk(ImGuiKey_KeypadEnter);
        escape = rk(ImGuiKey_Escape);
    }
};

// A box in the game's style for the modals: dark, a red frame with corners, a title.
ImRect modal_box(float w, float h, const std::string &title) {
    float a = ease_out(ImClamp((g_time - g_modal_t0) / 0.18f, 0.f, 1.f));
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(1, 0, 1), 0.72f * a));
    ImRect r(ImVec2(X(0.5f) - w / 2, Y(0.5f) - h / 2 + (1 - a) * U * 0.02f), ImVec2(X(0.5f) + w / 2, Y(0.5f) + h / 2 + (1 - a) * U * 0.02f));
    DL->AddRectFilled(r.Min, r.Max, col(rgba(6, 0, 1), 0.97f));
    for (float yy = r.Min.y; yy < r.Max.y; yy += ImMax(2.f, H_ / 300)) DL->AddRectFilled(ImVec2(r.Min.x, yy), ImVec2(r.Max.x, yy + 1), col(rgba(90, 0, 4), 0.1f));
    DL->AddRect(r.Min, r.Max, col(RED_LINE), 0, ImMax(1.f, H_ / 700));
    brackets(ImRect(ImVec2(r.Min.x - U * 0.006f, r.Min.y - U * 0.006f), ImVec2(r.Max.x + U * 0.006f, r.Max.y + U * 0.006f)), U * 0.025f, RED, 2.5f);
    if (!title.empty()) {
        float th = U * 0.024f, tww = tw(th, title), ty = r.Min.y + U * 0.014f;
        gtext(th, r.Min.x + (r.GetWidth() - tww) / 2, ty, RED, title, true);
        float sh = th * 0.7f, sy = ty + (th * 1.2f - sh) / 2, pad = U * 0.02f;
        hatch(ImRect(ImVec2(r.Min.x + pad, sy), ImVec2(r.Min.x + (r.GetWidth() - tww) / 2 - pad, sy + sh)), sh * 0.5f, RED_LINE);
        hatch(ImRect(ImVec2(r.Min.x + (r.GetWidth() + tww) / 2 + pad, sy), ImVec2(r.Max.x - pad, sy + sh)), sh * 0.5f, RED_LINE);
    }
    return r;
}

// ---------------------------------------------------------------- statistics: sessions, days, counters
bool g_game_was_running = false;
long long g_game_started = 0, g_open_at = 0;
float g_tick_second = 0;
int g_settings_opened_now = 0;
std::set<std::string> g_seen_screens;
void record_session(long long from, long long to, const std::string &game) {
    if (to <= from) return;
    Json s = Json::array();
    s.push(Json((double)from));
    s.push(Json((double)to));
    s.push(Json(game));
    push_list("sessions", s, 2000);
    // The seconds of each day the game ran.
    for (long long t0 = from; t0 < to;) {
        struct tm v = local_tm(t0);
        v.tm_hour = 23, v.tm_min = 59, v.tm_sec = 59;
        long long end_of_day = (long long)mktime(&v) + 1;
        long long t1 = ImMin(to, end_of_day);
        std::string k = day_key(t0);
        set_in("gameDays", k, Json(pmap("gameDays", k).num() + (double)(t1 - t0)));
        t0 = t1;
    }
}
long long game_secs_between(long long from, long long to) {
    long long s = 0;
    const Json &list = PF("sessions");
    for (size_t i = 0; i < list.size(); ++i) {
        long long a = (long long)list[i][0].num(), b = (long long)list[i][1].num();
        s += ImMax(0LL, ImMin(b, to) - ImMax(a, from));
    }
    return s;
}
int streak(bool best) {
    const Json &days = PF("gameDays");
    if (days.kind != Json::Object || days.o.empty()) return 0;
    std::set<std::string> have;
    for (auto &kv : days.o)
        if (kv.second.num() > 60) have.insert(kv.first);
    int cur = 0, top = 0, run = 0;
    long long t = now_s();
    // The current run: today (or yesterday, if today is not played yet) backwards.
    long long d = t;
    if (!have.count(day_key(d))) d -= 86400;
    while (have.count(day_key(d))) { ++cur; d -= 86400; }
    // The best: over the days seen.
    std::string prev;
    for (auto &k : have) {
        struct tm v{};
        sscanf(k.c_str(), "%d-%d-%d", &v.tm_year, &v.tm_mon, &v.tm_mday);
        v.tm_year -= 1900, v.tm_mon -= 1, v.tm_hour = 12;
        long long at = (long long)mktime(&v);
        run = !prev.empty() && day_key(at - 86400) == prev ? run + 1 : 1;
        top = ImMax(top, run);
        prev = k;
    }
    return best ? ImMax(top, cur) : cur;
}

// ---------------------------------------------------------------- the launcher's achievements
struct Feat {
    const char *id, *ru_, *en_, *dru, *den;
    bool hidden;
    std::function<float()> progress;  // 0..1
};
float ratio(double v, double goal) { return (float)ImClamp(v / goal, 0.0, 1.0); }
size_t films_count() {
    size_t n = 0;
    for (const char *k : {"woi", "days"})
        for (size_t i = 0; i < LORE[k].size(); ++i) n += !LORE[k][i]["video"].str().empty();
    return n;
}
const std::vector<Feat> &feats() {
    static const std::vector<Feat> list = {
        {"hello", "Первый контакт", "First Contact", "Открыть лаунчер.", "Open the launcher.", false, [] { return ratio(pnum("opens"), 1); }},
        {"regular", "Постоялец", "Regular", "Открыть лаунчер 50 раз.", "Open the launcher 50 times.", false, [] { return ratio(pnum("opens"), 50); }},
        {"kino", "Киноман", "Film Buff", "Посмотреть 10 роликов Цепи событий.", "Watch 10 Web of Intrigue films.", false, [] { return ratio((double)map_size("watched"), 10); }},
        {"kino_all", "Вся правда", "The Whole Truth", "Посмотреть все ролики.", "Watch every film.", false,
         [] { size_t n = films_count(); return n ? ratio((double)map_size("watched"), (double)n) : 0.f; }},
        {"music", "Меломан", "Music Lover", "Послушать 25 треков.", "Play 25 tracks.", false, [] { return ratio(pnum("tracksPlayed"), 25); }},
        {"dj", "Диджей", "DJ", "Послушать 100 треков.", "Play 100 tracks.", false, [] { return ratio(pnum("tracksPlayed"), 100); }},
        {"reader", "Архивариус", "Archivist", "Прочитать 50 записей архива.", "Read 50 archive entries.", false, [] { return ratio((double)map_size("read"), 50); }},
        {"reader_all", "Паутина распутана", "Web Untangled", "Прочитать все записи Цепи событий.", "Read every Web of Intrigue entry.", false, [] {
             size_t n = LORE["woi"].size(), got = 0;
             for (size_t i = 0; i < n; ++i) {
                 char id[24];
                 snprintf(id, sizeof id, "woi-%03d", LORE["woi"][i]["id"].integer());
                 got += !pmap("read", id).is_null();
             }
             return n ? ratio((double)got, (double)n) : 0.f;
         }},
        {"night", "Ночная смена", "Night Shift", "Открыть лаунчер после полуночи.", "Open the launcher after midnight.", false, [] { return ratio(pnum("nightOpen"), 1); }},
        {"owl", "Сова", "Night Owl", "Быть в лаунчере в четыре утра.", "Be in the launcher at four in the morning.", true, [] { return ratio(pnum("owl"), 1); }},
        {"marathon", "Марафон", "Marathon", "Играть 4 часа подряд.", "Play four hours in a row.", false, [] { return ratio(pnum("longestSession"), 4 * 3600); }},
        {"back", "Возвращение", "Comeback", "Вернуться после месяца перерыва.", "Come back after a month away.", false, [] { return ratio(pnum("comeback"), 1); }},
        {"streak7", "Неделя подряд", "Seven Days", "Играть 7 дней подряд.", "Play seven days in a row.", false, [] { return ratio(streak(true), 7); }},
        {"photo", "Фотограф", "Photographer", "Сделать 10 снимков окна (F12).", "Take 10 pictures of the window (F12).", false, [] { return ratio(pnum("shots"), 10); }},
        {"tuner", "Настройщик", "Tinkerer", "Изменить 20 настроек.", "Change 20 settings.", false, [] { return ratio(pnum("settingsChanged"), 20); }},
        {"unsure", "Нерешительный", "Indecisive", "Открыть настройки 10 раз за один запуск.", "Open the settings 10 times in one run.", true, [] { return ratio(pnum("unsure"), 1); }},
        {"konami", "Откуда ты знал?", "How Did You Know?", "Ввести код из старых игр.", "Enter a code from older games.", true, [] { return ratio(pnum("konami"), 1); }},
        {"mercer", "Имя из досье", "A Name on File", "Набрать в меню секретное слово.", "Type a secret word in the menu.", true, [] { return ratio(pnum("secretWords"), 1); }},
        {"saver", "Терпеливый", "Patient", "Хранитель экрана проработал 10 минут.", "Let the screen saver run for 10 minutes.", false, [] { return ratio(pnum("saverSecs"), 600); }},
        {"quiet", "Тихоня", "Hush", "Выключить звук клавишей M 5 раз.", "Mute with M five times.", false, [] { return ratio(pnum("mutes"), 5); }},
        {"lang", "Полиглот", "Polyglot", "Сменить язык лаунчера.", "Change the launcher's language.", false, [] { return ratio(pnum("langChanged"), 1); }},
        {"collector", "Коллекционер", "Collector", "Сделать 5 закладок в архиве или 5 любимых треков.", "Bookmark 5 entries or star 5 tracks.", false,
         [] { return ratio((double)ImMax(map_size("bookmarks"), map_size("favTracks")), 5); }},
        {"explorer", "Исследователь", "Explorer", "Зайти во все разделы главного меню.", "Visit every section of the main menu.", false, [] { return ratio((double)map_size("visited"), 8); }},
        {"commander", "Командир", "Commander", "Воспользоваться палитрой команд 10 раз (Ctrl+K).", "Use the command palette 10 times (Ctrl+K).", false, [] { return ratio(pnum("paletteUses"), 10); }},
        {"console", "Терминал", "Terminal", "Выполнить команду в консоли (~).", "Run a console command (~).", false, [] { return ratio(pnum("consoleUses"), 1); }},
        {"journal", "Летописец", "Chronicler", "Сделать 5 записей в дневнике.", "Write five journal entries.", false, [] { return ratio(PF("journal").size(), 5); }},
        {"snake", "Щупальце", "Tendril", "Набрать 20 очков в «Щупальце».", "Score 20 in Tendril.", false, [] { return ratio(pnum("best.snake"), 20); }},
        {"mines", "Сапёр", "Sweeper", "Очистить квартал в «Карантине».", "Clear a block in Quarantine.", false, [] { return ratio(pnum("won.mines"), 1); }},
        {"hack", "Взломщик", "Hacker", "Взломать терминал Gentek.", "Crack a Gentek terminal.", false, [] { return ratio(pnum("won.hack"), 1); }},
        {"memory", "Абсолютная память", "Total Recall", "Собрать все пары в «Памяти».", "Match every pair in Memory.", false, [] { return ratio(pnum("won.memory"), 1); }},
        {"reflex", "Рефлексы", "Reflexes", "Реакция быстрее 250 мс.", "React faster than 250 ms.", false, [] { double b = pnum("best.reaction"); return b > 0 && b < 250 ? 1.f : 0.f; }},
        {"mutant", "Мутант", "Mutant", "Собрать 256 в «Мутации».", "Reach 256 in Mutation.", false, [] { return ratio(pnum("best.2048"), 256); }},
        {"epidemic", "Эпидемия", "Epidemic", "Заразить 50% города в «Заражении».", "Infect half the city in Outbreak.", false, [] { return ratio(pnum("best.life"), 50); }},
        {"ear", "Слух", "Perfect Pitch", "Угадать 5 треков подряд.", "Guess five tracks in a row.", false, [] { return ratio(pnum("best.guess"), 5); }},
        {"button", "Не нажимать", "Do Not Press", "Нажать кнопку «Не нажимать» 100 раз.", "Press the Do Not Press button 100 times.", true, [] { return ratio(pnum("dontPress"), 100); }},
        {"credits", "До последней строчки", "To the Last Line", "Досмотреть титры лаунчера.", "Watch the launcher's credits to the end.", false, [] { return ratio(pnum("creditsDone"), 1); }},
        {"secrets", "Охотник за секретами", "Secret Hunter", "Найти 5 секретов лаунчера.", "Find five of the launcher's secrets.", true, [] { return ratio((double)map_size("secrets"), 5); }},
        {"lv5", "Пятый уровень", "Level Five", "Дойти до 5 уровня лаунчера.", "Reach launcher level 5.", false, [] { return ratio(pnum("level"), 5); }},
        {"lv10", "Десятый уровень", "Level Ten", "Дойти до 10 уровня лаунчера.", "Reach launcher level 10.", false, [] { return ratio(pnum("level"), 10); }},
        {"q7", "Исполнительный", "Dutiful", "Выполнить 7 заданий дня.", "Complete 7 daily tasks.", false, [] { return ratio(pnum("questsDone"), 7); }},
        {"q30", "Образцовый агент", "Model Agent", "Выполнить 30 заданий дня.", "Complete 30 daily tasks.", false, [] { return ratio(pnum("questsDone"), 30); }},
        {"web", "Паук", "Spider", "Открыть Паутину 5 раз.", "Open the Web five times.", false, [] { return ratio(pnum("webOpens"), 5); }},
        {"cinema", "Сеанс", "Showtime", "Запустить Кинотеатр.", "Start the cinema.", false, [] { return ratio(pnum("cinemaRuns"), 1); }},
        {"vis", "Светомузыка", "Light Show", "Открыть визуализатор 5 раз.", "Open the visualiser five times.", false, [] { return ratio(pnum("visOpens"), 5); }},
        {"themes", "Хамелеон", "Chameleon", "Попробовать 8 тем.", "Try eight themes.", false, [] { return ratio((double)map_size("themesTried"), 8); }},
        {"secrets10", "Ничего не скроешь", "Nothing Hidden", "Найти 10 секретов лаунчера.", "Find ten of the launcher's secrets.", true, [] { return ratio((double)map_size("secrets"), 10); }},
        {"open7", "Каждый день", "Every Day", "Открывать лаунчер 7 дней подряд.", "Open the launcher seven days in a row.", false, [] { return ratio(pnum("openStreak"), 7); }},
        {"filmh", "Час в кино", "An Hour of Film", "Смотреть ролики целый час.", "Watch films for a whole hour.", false, [] { return ratio(pnum("filmSecs"), 3600); }},
        {"musich", "Час музыки", "An Hour of Music", "Слушать музыку целый час.", "Listen to music for a whole hour.", false, [] { return ratio(pnum("musicSecs"), 3600); }},
        {"fed", "Сытая биомасса", "Well Fed", "Покормить биомассу 25 раз.", "Feed the biomass 25 times.", false, [] { return ratio(pnum("petFed"), 25); }},
        {"stopwatch", "Хронометрист", "Timekeeper", "Засечь время секундомером.", "Time something with the stopwatch.", false, [] { return ratio(pnum("swUses"), 1); }},
        {"remind", "Не забуду", "Won't Forget", "Поставить напоминание.", "Set a reminder.", false, [] { return ratio(pnum("remindUses"), 1); }},
        {"journal20", "Мемуарист", "Memoirist", "Сделать 20 записей в дневнике.", "Write twenty journal entries.", false, [] { return ratio(PF("journal").size(), 20); }},
    };
    return list;
}
std::string feat_name(const Feat &f) { return ru() ? f.ru_ : f.en_; }
bool feat_done(const Feat &f) { return !pmap("feats", f.id).is_null(); }
int feats_done() { int n = 0; for (auto &f : feats()) n += feat_done(f); return n; }
std::deque<std::string> g_feat_queue;  // just unlocked, shown one by one
float g_feat_t0 = -10;
void feats_check() {
    for (auto &f : feats())
        if (!feat_done(f) && f.progress() >= 1.f) {
            set_in("feats", f.id, Json((double)now_s()));
            g_feat_queue.push_back(feat_name(f));
        }
}
void secret(const char *id) {
    if (pmap("secrets", id).is_null()) set_in("secrets", id, Json((double)now_s()));
}

// ---------------------------------------------------------------- looks: the theme over every colour
struct Theme { float c = 1, s = 0, sat = 1, bright = 1; int thermal = 0; } g_th;
bool g_th_on = false;
ImVec4 theme_color(const ImVec4 &v) {
    float r = v.x, g = v.y, b = v.z;
    if (g_th.thermal) {
        float l = ImMax(r, ImMax(g, b));
        static const ImVec4 stops[] = {{0.02f, 0.0f, 0.10f, 0}, {0.25f, 0.05f, 0.6f, 0}, {0.85f, 0.1f, 0.45f, 0}, {1.0f, 0.55f, 0.05f, 0}, {1.0f, 0.95f, 0.5f, 0}, {1, 1, 1, 0}};
        float f = ImClamp(l, 0.f, 1.f) * 5;
        int i = ImMin((int)f, 4);
        ImVec4 m = mix(stops[i], stops[i + 1], f - i);
        r = m.x, g = m.y, b = m.z;
    } else if (g_th.s != 0 || g_th.c != 1) {
        float c = g_th.c, s = g_th.s;
        float nr = (0.213f + 0.787f * c - 0.213f * s) * r + (0.715f - 0.715f * c - 0.715f * s) * g + (0.072f - 0.072f * c + 0.928f * s) * b;
        float ng = (0.213f - 0.213f * c + 0.143f * s) * r + (0.715f + 0.285f * c + 0.140f * s) * g + (0.072f - 0.072f * c - 0.283f * s) * b;
        float nb = (0.213f - 0.213f * c - 0.787f * s) * r + (0.715f - 0.715f * c + 0.715f * s) * g + (0.072f + 0.928f * c + 0.072f * s) * b;
        r = nr, g = ng, b = nb;
    }
    if (g_th.sat != 1) {
        float l = 0.2126f * r + 0.7152f * g + 0.0722f * b;
        r = l + (r - l) * g_th.sat, g = l + (g - l) * g_th.sat, b = l + (b - l) * g_th.sat;
    }
    r *= g_th.bright, g *= g_th.bright, b *= g_th.bright;
    return ImVec4(ImClamp(r, 0.f, 1.f), ImClamp(g, 0.f, 1.f), ImClamp(b, 0.f, 1.f), v.w);
}
int month_day() { struct tm v = local_tm(now_s()); return (v.tm_mon + 1) * 100 + v.tm_mday; }
std::string holiday() {
    int md = month_day();
    if (md >= 1215 || md <= 115) return "winter";
    if (md >= 1025 && md <= 1101) return "halloween";
    if (md == 609) return "birthday";
    if (md == 401) return "fools";
    return "";
}
std::string theme_id() {
    std::string th = pstr("theme", "red");
    if (th == "auto") {
        int h = local_tm(now_s()).tm_hour;
        th = h >= 7 && h < 19 ? "amber" : "red";
    }
    if (g_time < pnum("themeUntil", -1)) th = pstr("themeTemp", th);
    return th;
}
void theme_apply() {
    std::string th = theme_id();
    float hue = th == "blue" ? 215.f : th == "green" ? 120.f : th == "amber" ? 28.f : th == "violet" ? 285.f : th == "cyan" ? 180.f : th == "gold" ? 42.f : th == "toxic" ? 85.f
              : th == "sepia" ? 25.f : th == "matrix" ? 120.f : th == "custom" ? (float)pint("hue", 0) : 0.f;
    g_th = Theme();
    g_th.c = cosf(hue * 3.14159265f / 180), g_th.s = sinf(hue * 3.14159265f / 180);
    g_th.thermal = th == "thermal";
    if (th == "mono") g_th.sat = 0;
    if (th == "sepia") g_th.sat = 0.35f;
    if (th == "gold") g_th.bright = 1.08f;
    if (th == "matrix") g_th.sat = 0.85f;
    g_th.sat *= pint("saturation", 100) / 100.f;
    {
        static std::string seen;
        if (seen != th) { seen = th; set_in("themesTried", th, Json(1)); }
    }
    if (on("nightMode")) g_th.sat *= 0.55f, g_th.bright *= 0.7f;
    g_th.bright *= 0.4f + 0.6f * pint("brightness", 100) / 100.f;
    g_th_on = hue != 0 || g_th.thermal || g_th.sat != 1 || g_th.bright != 1;
    g_color_hook = g_th_on ? theme_color : nullptr;
}
bool red_theme() { std::string th = theme_id(); return th == "red" || th.empty(); }

// ---------------------------------------------------------------- comfort
bool still() { return on("noAnim") || on("reduceMotion"); }       // no animations
bool calm() { return on("reduceMotion") || on("photoSafe"); }     // no glitches, flashes, particles
float text_scale() { return pint("textScale", 100) / 100.f; }

// ---------------------------------------------------------------- rows of the launcher's own settings
Item prow(const std::string &id, const std::string &label, const std::string &help, Json current, std::vector<std::pair<Json, std::string>> options,
          std::function<void(Json)> set) {
    Item r;
    r.kind = Item::CHOICE;
    r.id = id;
    r.label = upper(label);
    r.help = help;
    r.current = current;
    r.options = std::move(options);
    for (auto &o : r.options) o.second = upper(o.second);
    r.set = [set, id](Json v) { remember_for_undo(id); set(v); bump("settingsChanged"); };
    return r;
}
std::function<void(Json)> spf(const char *k) { return [k](Json v) { setPF(k, v); }; }
Item ptog(const char *k, const std::string &label, const std::string &help, bool def = false) {
    return prow(k, label, help, Json(on(k, def)), {{Json(false), OFF()}, {Json(true), ON()}}, spf(k));
}
Item pcells(const char *k, const std::string &label, const std::string &help, int def, int lo, int hi, int step) {
    Item r = prow(k, label, help, Json(pint(k, def)), {}, spf(k));
    r.kind = Item::CELLS;
    r.lo = lo, r.hi = hi, r.step = step;
    return r;
}
Item pchoice(const char *k, const std::string &label, const std::string &help, Json def, std::vector<std::pair<Json, std::string>> options) {
    Json cur = PF(k).is_null() ? def : PF(k);
    return prow(k, label, help, cur, std::move(options), spf(k));
}

void more_settings(Content &c, const std::string &cat) {
    if (cat == "look") {
        c.items.push_back(pchoice("theme", L("Тема", "Theme"), L("Цвет всего интерфейса: красный Blacklight, синий Blackwatch, зелёный Gentek и другие. «Авто» днём янтарная, ночью красная.",
                                                                    "The colour of the whole interface: Blacklight red, Blackwatch blue, Gentek green and more. Auto is amber by day and red at night."),
                                  Json("red"), {{Json("red"), L("Blacklight", "Blacklight")}, {Json("blue"), L("Blackwatch", "Blackwatch")}, {Json("green"), L("Gentek", "Gentek")},
                                                {Json("amber"), L("Янтарь", "Amber")}, {Json("violet"), L("Мутация", "Mutation")}, {Json("cyan"), L("Лёд", "Ice")},
                                                {Json("mono"), L("Монохром", "Monochrome")}, {Json("thermal"), L("Тепловизор", "Thermal")}, {Json("gold"), L("Платина", "Platinum")},
                                                {Json("toxic"), L("Токсин", "Toxin")}, {Json("sepia"), L("Сепия", "Sepia")}, {Json("matrix"), L("Терминал", "Terminal")},
                                                {Json("custom"), L("Свой", "Custom")}, {Json("auto"), L("Авто", "Auto")}}));
        c.items.push_back(pcells("brightness", L("Яркость интерфейса", "Interface brightness"), L("Яркость лаунчера отдельно от монитора.", "The launcher's brightness, apart from the screen's."), 100, 30, 100, 7));
        c.items.push_back(ptog("nightMode", L("Ночной режим", "Night mode"), L("Приглушённые цвета и яркость для игры в темноте.", "Muted colours and brightness for the dark.")));
        c.items.push_back(pchoice("textScale", L("Размер текста", "Text size"), L("Все надписи лаунчера крупнее или мельче.", "Every text of the launcher larger or smaller."), Json(100),
                                  {{Json(80), "80%"}, {Json(90), "90%"}, {Json(100), "100%"}, {Json(115), "115%"}, {Json(130), "130%"}, {Json(150), "150%"}}));
        c.items.push_back(pchoice("titleStyle", L("Заголовки", "Titles"), L("Как появляются заголовки: печатаются или расшифровываются из случайных знаков.", "How the titles appear: typed out, or decoded from random signs."),
                                  Json("type"), {{Json("type"), L("Печать", "Typed")}, {Json("decrypt"), L("Расшифровка", "Decoded")}, {Json("none"), L("Сразу", "At once")}}));
        c.items.push_back(head(L("Обои", "Wallpaper")));
        c.items.push_back(pchoice("wallMode", L("Обои", "Wallpaper"), L("Что за меню: ролики игры, картинки миссий или темнота.", "What is behind the menus: the game's films, the mission pictures or darkness."),
                                  Json("films"), {{Json("films"), L("Ролики", "Films")}, {Json("pictures"), L("Картинки", "Pictures")}, {Json("dark"), L("Темнота", "Dark")}}));
        c.items.push_back(pcells("wallDim", L("Затемнение обоев", "Wallpaper dimming"), L("Насколько обои темнее интерфейса.", "How much darker the wallpaper is than the interface."), 0, 0, 90, 9));
        c.items.push_back(pchoice("wallEvery", L("Смена картинок", "Pictures change"), L("Как часто меняется картинка на обоях.", "How often the wallpaper's picture changes."), Json(12),
                                  {{Json(6), L("6 с", "6 s")}, {Json(12), L("12 с", "12 s")}, {Json(30), L("30 с", "30 s")}, {Json(60), L("1 мин", "1 min")}}));
        c.items.push_back(ptog("parallax", L("Параллакс", "Parallax"), L("Обои чуть сдвигаются вслед за мышью.", "The wallpaper shifts a little after the mouse.")));
        c.items.push_back(head(L("Эффекты", "Effects")));
        c.items.push_back(ptog("scanlines", L("Строки развёртки", "Scan lines"), L("Тонкие полосы поверх всего, как в меню игры.", "Thin lines over everything, as in the game's menus."), true));
        c.items.push_back(ptog("grain", L("Шум плёнки", "Film grain"), L("Лёгкий шум поверх интерфейса.", "A light grain over the interface.")));
        c.items.push_back(ptog("vignette", L("Виньетка", "Vignette"), L("Тёмные края, как у старого монитора.", "Dark edges, as on an old monitor.")));
        c.items.push_back(ptog("grid", L("Тактическая сетка", "Tactical grid"), L("Сетка Blackwatch на фоне.", "Blackwatch's grid in the background.")));
        c.items.push_back(ptog("sweep", L("Сканер", "Scanner"), L("Раз в минуту экран проходит линия сканера.", "Once a minute a scanner line runs down the screen."), true));
        c.items.push_back(ptog("spores", L("Споры", "Spores"), L("Красные частицы поднимаются снизу.", "Red specks drift up from below."), true));
        c.items.push_back(ptog("tendrils", L("Щупальца", "Tendrils"), L("Щупальца вируса тянутся от краёв экрана.", "The virus's tendrils creep in from the edges.")));
        c.items.push_back(ptog("trail", L("След курсора", "Cursor trail"), L("За курсором тянется след из клеток.", "A trail of cells follows the cursor.")));
        c.items.push_back(ptog("ripple", L("Волна от клика", "Click ripple"), L("Клик мышью расходится кругом.", "A click spreads out in a ring."), true));
        c.items.push_back(ptog("heartbeat", L("Пульс", "Heartbeat"), L("Кардиограмма в правой колонке; чаще, когда выбрано «Играть».", "A heartbeat in the right column; faster when Play is selected."), true));
        c.items.push_back(ptog("infection", L("Уровень заражения", "Infection level"), L("Сводка о заражении Манхэттена в правой колонке.", "A Manhattan infection readout in the right column."), true));
        c.items.push_back(ptog("pet", L("Биомасса", "Biomass"), L("Питомец в главном меню: растёт от времени в игре.", "A pet in the main menu: it grows with the time played."), true));
        c.items.push_back(ptog("events", L("Случайные события", "Random events"), L("Иногда над городом пролетает вертолёт, пробегает охотник или проходит сканирование.",
                                                                                     "Now and then a helicopter flies over, a hunter runs by or a scan sweeps the city."), true));
        c.items.push_back(ptog("holidays", L("Праздники", "Holidays"), L("Снег зимой, Хэллоуин, день рождения игры 9 июня.", "Snow in winter, Halloween, the game's birthday on June 9."), true));
    } else if (cat == "comfort") {
        c.items.push_back(ptog("noAnim", L("Без анимаций", "No animations"), L("Экраны и заголовки появляются сразу. Для слабых ПК.", "Screens and titles appear at once. For slow PCs.")));
        c.items.push_back(ptog("reduceMotion", L("Меньше движения", "Reduce motion"), L("Без глитчей, тряски, частиц и параллакса.", "No glitches, shaking, particles or parallax.")));
        c.items.push_back(ptog("photoSafe", L("Без вспышек", "No flashes"), L("Безопасный режим для светочувствительных: никаких вспышек и мигания.", "A safe mode for photosensitivity: no flashes or blinking.")));
        c.items.push_back(ptog("contrast", L("Высокий контраст", "High contrast"), L("Без строк развёртки и красной дымки: текст читается лучше.", "No scan lines and no red haze: the text reads better.")));
        c.items.push_back(ptog("swapButtons", L("Поменять ✕ и ○", "Swap ✕ and ○"), L("Подтверждение кругом, отмена крестом (японская раскладка).", "Confirm with circle, cancel with cross (the Japanese way).")));
        c.items.push_back(ptog("keyOverlay", L("Показывать нажатия", "Show key presses"), L("Нажатые клавиши видны внизу экрана: для стримов и гайдов.", "The keys pressed show at the bottom: for streams and guides.")));
        c.items.push_back(ptog("fps", L("Счётчик FPS лаунчера", "Launcher FPS counter"), L("Частота кадров самого лаунчера в углу.", "The launcher's own frame rate in a corner.")));
        c.items.push_back(head(L("Субтитры роликов", "Film subtitles")));
        c.items.push_back(pchoice("subSize", L("Размер", "Size"), L("Размер субтитров в роликах.", "The size of the films' subtitles."), Json(100),
                                  {{Json(80), "80%"}, {Json(100), "100%"}, {Json(125), "125%"}, {Json(150), "150%"}}));
        c.items.push_back(ptog("subBack", L("Подложка", "Background"), L("Тёмная плашка под субтитрами.", "A dark box under the subtitles.")));
        c.items.push_back(pchoice("subColor", L("Цвет", "Colour"), L("Цвет субтитров.", "The subtitles' colour."), Json("cream"),
                                  {{Json("cream"), L("Кремовый", "Cream")}, {Json("white"), L("Белый", "White")}, {Json("yellow"), L("Жёлтый", "Yellow")}, {Json("red"), L("Красный", "Red")}}));
        c.items.push_back(pchoice("subPos", L("Положение", "Position"), L("Где субтитры: под роликом или поверх него.", "Where the subtitles are: under the film or over it."), Json("under"),
                                  {{Json("under"), L("Под роликом", "Under")}, {Json("over"), L("Поверх", "Over")}}));
        c.items.push_back(head(L("Здоровье", "Health")));
        c.items.push_back(pchoice("breakAfter", L("Напомнить о перерыве", "Break reminder"), L("После игры дольше этого лаунчер напомнит размяться.", "After playing longer than this, the launcher reminds you to stretch."),
                                  Json(120), {{Json(0), OFF()}, {Json(60), L("1 час", "1 hour")}, {Json(120), L("2 часа", "2 hours")}, {Json(180), L("3 часа", "3 hours")}}));
        c.items.push_back(pchoice("dailyLimit", L("Дневной лимит", "Daily limit"), L("Предупреждение, когда за день сыграно больше.", "A warning when more than this is played in a day."), Json(0),
                                  {{Json(0), OFF()}, {Json(60), L("1 час", "1 hour")}, {Json(120), L("2 часа", "2 hours")}, {Json(240), L("4 часа", "4 hours")}}));
        c.items.push_back(pchoice("weeklyGoal", L("Цель на неделю", "Weekly goal"), L("Сколько часов хочется сыграть за неделю: прогресс в Лаборатории.", "How many hours to play this week: the progress is in the Lab."), Json(0),
                                  {{Json(0), OFF()}, {Json(3), L("3 часа", "3 hours")}, {Json(5), L("5 часов", "5 hours")}, {Json(10), L("10 часов", "10 hours")}}));
    } else if (cat == "sound") {
        c.items.push_back(head(L("Звуки и тишина", "Sounds and quiet")));
        c.items.push_back(pcells("uiVolume", L("Громкость звуков меню", "Menu sound volume"), L("Звуки интерфейса отдельно от музыки.", "The interface's sounds apart from the music."), 60, 0, 100, 10));
        c.items.push_back(ptog("muteUnfocused", L("Тишина в фоне", "Quiet in background"), L("Музыка замолкает, когда окно лаунчера не в фокусе.", "The music goes quiet when the launcher is not in front.")));
        c.items.push_back(ptog("quietHours", L("Тихие часы", "Quiet hours"), L("С 23:00 до 8:00 музыка не играет.", "No music from 23:00 to 8:00.")));
        c.items.push_back(pchoice("sleep", L("Таймер сна", "Sleep timer"), L("Музыка выключится через это время.", "The music stops after this long."), Json(0),
                                  {{Json(0), OFF()}, {Json(15), L("15 мин", "15 min")}, {Json(30), L("30 мин", "30 min")}, {Json(60), L("1 час", "1 hour")}}));
    } else if (cat == "launcher") {
        c.items.push_back(head(L("Окно и поведение", "Window and behaviour")));
        c.items.push_back(ptog("onTop", L("Поверх других окон", "Always on top"), L("Окно лаунчера всегда поверх остальных.", "The launcher's window stays above the others.")));
        c.items.push_back(pcells("opacity", L("Прозрачность окна", "Window opacity"), L("Для оконного режима.", "For the windowed mode."), 100, 40, 100, 6));
        c.items.push_back(pchoice("fpsCap", L("Частота кадров лаунчера", "Launcher frame rate"), L("Меньше — тише вентиляторы.", "Lower is quieter fans."), Json(0),
                                  {{Json(30), "30"}, {Json(60), "60"}, {Json(0), L("Как монитор", "As the screen")}}));
        c.items.push_back(ptog("idleSlow", L("Экономия в фоне", "Save power in background"), L("Когда окно не в фокусе, лаунчер рисует реже.", "When the window is not in front, the launcher draws less often."), true));
        c.items.push_back(ptog("confirmQuit", L("Спрашивать о выходе", "Confirm quitting"), L("Выход из лаунчера с вопросом. Двойной Esc выходит сразу.", "Quitting asks first. A double Esc quits at once."), true));
        c.items.push_back(ptog("remember", L("Помнить раздел", "Remember the section"), L("Лаунчер открывается там, где его закрыли.", "The launcher opens where it was closed.")));
        c.items.push_back(ptog("exitAnim", L("Анимация выхода", "Quit animation"), L("Экран гаснет с помехами при выходе.", "The screen fades out with static on quitting."), true));
        c.items.push_back(pchoice("saverAfter", L("Хранитель экрана", "Screen saver"), L("Через сколько простоя включается заставка.", "After how long idle the screen saver comes."), Json(150),
                                  {{Json(0), OFF()}, {Json(60), L("1 мин", "1 min")}, {Json(150), L("2,5 мин", "2.5 min")}, {Json(300), L("5 мин", "5 min")}, {Json(600), L("10 мин", "10 min")}}));
        c.items.push_back(pchoice("saverStyle", L("Вид заставки", "Screen saver style"), L("Логотип с советами, большие часы или тур по разделам.", "The logo with tips, a big clock, or a tour of the sections."), Json("logo"),
                                  {{Json("logo"), L("Логотип", "Logo")}, {Json("clock"), L("Часы", "Clock")}, {Json("tour"), L("Тур", "Tour")}}));
        c.items.push_back(ptog("sessionTimer", L("Время в лаунчере", "Time in the launcher"), L("Сколько минут лаунчер открыт: в верхней строке.", "How long the launcher has been open: in the top band.")));
        c.items.push_back(ptog("streamer", L("Режим стримера", "Streamer mode"), L("Прячет имя игрока и пути к папкам.", "Hides the player's name and the folders' paths.")));
        c.items.push_back(ptog("bootSeq", L("Терминал при запуске", "Terminal at start"), L("При запуске лаунчера — три секунды терминала Blackwatch (любая клавиша пропускает).",
                                                                                              "At start, three seconds of a Blackwatch terminal (any key skips it)."), true));
        c.items.push_back(ptog("radio", L("Перехваты Blackwatch", "Blackwatch intercepts"), L("Под меню иногда показываются перехваты радиосвязи (выдуманные лаунчером).",
                                                                                          "Under the menu, radio intercepts show now and then (made up by the launcher)."), true));
    }
    hundred_settings(c, cat);
}

// ---------------------------------------------------------------- the launcher's own texts: intercepts, news, answers
const std::vector<std::pair<const char *, const char *>> &intercepts() {
    static const std::vector<std::pair<const char *, const char *>> v = {
        {"Отряд «Браво» на позиции. Цель не обнаружена.", "Bravo team in position. No target sighted."},
        {"Датчики в Мидтауне фиксируют рост биомассы.", "Midtown sensors report growing biomass."},
        {"Всем постам: объект может принять любой облик.", "All posts: the subject can take any face."},
        {"Вертолёт три-один, запрашиваю огневую поддержку.", "Gunship three-one, requesting fire support."},
        {"Карантинная линия на Ист-Сайде прорвана.", "The quarantine line on the East Side is breached."},
        {"Командование: гражданских к мостам не подпускать.", "Command: keep civilians away from the bridges."},
        {"Проверка связи. Повторяю, проверка связи.", "Comms check. Repeat, comms check."},
        {"Детектор у базы сработал на своего. Перепроверить.", "The base detector flagged one of ours. Recheck."},
        {"Наблюдаю движение на крышах. Слишком быстро для человека.", "Movement on the rooftops. Too fast for a man."},
        {"Шифр сменён. Новые коды в 06:00.", "Cipher changed. New codes at 06:00."},
        {"Отбой тревоги в Челси. Ложное срабатывание.", "Stand down in Chelsea. False alarm."},
        {"Всем подразделениям: охотники замечены у парка.", "All units: hunters sighted near the park."},
    };
    return v;
}
const std::vector<std::pair<const char *, const char *>> &answers() {  // the eight-ball
    static const std::vector<std::pair<const char *, const char *>> v = {
        {"Да. Поглоти и узнай больше.", "Yes. Consume and learn more."}, {"Нет. Даже вирус против.", "No. Even the virus says no."},
        {"Спроси позже: Blackwatch слушает.", "Ask later: Blackwatch is listening."}, {"Без сомнений.", "Without a doubt."},
        {"Шансы как у морпеха против охотника.", "The odds of a marine against a hunter."}, {"Сначала прокачай когти.", "Upgrade your claws first."},
        {"Это знает только Цепь событий.", "Only the Web of Intrigue knows."}, {"Скорее да, чем нет.", "More yes than no."},
        {"Определённо нет.", "Definitely not."}, {"Звёзды над Манхэттеном говорят «да».", "The stars over Manhattan say yes."},
        {"Попробуй ещё раз — в другом облике.", "Try again, in another face."}, {"Всё решит следующая миссия.", "The next mission will decide."},
    };
    return v;
}
std::string pick(const std::vector<std::pair<const char *, const char *>> &v, unsigned seed) {
    const auto &p = v[seed % v.size()];
    return ru() ? p.first : p.second;
}
std::string horoscope() {
    static const std::vector<std::pair<const char *, const char *>> v = {
        {"День для скрытности: меняй облик почаще.", "A day for stealth: change your face often."},
        {"Звёзды советуют держаться крыш.", "The stars advise staying on the rooftops."},
        {"Сегодня охотники особенно злы. Не задерживайся.", "Hunters are angry today. Don't linger."},
        {"Удачный день, чтобы поглотить командира.", "A good day to consume a commander."},
        {"Не верь учёным в белых халатах.", "Don't trust the scientists in white coats."},
        {"Твоя биомасса растёт. Отпразднуй.", "Your biomass is growing. Celebrate."},
        {"Танк сегодня твой лучший друг.", "Today a tank is your best friend."},
        {"Слушай перехваты: в них подсказка.", "Listen to the intercepts: there is a hint."},
    };
    return pick(v, (unsigned)(now_s() / 86400) * 7 + hash32(ST["profile"]["name"].str()));
}
std::string codename(unsigned seed) {
    static const char *a_ru[] = {"Красный", "Тихий", "Голодный", "Серый", "Ночной", "Ржавый", "Безликий", "Последний"};
    static const char *b_ru[] = {"Коготь", "Улей", "Призрак", "Ястреб", "Шрам", "Клинок", "Рой", "Эхо"};
    static const char *a_en[] = {"Red", "Silent", "Hungry", "Grey", "Night", "Rusty", "Faceless", "Last"};
    static const char *b_en[] = {"Claw", "Hive", "Ghost", "Hawk", "Scar", "Blade", "Swarm", "Echo"};
    return upper(std::string(ru() ? a_ru[seed % 8] : a_en[seed % 8]) + " " + (ru() ? b_ru[(seed / 8) % 8] : b_en[(seed / 8) % 8]) + "-" + std::to_string(10 + seed % 89));
}
std::string challenge(unsigned seed) {
    static const std::vector<std::pair<const char *, const char *>> v = {
        {"Пройди миссию, не используя оружие.", "Finish a mission without guns."}, {"Только когти, весь вечер.", "Claws only, all evening."},
        {"Ни разу не спускайся на землю дольше минуты.", "Never stay on the ground longer than a minute."},
        {"Проникни на базу, не поднимая тревоги.", "Get into a base without raising the alarm."}, {"Угони вертолёт и не разбей его.", "Steal a helicopter and keep it whole."},
        {"Поглоти пять целей Цепи событий.", "Consume five Web of Intrigue targets."}, {"Пройди испытание на золото.", "Win a gold medal in an event."},
        {"Играй без улучшений брони.", "Play without armour upgrades."},
    };
    return pick(v, seed);
}

// ---------------------------------------------------------------- particles and the rest that moves
struct Spark { float x, y, vx, vy, life, max, size; int kind; };
std::vector<Spark> g_sparks;
std::deque<ImVec2> g_trail;
struct Ripple { ImVec2 p; float t0; };
std::vector<Ripple> g_ripples;
std::deque<std::pair<std::string, float>> g_keys_shown;
float g_event_next = 40, g_event_t0 = -100;
int g_event_kind = 0;
float g_osd_t0 = -10;
std::string g_osd_text;
float g_osd_level = 0;
float g_shake_t0 = -10, g_exit_t0 = -1, g_flip_until = -1, g_disco_until = -1;
float g_hold_back = 0;
float g_last_esc = -10;
std::string g_typed;  // the last letters typed on the main menu (secret words)
float g_typed_at = 0;
int g_logo_clicks = 0;

void osd(const std::string &text, float level = -1) {
    g_osd_text = text;
    g_osd_level = level;
    g_osd_t0 = g_time;
}
void sfx_pitch(const char *name, float ratio) {
    sfx(name);
    auto it = g_sfx.find(name);
    if (it != g_sfx.end() && it->second.s) SDL_SetAudioStreamFrequencyRatio(it->second.s, ratio);
}

// The real level of the playing track (its samples around the current position), 0..1.
float track_level(const Track &tr) {
    if (!tr.s || !tr.wav || !tr.second || tr.gain <= 0) return 0;
    int queued = SDL_GetAudioStreamQueued(tr.s);
    long long pos = (long long)tr.pos - (queued > 0 ? queued : 0);
    if (pos < 0) pos += tr.len;
    pos -= pos % 4;
    double sum = 0;
    int n = 0;
    for (long long i = pos; i < pos + 2048 && i + 4 <= (long long)tr.len; i += 8, ++n) {
        Sint16 l, r;
        memcpy(&l, tr.wav + i, 2);
        memcpy(&r, tr.wav + i + 2, 2);
        sum += ((double)l * l + (double)r * r) / 2;
    }
    return n ? ImClamp((float)sqrt(sum / n) / 9000.f, 0.f, 1.f) * tr.gain : 0.f;
}
void track_seek(Track &tr, float seconds) {
    if (!tr.s || !tr.second) return;
    long long p = (long long)(ImMax(0.f, seconds) * tr.second);
    p -= p % 4;
    if (p >= (long long)tr.len) p = tr.len - 4;
    SDL_ClearAudioStream(tr.s);
    tr.pos = (Uint32)ImMax(0LL, p);
    tr.ended = false;
}

void sparks_tick(bool menu) {
    if (calm() || !menu) { g_sparks.clear(); return; }
    float dt = ImMin(g_dt, 0.05f);
    std::string hol = on("holidays", true) ? holiday() : "";
    if (on("spores", true) && g_sparks.size() < 60 && rand() % 100 < 30)
        g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.9f), (rand() % 100 - 50) * 0.002f * U, -(0.01f + (rand() % 100) / 3000.f) * U, 0, 6 + (rand() % 60) / 10.f,
                            U * (0.0015f + (rand() % 100) / 40000.f), 0});
    if (hol == "winter" && g_sparks.size() < 160 && rand() % 100 < 60)
        g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.05f), (rand() % 100 - 50) * 0.0004f * U, (0.02f + (rand() % 100) / 2500.f) * U, 0, 12, U * (0.002f + (rand() % 100) / 30000.f), 1});
    if ((hol == "birthday" || g_disco_until > g_time) && g_sparks.size() < 160 && rand() % 100 < 50)
        g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.05f), (rand() % 100 - 50) * 0.002f * U, (0.03f + (rand() % 100) / 2000.f) * U, 0, 8, U * 0.004f, 2 + rand() % 4});
    if (hol == "halloween" && g_sparks.size() < 50 && rand() % 100 < 6)
        g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.9f), 0, -(0.008f + (rand() % 100) / 5000.f) * U, 0, 10, U * 0.006f, 6});
    for (auto &s : g_sparks) {
        s.life += dt;
        s.x += (s.vx + sinf(g_time * 0.8f + s.y * 0.01f) * U * 0.004f) * dt;
        s.y += s.vy * dt;
        float a = ImClamp(ImMin(s.life / 0.8f, (s.max - s.life) / 1.2f), 0.f, 1.f);
        ImVec4 c = s.kind == 1 ? CREAM : s.kind == 6 ? ORANGE : s.kind >= 2 ? (s.kind == 2 ? RED : s.kind == 3 ? ORANGE : s.kind == 4 ? CREAM : MARKER) : RED;
        if (s.kind >= 2 && s.kind <= 5) DL->AddRectFilled(ImVec2(s.x, s.y), ImVec2(s.x + s.size, s.y + s.size * 0.6f), col(c, a));
        else if (s.kind == 6) {
            DL->AddCircleFilled(ImVec2(s.x, s.y), s.size, col(ORANGE, a * 0.8f));
            DL->AddTriangleFilled(ImVec2(s.x - s.size * 0.3f, s.y - s.size * 0.2f), ImVec2(s.x - s.size * 0.1f, s.y - s.size * 0.5f), ImVec2(s.x + s.size * 0.1f, s.y - s.size * 0.2f), col(rgba(1, 0, 1), a));
        } else DL->AddCircleFilled(ImVec2(s.x, s.y), s.size, col(c, a * (s.kind ? 0.8f : 0.55f)));
    }
    g_sparks.erase(std::remove_if(g_sparks.begin(), g_sparks.end(), [](const Spark &s) { return s.life > s.max || s.y < -20 || s.y > H_ + 20; }), g_sparks.end());
}

void tendrils() {
    if (!on("tendrils") || calm()) return;
    for (int i = 0; i < 6; ++i) {
        bool left = i % 2 == 0;
        float base = Y(0.15f + 0.13f * i), grow = 0.5f + 0.5f * sinf(g_time * 0.23f + i * 1.7f), len = X(0.12f) * grow;
        float x0 = left ? 0 : W_, dir = left ? 1.f : -1.f;
        ImVec2 p0(x0, base), p1(x0 + dir * len * 0.35f, base + sinf(g_time * 0.7f + i) * Y(0.03f)), p2(x0 + dir * len * 0.7f, base - cosf(g_time * 0.5f + i) * Y(0.04f)),
            p3(x0 + dir * len, base + sinf(g_time * 0.9f + i * 2) * Y(0.02f));
        for (int k = 3; k >= 1; --k) DL->AddBezierCubic(p0, p1, p2, p3, col(rgba(120, 0, 6), 0.25f / k), U * 0.004f * k * (1.2f - grow * 0.3f), 24);
        DL->AddCircleFilled(p3, U * 0.003f, col(RED, 0.6f));
    }
}

void heartbeat(bool fast) {
    if (!on("heartbeat", true)) return;
    float x0 = X(0.835f), x1 = X(0.925f), cy = Y(0.83f), amp = Y(0.022f);
    float rate = fast ? 2.2f : 1.15f, speed = 0.35f;
    std::vector<ImVec2> pts;
    for (int i = 0; i <= 60; ++i) {
        float f = i / 60.f, ph = fmodf(g_time * rate * speed * 3 - f * 3, 1.f), y = 0;
        if (ph > 0.10f && ph < 0.14f) y = -amp * 0.25f;
        else if (ph > 0.16f && ph < 0.19f) y = amp;
        else if (ph > 0.19f && ph < 0.23f) y = -amp * 0.55f;
        else if (ph > 0.30f && ph < 0.38f) y = -amp * 0.2f;
        pts.push_back(ImVec2(x0 + (x1 - x0) * f, cy - y));
    }
    DL->AddPolyline(pts.data(), (int)pts.size(), col(RED, 0.75f), ImMax(1.f, H_ / 600), 0);
    gtext(U * 0.011f, x0, cy + amp * 1.1f, RED_DIM, std::to_string(fast ? 118 : 64) + " BPM");
}

void infection_readout() {
    if (!on("infection", true)) return;
    long long d = now_s() / 86400;
    int pct = 12 + (int)(hash32(std::to_string(d)) % 60);
    std::string a = upper(L("Манхэттен", "Manhattan")), b = upper(L("Заражено ", "Infected ")) + std::to_string(pct) + "%";
    float h = U * 0.012f;
    gtext(h, X(0.835f), Y(0.105f), RED_DIM, a);
    gtext(h, X(0.835f), Y(0.105f) + h * 1.3f, RED, b);
    float bw = X(0.075f);
    DL->AddRectFilled(ImVec2(X(0.835f), Y(0.105f) + h * 2.8f), ImVec2(X(0.835f) + bw, Y(0.105f) + h * 3.2f), col(CELL_OFF));
    DL->AddRectFilled(ImVec2(X(0.835f), Y(0.105f) + h * 2.8f), ImVec2(X(0.835f) + bw * pct / 100.f, Y(0.105f) + h * 3.2f), col(RED));
}

// The pet: a blob of biomass that grows with the hours played, looks at the cursor, has a name.
void pet() {
    if (!on("pet", true)) return;
    float hours = (float)total_played() / 3600.f;
    int stage = hours < 1 ? 0 : hours < 5 ? 1 : hours < 15 ? 2 : hours < 40 ? 3 : 4;
    static const char *names_ru[] = {"Клетка", "Колония", "Биомасса", "Охотник", "Высший охотник"};
    static const char *names_en[] = {"Cell", "Colony", "Biomass", "Hunter", "Supreme Hunter"};
    float r = U * (0.012f + 0.006f * stage) * (1 + 0.04f * sinf(g_time * 2.3f));
    ImVec2 c(X(0.875f), Y(0.70f));
    std::vector<ImVec2> pts;
    for (int i = 0; i < 28; ++i) {
        float a = i / 28.f * 6.2831853f, w = 1 + 0.12f * sinf(a * 3 + g_time * 2.1f) + 0.08f * sinf(a * 5 - g_time * 1.3f);
        pts.push_back(ImVec2(c.x + cosf(a) * r * w, c.y + sinf(a) * r * w * 0.85f));
    }
    DL->AddConvexPolyFilled(pts.data(), (int)pts.size(), col(rgba(110, 0, 8), 0.9f));
    DL->AddPolyline(pts.data(), (int)pts.size(), col(RED, 0.8f), ImMax(1.f, H_ / 700), ImDrawFlags_Closed);
    ImVec2 m = ImGui::GetIO().MousePos, d(m.x - c.x, m.y - c.y);
    float dl = sqrtf(d.x * d.x + d.y * d.y) + 1;
    ImVec2 look(d.x / dl * r * 0.12f, d.y / dl * r * 0.12f);
    bool blink = fmodf(g_time, 5.3f) < 0.12f || pet_asleep();
    for (int e = -1; e <= 1; e += 2) {
        ImVec2 ec(c.x + e * r * 0.32f, c.y - r * 0.15f);
        if (blink) DL->AddLine(ImVec2(ec.x - r * 0.12f, ec.y), ImVec2(ec.x + r * 0.12f, ec.y), col(CREAM), ImMax(1.f, r * 0.06f));
        else {
            DL->AddCircleFilled(ec, r * 0.16f, col(CREAM));
            DL->AddCircleFilled(ImVec2(ec.x + look.x, ec.y + look.y), r * 0.08f, col(rgba(1, 0, 1)));
        }
    }
    hundred_pet(c, r);
    std::string name = pstr("petName").empty() ? (ru() ? names_ru[stage] : names_en[stage]) : pstr("petName");
    float h = U * 0.012f;
    gtext(h, c.x - tw(h, upper(name)) / 2, c.y + r * 1.3f, RED_DIM, upper(name));
    ImRect hit(ImVec2(c.x - r, c.y - r), ImVec2(c.x + r, c.y + r));
    if (clicked(hit)) {
        bump("petPets");
        quest_bump("q.pet", 1);
        sfx_pitch("ui_fe_ht_nav", 0.6f + (rand() % 60) / 100.f);
        static const std::vector<std::pair<const char *, const char *>> says = {{"Мррр… биомасса довольна.", "Purr… the biomass is pleased."},
                                                                               {"Хочу поглотить командира.", "I want to consume a commander."},
                                                                               {"Поиграй уже, я голоден.", "Play already, I'm hungry."},
                                                                               {"*булькает*", "*gurgles*"}};
        toast(upper(name) + ": " + pick(says, (unsigned)rand()));
        if (pint("petPets") >= 20) secret("pet");
    }
}

// Random events over the menu: a helicopter, a hunter, a Blackwatch scan.
void events() {
    if (!on("events", true) || calm()) return;
    float age = g_time - g_event_t0;
    if (g_time > g_event_next && age > 12) {
        g_event_t0 = g_time;
        g_event_kind = rand() % 3;
        g_event_next = g_time + 45 + rand() % 90;
        age = 0;
    }
    if (age > 9) return;
    if (g_event_kind == 0) {  // a helicopter across the top
        float x = X(-0.1f) + (X(1.2f)) * (age / 9), y = Y(0.16f) + sinf(age * 1.3f) * Y(0.01f), s = U * 0.018f;
        ImU32 k = col(rgba(30, 0, 2), 0.9f);
        DL->AddRectFilled(ImVec2(x - s * 1.2f, y - s * 0.35f), ImVec2(x + s * 1.1f, y + s * 0.35f), k, s * 0.3f);
        DL->AddRectFilled(ImVec2(x - s * 3.0f, y - s * 0.12f), ImVec2(x - s * 1.1f, y + s * 0.08f), k);
        float rot = fabsf(sinf(g_time * 40)) * s * 2.2f;
        DL->AddLine(ImVec2(x - rot, y - s * 0.55f), ImVec2(x + rot, y - s * 0.55f), col(rgba(60, 0, 4), 0.8f), ImMax(1.f, s * 0.1f));
        if (fmodf(g_time, 1.f) < 0.15f) DL->AddCircleFilled(ImVec2(x + s * 1.1f, y + s * 0.3f), s * 0.15f, col(RED));
        DL->AddTriangleFilled(ImVec2(x + s * 1.1f, y), ImVec2(x + s * 4, y + s * 4), ImVec2(x + s * 1.6f, y + s * 4.5f), col(CREAM, 0.05f));
    } else if (g_event_kind == 1) {  // a hunter running along the bottom
        float x = X(1.05f) - X(1.2f) * (age / 6), y = Y(0.875f), s = U * 0.03f;
        if (age > 6) return;
        ImU32 k = col(rgba(25, 0, 2), 0.95f);
        DL->AddEllipseFilled(ImVec2(x, y - s * 0.9f), ImVec2(s * 0.8f, s * 0.55f), k);
        DL->AddCircleFilled(ImVec2(x - s * 0.75f, y - s * 1.05f), s * 0.28f, k);
        float leg = sinf(age * 18) * s * 0.4f;
        DL->AddLine(ImVec2(x - s * 0.3f, y - s * 0.5f), ImVec2(x - s * 0.3f + leg, y), k, s * 0.18f);
        DL->AddLine(ImVec2(x + s * 0.4f, y - s * 0.5f), ImVec2(x + s * 0.4f - leg, y), k, s * 0.18f);
        DL->AddLine(ImVec2(x - s * 0.6f, y - s * 0.8f), ImVec2(x - s * 1.2f, y - s * 0.3f + leg * 0.5f), k, s * 0.16f);
        DL->AddCircleFilled(ImVec2(x - s * 0.85f, y - s * 1.1f), s * 0.05f, col(RED));
    } else {  // a Blackwatch scan
        float y = Y(0.09f) + (Y(0.89f) - Y(0.09f)) * ImClamp(age / 4, 0.f, 1.f);
        if (age < 4) {
            DL->AddRectFilledMultiColor(ImVec2(0, y - Y(0.03f)), ImVec2(W_, y), col(rgba(40, 120, 255), 0), col(rgba(40, 120, 255), 0), col(rgba(40, 120, 255), 0.18f), col(rgba(40, 120, 255), 0.18f));
            DL->AddLine(ImVec2(0, y), ImVec2(W_, y), col(rgba(120, 190, 255), 0.6f), ImMax(1.f, H_ / 500));
        }
        std::string s = age < 4 ? upper(L("Blackwatch: сканирование…", "Blackwatch: scanning…")) : upper(L("Цель не обнаружена", "No target found"));
        float h = U * 0.016f;
        gtext(h, X(0.5f) - tw(h, s) / 2, Y(0.10f), rgba(120, 190, 255, ImClamp((9 - age) / 1.5f, 0.f, 1.f)), s);
    }
}

void cursor_fx() {
    ImVec2 m = ImGui::GetIO().MousePos;
    if (on("trail") && !calm()) {
        if (mouse_moved()) g_trail.push_front(m);
        while (g_trail.size() > 18) g_trail.pop_back();
        for (size_t i = 0; i < g_trail.size(); ++i) {
            float a = 1 - i / 18.f, s = U * 0.004f * a;
            DL->AddRectFilled(ImVec2(g_trail[i].x - s, g_trail[i].y - s), ImVec2(g_trail[i].x + s, g_trail[i].y + s), col(RED, 0.5f * a));
        }
        if (!mouse_moved() && !g_trail.empty()) g_trail.pop_back();
    }
    if (on("ripple", true) && !calm() && ImGui::IsMouseClicked(0)) g_ripples.push_back({m, g_time});
    for (auto &r : g_ripples) {
        float age = g_time - r.t0, a = 1 - age / 0.6f;
        if (a > 0) DL->AddCircle(r.p, U * 0.05f * ease_out(age / 0.6f), col(ORANGE, 0.6f * a), 32, ImMax(1.f, U * 0.002f));
    }
    g_ripples.erase(std::remove_if(g_ripples.begin(), g_ripples.end(), [](const Ripple &r) { return g_time - r.t0 > 0.6f; }), g_ripples.end());
}

// Over everything, at the end of the frame: the screen-wide effects.
void screen_fx() {
    if (on("grid")) {
        float step = U * 0.06f;
        for (float x = fmodf(g_time * 4, step); x < W_; x += step) DL->AddLine(ImVec2(x, 0), ImVec2(x, H_), col(RED, 0.035f));
        for (float y = 0; y < H_; y += step) DL->AddLine(ImVec2(0, y), ImVec2(W_, y), col(RED, 0.035f));
    }
    if (on("sweep", true) && !calm()) {
        float ph = fmodf(g_time, 60.f);
        if (ph < 2.5f) {
            float y = H_ * ph / 2.5f;
            DL->AddRectFilledMultiColor(ImVec2(0, y - Y(0.05f)), ImVec2(W_, y), col(RED, 0), col(RED, 0), col(RED, 0.08f), col(RED, 0.08f));
        }
    }
    if (on("grain") && !calm()) {
        for (int i = 0; i < 220; ++i) {
            float x = (rand() % 10000) / 10000.f * W_, y = (rand() % 10000) / 10000.f * H_, s = ImMax(1.f, H_ / 700);
            DL->AddRectFilled(ImVec2(x, y), ImVec2(x + s, y + s), col(i % 2 ? CREAM : rgba(1, 0, 1), 0.08f));
        }
    }
    if (on("vignette")) {
        ImU32 k = col(rgba(0, 0, 0), 0.65f), z = col(rgba(0, 0, 0), 0);
        float e = W_ * 0.12f, v = H_ * 0.15f;
        DL->AddRectFilledMultiColor(ImVec2(0, 0), ImVec2(e, H_), k, z, z, k);
        DL->AddRectFilledMultiColor(ImVec2(W_ - e, 0), ImVec2(W_, H_), z, k, k, z);
        DL->AddRectFilledMultiColor(ImVec2(0, 0), ImVec2(W_, v), k, k, z, z);
        DL->AddRectFilledMultiColor(ImVec2(0, H_ - v), ImVec2(W_, H_), z, z, k, k);
    }
    if (g_disco_until > g_time && !on("photoSafe")) {
        static const ImVec4 cs[] = {rgba(255, 0, 60), rgba(255, 160, 0), rgba(0, 200, 255), rgba(160, 0, 255)};
        DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(cs[(int)(g_time * 4) % 4], 0.12f));
    }
}

// The things that show over the menus: the OSD, the key presses, the FPS, the unlocked achievement.
void hud_overlays() {
    float age = g_time - g_osd_t0;
    if (age < 1.6f && !g_osd_text.empty()) {
        float a = ImClamp((1.6f - age) / 0.3f, 0.f, 1.f), h = U * 0.022f, w = X(0.22f);
        ImRect r(ImVec2(X(0.5f) - w / 2, Y(0.78f)), ImVec2(X(0.5f) + w / 2, Y(0.78f) + h * (g_osd_level >= 0 ? 3.2f : 2)));
        float old = g_alpha;
        g_alpha *= a;
        DL->AddRectFilled(r.Min, r.Max, col(rgba(8, 0, 1), 0.92f));
        brackets(r, U * 0.012f, RED_LINE);
        gtext(h, X(0.5f) - tw(h, g_osd_text) / 2, r.Min.y + h * 0.4f, ORANGE, g_osd_text, true);
        if (g_osd_level >= 0) {
            float cw = (w - h * 2) / 20;
            for (int i = 0; i < 20; ++i)
                DL->AddRectFilled(ImVec2(r.Min.x + h + i * cw, r.Min.y + h * 1.9f), ImVec2(r.Min.x + h + i * cw + cw * 0.7f, r.Min.y + h * 2.6f), col(i < g_osd_level * 20 ? CELL : CELL_OFF));
        }
        g_alpha = old;
    }
    if (on("keyOverlay")) {
        float x = X(0.03f), y = Y(0.86f), h = U * 0.017f;
        for (auto &k : g_keys_shown) {
            float a = ImClamp(1 - (g_time - k.second) / 2.5f, 0.f, 1.f);
            if (a <= 0) continue;
            float w = tw(h, k.first) + h;
            DL->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h * 1.5f), col(rgba(30, 0, 3), 0.85f * a), h * 0.25f);
            DL->AddRect(ImVec2(x, y), ImVec2(x + w, y + h * 1.5f), col(RED, a), h * 0.25f);
            gtext(h, x + h * 0.5f, y + h * 0.1f, rgba(255, 236, 214, a), k.first);
            x += w + h * 0.4f;
        }
        while (!g_keys_shown.empty() && g_time - g_keys_shown.front().second > 2.5f) g_keys_shown.pop_front();
    }
    if (on("fps")) {
        char b[32];
        snprintf(b, sizeof b, "%.0f FPS", ImGui::GetIO().Framerate);
        gtext(U * 0.014f, X(0.005f), Y(0.003f), ORANGE, b);
    }
    // An achievement just unlocked: a plate at the top, three seconds.
    if (!g_feat_queue.empty()) {
        if (g_time - g_feat_t0 > 3.6f) {
            g_feat_t0 = g_time;
            sfx_pitch("ui_fe_main_select", 1.25f);
        }
        float fa = g_time - g_feat_t0;
        if (fa > 3.5f) { g_feat_queue.pop_front(); return; }
        float a = ImClamp(ImMin(fa / 0.25f, (3.5f - fa) / 0.4f), 0.f, 1.f), h = U * 0.02f;
        std::string head_ = upper(L("Достижение лаунчера", "Launcher achievement")), name = upper(g_feat_queue.front());
        float w = ImMax(tw(h, head_), tw(h * 1.3f, name)) + h * 4;
        ImRect r(ImVec2(X(0.5f) - w / 2, Y(0.11f) - (1 - a) * h), ImVec2(X(0.5f) + w / 2, Y(0.11f) + h * 3.4f - (1 - a) * h));
        float old = g_alpha;
        g_alpha *= a;
        DL->AddRectFilled(r.Min, r.Max, col(rgba(12, 0, 2), 0.95f));
        brackets(r, U * 0.014f, ORANGE, 2);
        if (!calm()) DL->AddRectFilled(r.Min, r.Max, col(CREAM, 0.25f * ImClamp(1 - fa / 0.4f, 0.f, 1.f)));
        gtext(h, X(0.5f) - tw(h, head_) / 2, r.Min.y + h * 0.4f, RED, head_);
        gtext(h * 1.3f, X(0.5f) - tw(h * 1.3f, name) / 2, r.Min.y + h * 1.6f, ORANGE, name, true);
        g_alpha = old;
    }
}

// ---------------------------------------------------------------- the small hooks the menus call
bool more_on(const char *k, bool def) { return on(k, def); }
int more_int(const char *k, int def) { return pint(k, def); }
std::string more_str(const char *k, const char *def) { return pstr(k, def); }
void more_count(const char *k) { bump(k); }
void more_osd(const std::string &text, float level) { osd(text, level); }
float more_ui_volume() { return pint("uiVolume", 60) / 100.f; }  // 60 % at first: the sounds stay soft
float more_music_gain() {
    if (on("muteUnfocused") && !(SDL_GetWindowFlags(app_window()) & SDL_WINDOW_INPUT_FOCUS)) return 0;
    if (on("quietHours")) {
        int h = local_tm(now_s()).tm_hour;
        if (h >= 23 || h < 8) return 0;
    }
    int sleep = pint("sleep", 0);
    if (sleep > 0) {
        static long long armed = 0;
        static int armed_for = 0;
        if (armed_for != sleep) { armed = now_s(); armed_for = sleep; }
        long long left = sleep * 60LL - (now_s() - armed);
        if (left <= 0) return 0;
        if (on("sleepFade", true) && left < 60) return left / 60.f;
    }
    return 1;
}
void more_track_played(const std::string &id) {
    hundred_track_played();
    bump("tracksPlayed");
    set_in("plays", id, Json(pmap("plays", id).num() + 1));
    push_list("trackHistory", Json(id), 100);
}
std::string g_film_path;
void more_film_open(const std::string &path, const std::string &id) {
    g_film_path = path;
    if (!id.empty()) set_in("watched", id, Json((double)now_s()));
    quest_bump("q.film", 1);
    double at = pnum("resume." + std::to_string(hash32(path)), 0);
    if (at > 5 && at < video_duration() - 5) {
        video_seek((float)at);
        toast(L("Продолжение с ", "Resuming at ") + mmss((float)at));
    }
}
void more_film_close() {
    if (g_film_path.empty()) return;
    float at = video_position(), d = video_duration();
    setPF("resume." + std::to_string(hash32(g_film_path)), at > 5 && at < d - 5 ? Json((double)at) : Json());
    g_film_path.clear();
}
void more_quit() {
    if (on("exitSound", true)) sfx_pitch("ui_fe_main_back", 0.8f);
    if (on("exitAnim", true) && !still()) g_exit_t0 = g_time;
    else { pf_save(); SDL_Event e{}; e.type = SDL_EVENT_QUIT; SDL_PushEvent(&e); }
}
std::string more_intercept(int slot) { return pick(intercepts(), (unsigned)slot * 2654435761u); }
std::string more_greeting(long long days_away) {
    std::string hol = on("holidays", true) ? holiday() : "";
    std::string name = ST["profile"]["name"].str().empty() || on("streamer") ? L("агент", "agent") : ST["profile"]["name"].str();
    int md = month_day();
    if (hol == "birthday") return L("С днём рождения, PROTOTYPE!", "Happy birthday, PROTOTYPE!");
    if (md == 101 || md == 1231) return L("С Новым годом, ", "Happy New Year, ") + name;
    if (md == 1031) return L("Жуткого Хэллоуина, ", "A scary Halloween, ") + name;
    if (md == 401) return L("Вирус взломал лаунчер. Шутка.", "The virus hacked the launcher. Kidding.");
    int bd = pint("birthday", 0);
    if (bd && bd == md) return L("С днём рождения, ", "Happy birthday, ") + name + "!";
    if (days_away >= 14) return L("Где ты пропадал ", "Where have you been, ") + name + L("? Лаунчер скучал.", "? The launcher missed you.");
    return "";
}
std::string more_band_left() {
    std::string s;
    if (on("sessionTimer")) s += "  ·  " + upper(hms(now_s() - g_open_at));
    if (!ST["launch"]["busy"].str().empty()) {  // the spinner of the DNA, as text
        static const char *frames[] = {"(  )", "( .)", "(..)", "(.:)", "(::)", "(:.)", "(..)", "(. )"};
        s += "  " + std::string(frames[(int)(g_time * 8) % 8]);
    }
    return s;
}
std::string more_band_name(const std::string &name) {
    if (on("streamer")) return upper(L("Агент", "Agent"));
    std::string title = pstr("title");
    std::string lv = on("showLevel", true) ? "  ·  " + upper(L("Ур. ", "Lv ")) + std::to_string(ImMax(1, pint("level", 1))) : "";
    return (title.empty() ? name : name + "  ·  " + upper(title)) + lv;
}
void more_profile(Content &c) {
    c.items.push_back(head(L("Досье", "File")));
    std::vector<std::pair<Json, std::string>> titles = {{Json(""), L("Без титула", "No title")}};
    for (auto &f : feats())
        if (feat_done(f)) titles.push_back({Json(feat_name(f)), feat_name(f)});
    c.items.push_back(prow("title", L("Титул", "Title"), L("Титулы дают достижения лаунчера (Лаборатория › Достижения). Виден рядом с именем.", "Titles come from the launcher's achievements (Laboratory › Achievements). It shows by the name."),
                           Json(pstr("title")), titles, [](Json v) { setPF("title", v); }));
    c.items.push_back(prow("faction", L("Сторона", "Side"), L("За кого вы в этой войне.", "Whose side you are on in this war."), Json(pstr("faction", "blacklight")),
                           {{Json("blacklight"), "Blacklight"}, {Json("blackwatch"), "Blackwatch"}, {Json("gentek"), "Gentek"}, {Json("civilian"), L("Мирный житель", "Civilian")}},
                           [](Json v) { setPF("faction", v); }));
    std::vector<std::pair<Json, std::string>> days = {{Json(0), L("Не указан", "Not set")}};
    static const char *mon_ru[] = {"янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"};
    static const char *mon_en[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    for (int m = 1; m <= 12; ++m)
        for (int d = 1; d <= 31; ++d)
            if (!(m == 2 && d > 29) && !((m == 4 || m == 6 || m == 9 || m == 11) && d == 31)) days.push_back({Json(m * 100 + d), std::to_string(d) + " " + (ru() ? mon_ru[m - 1] : mon_en[m - 1])});
    c.items.push_back(prow("birthday", L("День рождения", "Birthday"), L("В этот день лаунчер поздравит вас.", "On this day the launcher greets you."), Json(pint("birthday", 0)), days,
                           [](Json v) { setPF("birthday", v); }));
    float hrs = total_played() / 3600.f;
    std::string status = hrs < 2 ? L("Наблюдение", "Under watch") : hrs < 10 ? L("Угроза", "Threat") : hrs < 40 ? L("Высшая угроза", "Top threat") : L("Ликвидировать любой ценой", "Eliminate at any cost");
    Item st = info(L("Статус в досье", "File status"), upper(status), ORANGE);
    st.help = L("Так Blackwatch оценивает вас по времени в игре.", "How Blackwatch rates you by the time played.");
    c.items.push_back(st);
    Item cn = info(L("Кодовое имя", "Codename"), codename(hash32(ST["profile"]["name"].str())), ORANGE);
    cn.help = L("Выдаётся по имени игрока.", "Given by the player's name.");
    c.items.push_back(cn);
}
