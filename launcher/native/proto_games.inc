// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: the command palette, the console, the mini-games, the
// Laboratory screen and the hooks the menus call (included by proto.cpp after proto_more.inc).

// ---------------------------------------------------------------- a line typed for something (the journal, notes, the pet's name)
Typing g_typing;
std::string g_text_title, g_text_hint;
std::function<void(const std::string &)> g_text_done;
void ask_text(const std::string &title, const std::string &hint, const std::string &start, std::function<void(const std::string &)> done) {
    g_typing.text = start;
    g_text_title = title, g_text_hint = hint;
    g_text_done = std::move(done);
    modal(M_TEXT);
}
void text_modal() {
    g_typing.feed(140);
    ImRect r = modal_box(X(0.5f), Y(0.26f), upper(g_text_title));
    float h = U * 0.026f, pad = U * 0.03f;
    gpara(U * 0.019f, r.Min.x + pad, r.Min.y + pad * 1.9f, r.GetWidth() - pad * 2, HELP, g_text_hint);
    ImRect box(ImVec2(r.Min.x + pad, r.Max.y - pad * 2.6f), ImVec2(r.Max.x - pad, r.Max.y - pad * 1.2f));
    DL->AddRectFilled(box.Min, box.Max, col(rgba(0, 0, 0), 0.6f));
    DL->AddRect(box.Min, box.Max, col(RED_LINE));
    float tx = box.Min.x + h * 0.4f, ty = box.Min.y + (box.GetHeight() - h * 1.2f) / 2;
    DL->PushClipRect(box.Min, box.Max, true);
    float w = gtext(h, tx, ty, CREAM, g_typing.text);
    if (fmodf(g_time, 0.9f) < 0.5f) DL->AddRectFilled(ImVec2(tx + w + 2, ty + h * 0.15f), ImVec2(tx + w + 2 + ImMax(1.f, h * 0.07f), ty + h * 1.1f), col(CREAM));
    DL->PopClipRect();
    if (g_typing.escape) { s_back(); modal(M_NONE); return; }
    if (g_typing.enter) {
        s_ok();
        auto done = g_text_done;
        std::string text = g_typing.text;
        modal(M_NONE);
        if (done) done(text);
    }
}

// An information window of our own (the session report, the system...): title, lines, Esc / Enter closes.
std::string g_info_title, g_info_body;
void show_info(const std::string &title, const std::string &body) {
    g_info_title = title, g_info_body = body;
    modal(M_INFO);
}
void info_modal() {
    ImRect r = modal_box(X(0.52f), Y(0.62f), upper(g_info_title));
    float pad = U * 0.03f;
    DL->PushClipRect(r.Min, r.Max, true);
    gpara(U * 0.021f, r.Min.x + pad, r.Min.y + pad * 2.2f, r.GetWidth() - pad * 2, BODY_TEXT, g_info_body, 1.45f);
    DL->PopClipRect();
    std::string hint = upper(L("Enter / Esc — закрыть   ·   Ctrl+C — копировать", "Enter / Esc — close   ·   Ctrl+C — copy"));
    gtext(U * 0.016f, r.Min.x + pad, r.Max.y - pad * 1.1f, RED_DIM, hint);
    if (ImGui::GetIO().KeyCtrl && rk(ImGuiKey_C)) { ImGui::SetClipboardText(g_info_body.c_str()); toast(L("Скопировано", "Copied"), "ok"); }
    if (rk(ImGuiKey_Escape) || rk(ImGuiKey_Enter) || rk(ImGuiKey_GamepadFaceRight) || rk(ImGuiKey_GamepadFaceDown) || ImGui::IsMouseClicked(1)) { s_back(); modal(M_NONE); }
}

// ---------------------------------------------------------------- where things are: going to a screen, a section, a row
void go_row(const std::string &screen, const std::string &cat, const std::string &row_id) {
    Screen sc = screen_of(screen);
    for (size_t i = 0; i < sc.cats.size(); ++i)
        if (sc.cats[i].first == cat) g_cat[screen] = (int)i;
    if (!row_id.empty()) {
        Content c = build(screen, cat);
        for (size_t i = 0; i < c.items.size(); ++i)
            if (c.items[i].id == row_id) g_row[screen + ":" + cat] = (int)i;
    }
    g_screen.clear();
    enter(screen);
}
void random_section() {
    auto all = screens();
    const Screen &s = all[(size_t)(rand() % all.size())];
    go_row(s.id, s.cats.empty() ? "" : s.cats[(size_t)(rand() % s.cats.size())].first, "");
}
void surprise() {
    size_t nf = films_count();
    if (nf && rand() % 2) {
        std::vector<std::pair<std::string, std::string>> all;  // (section, row id)
        for (size_t i = 0; i < LORE["woi"].size(); ++i)
            if (!LORE["woi"][i]["video"].str().empty()) {
                char id[24];
                snprintf(id, sizeof id, "woi-%03d", LORE["woi"][i]["id"].integer());
                all.push_back({"woi", id});
            }
        if (!all.empty()) {
            auto &p = all[(size_t)(rand() % all.size())];
            go_row("archive", p.first, p.second);
            Content c = build("archive", p.first);
            for (auto &it : c.items)
                if (it.id == p.second && it.run) it.run();
            return;
        }
    }
    random_track();
    toast(L("Случайный трек", "A random track"));
}

// ---------------------------------------------------------------- the command palette (Ctrl+K) and the search (Ctrl+F)
struct Cmd { std::string label, where; std::function<void()> run; };
Typing g_pal;
int g_pal_sel = 0;
std::vector<Cmd> g_cmds;
bool g_pal_search = false;
void palette_build() {
    g_cmds.clear();
    auto add = [](const std::string &label, const std::string &where, std::function<void()> run) { g_cmds.push_back({upper(label), upper(where), std::move(run)}); };
    std::string go = L("Раздел", "Section");
    for (auto &s : screens())
        for (auto &c : s.cats) {
            std::string sid = s.id, cid = c.first;
            add(s.title + " › " + c.second, go, [sid, cid] { go_row(sid, cid, ""); });
        }
    std::string cmd = L("Команда", "Command");
    add(L("Играть", "Play"), cmd, [] { g_glitch_t0 = g_time; play(); });
    add(L("Главное меню", "Main menu"), cmd, [] { g_screen.clear(); enter("main"); });
    add(L("Случайный раздел", "Random section"), cmd, [] { random_section(); });
    add(L("Удиви меня", "Surprise me"), cmd, [] { surprise(); });
    add(L("Случайный трек", "Random track"), cmd, [] { random_track(); });
    add(L("Снимок окна", "Picture of the window"), cmd, [] { g_shot_wanted = true; });
    add(L("Звук: вкл/выкл", "Sound on/off"), cmd, [] { g_muted = !g_muted; });
    add(L("Полный экран", "Full screen"), cmd, [] { bool fs = V("launcher_fullscreen").is_null() || V("launcher_fullscreen").truthy(); setV("launcher_fullscreen", Json(!fs)); });
    add(L("Следующая тема", "Next theme"), cmd, [] {
        static const char *th[] = {"red", "blue", "green", "amber", "violet", "cyan", "mono", "thermal"};
        std::string cur = pstr("theme", "red");
        int i = 0;
        for (int k = 0; k < 8; ++k)
            if (cur == th[k]) i = k;
        setPF("theme", Json(th[(i + 1) % 8]));
    });
    add(L("Консоль", "Console"), cmd, [] { modal(M_CONSOLE); });
    add(L("Паутина Цепи событий", "The Web of Intrigue as a web"), cmd, [] { web_open(); });
    add(L("Кинотеатр: все ролики подряд", "Cinema: every film in a row"), cmd, [] { cinema_start("all"); });
    add(L("Визуализатор музыки", "Music visualiser"), cmd, [] { vis_open(); });
    add(L("Скрыть интерфейс (H)", "Hide the interface (H)"), cmd, [] { setPF("hideUi", Json(true)); });
    add(L("Клавиши", "Keys"), cmd, [] { proto_help(); });
    for (const char *g : {"snake", "mines", "memory", "reaction", "2048", "hack", "life", "guess"}) {
        std::string id = g;
        add(L("Игра: ", "Game: ") + id, L("Аркада", "Arcade"), [id] { void game_start(const std::string &); game_start(id); });
    }
    // The content: the archive, the tracks, the trophies.
    std::string arch = L("Архив", "Archive");
    for (size_t i = 0; i < LORE["woi"].size(); ++i) {
        char id[24];
        snprintf(id, sizeof id, "woi-%03d", LORE["woi"][i]["id"].integer());
        std::string rid = id;
        add(LORE["woi"][i]["name"].str(), arch + " · " + L("Цепь событий", "Web of Intrigue"), [rid] { go_row("archive", "woi", rid); });
    }
    for (size_t i = 0; i < LORE["powers"].size(); ++i) {
        std::string rid = "power-" + LORE["powers"][i]["id"].str();
        add(LORE["powers"][i]["name"].str(), arch + " · " + L("Способности", "Abilities"), [rid] { go_row("archive", "powers", rid); });
    }
    for (size_t i = 0; i < LORE["bestiary"].size(); ++i) {
        std::string rid = "beast-" + LORE["bestiary"][i]["id"].str();
        add(ru() ? LORE["bestiary"][i]["name"].str() : LORE["bestiary"][i]["nameEn"].str(), arch + " · " + L("Бестиарий", "Bestiary"), [rid] { go_row("archive", "bestiary", rid); });
    }
    for (size_t i = 0; i < LORE["tracks"].size(); ++i) {
        std::string id = LORE["tracks"][i]["id"].str();
        add(track_title(&LORE["tracks"][i]), L("Музыка", "Music"), [id] { play_track(id); });
    }
    const Json &tr = trophy_set()["trophies"];
    for (size_t i = 0; i < tr.size(); ++i) {
        std::string name = ru() && !tr[i]["nameRu"].str().empty() ? tr[i]["nameRu"].str() : tr[i]["name"].str();
        if (!name.empty() && !tr[i]["hidden"].truthy()) add(name, L("Трофей", "Trophy"), [] { go_row("trophies", "all", ""); });
    }
    // The settings' rows by their names.
    for (auto &s : screens())
        if (s.id == "settings")
            for (auto &c : s.cats) {
                if (c.first == "keys") continue;
                Content ct = build("settings", c.first);
                for (auto &it : ct.items)
                    if (it.kind != Item::HEAD && !it.id.empty()) {
                        std::string cid = c.first, rid = it.id;
                        add(it.label, L("Настройка · ", "Setting · ") + c.second, [cid, rid] { go_row("settings", cid, rid); });
                    }
            }
}
void palette_open(bool search) {
    g_pal.text.clear();
    g_pal_sel = 0;
    g_pal_search = search;
    palette_build();
    modal(M_PALETTE);
    bump("paletteUses");
    quest_bump("q.palette", 1);
}
void palette_modal() {
    g_pal.feed(60);
    std::string q = lower8(g_pal.text);
    std::vector<int> shown;
    for (size_t i = 0; i < g_cmds.size() && shown.size() < 200; ++i) {
        if (g_pal_search && g_cmds[i].where.rfind(upper(L("Команда", "Command")), 0) == 0) continue;
        if (q.empty() || lower8(g_cmds[i].label).find(q) != std::string::npos || lower8(g_cmds[i].where).find(q) != std::string::npos) shown.push_back((int)i);
    }
    int n = (int)shown.size();
    if (rk(ImGuiKey_DownArrow, true) || rk(ImGuiKey_GamepadDpadDown, true)) g_pal_sel = ImMin(g_pal_sel + 1, n - 1);
    if (rk(ImGuiKey_UpArrow, true) || rk(ImGuiKey_GamepadDpadUp, true)) g_pal_sel = ImMax(g_pal_sel - 1, 0);
    g_pal_sel = ImClamp(g_pal_sel, 0, ImMax(0, n - 1));
    ImRect r = modal_box(X(0.56f), Y(0.7f), upper(g_pal_search ? L("Поиск", "Search") : L("Команды", "Commands")));
    float pad = U * 0.025f, h = U * 0.024f, row = h * 1.55f;
    ImRect box(ImVec2(r.Min.x + pad, r.Min.y + pad * 2.3f), ImVec2(r.Max.x - pad, r.Min.y + pad * 2.3f + h * 1.6f));
    DL->AddRectFilled(box.Min, box.Max, col(rgba(0, 0, 0), 0.6f));
    DL->AddRect(box.Min, box.Max, col(RED_LINE));
    float w = gtext(h, box.Min.x + h * 0.4f, box.Min.y + h * 0.2f, g_pal.text.empty() ? RED_DIM : CREAM,
                    g_pal.text.empty() ? upper(L("Что найти: раздел, команду, цель, трек, настройку…", "Find: a section, a command, a target, a track, a setting…")) : g_pal.text);
    if (!g_pal.text.empty() && fmodf(g_time, 0.9f) < 0.5f) DL->AddRectFilled(ImVec2(box.Min.x + h * 0.4f + w + 2, box.Min.y + h * 0.3f), ImVec2(box.Min.x + h * 0.45f + w + 3, box.Min.y + h * 1.3f), col(CREAM));
    float top = box.Max.y + pad * 0.6f, bottom = r.Max.y - pad * 1.6f;
    int visible = (int)((bottom - top) / row), first = ImClamp(g_pal_sel - visible / 2, 0, ImMax(0, n - visible));
    for (int k = first; k < n && k < first + visible; ++k) {
        float y = top + (k - first) * row;
        const Cmd &c = g_cmds[(size_t)shown[(size_t)k]];
        ImRect rr(ImVec2(r.Min.x + pad * 0.5f, y), ImVec2(r.Max.x - pad * 0.5f, y + row * 0.95f));
        if (ImGui::IsMouseHoveringRect(rr.Min, rr.Max) && mouse_moved()) g_pal_sel = k;
        bool sel = k == g_pal_sel;
        if (sel) DL->AddRectFilled(rr.Min, rr.Max, col(BAR));
        float ww = tw(h * 0.7f, c.where);
        gtext(h, rr.Min.x + pad * 0.5f, y + (row - h * 1.2f) / 2, sel ? CREAM : ORANGE, c.label, false, rr.GetWidth() - ww - pad * 2);
        gtext(h * 0.7f, rr.Max.x - ww - pad * 0.5f, y + (row - h * 0.84f) / 2, sel ? ORANGE : RED_DIM, c.where);
        if (ImGui::IsMouseHoveringRect(rr.Min, rr.Max) && ImGui::IsMouseClicked(0)) { g_pal_sel = k; g_pal.enter = true; }
    }
    if (!n) gtext(h, r.Min.x + pad, top, RED_DIM, upper(L("Ничего не найдено", "Nothing found")));
    gtext(U * 0.015f, r.Min.x + pad, r.Max.y - pad * 1.1f, RED_DIM, upper(std::to_string(n) + L(" найдено · ↑↓ выбор · Enter — открыть · Esc — закрыть", " found · ↑↓ choose · Enter — open · Esc — close")));
    if (g_pal.escape || ImGui::IsMouseClicked(1)) { s_back(); modal(M_NONE); return; }
    if ((g_pal.enter || rk(ImGuiKey_GamepadFaceDown)) && n) {
        s_ok();
        auto run = g_cmds[(size_t)shown[(size_t)g_pal_sel]].run;
        modal(M_NONE);
        run();
    }
}

// ---------------------------------------------------------------- the console (~)
Typing g_con;
std::vector<std::string> g_con_lines, g_con_hist;
int g_con_hist_at = -1;
void con(const std::string &s) {
    g_con_lines.push_back(s);
    if (g_con_lines.size() > 300) g_con_lines.erase(g_con_lines.begin());
}
std::string sysinfo();
void console_run(const std::string &line) {
    con("> " + line);
    if (line.empty()) return;
    g_con_hist.push_back(line);
    g_con_hist_at = -1;
    bump("consoleUses");
    std::string cmd = line, arg;
    size_t sp = line.find(' ');
    if (sp != std::string::npos) cmd = line.substr(0, sp), arg = line.substr(sp + 1);
    cmd = lower8(cmd);
    if (cmd == "help" || cmd == "?") {
        con(L("help, version, paths, clear, fps, time, uptime, sysinfo", "help, version, paths, clear, fps, time, uptime, sysinfo"));
        con(L("theme <имя>, goto <раздел>, play, mute, shot, stats, feats", "theme <name>, goto <section>, play, mute, shot, stats, feats"));
        con(L("pet <имя>, game <имя>, codename, ball <вопрос>, roll, echo <текст>, disco, flip, quit", "pet <name>, game <name>, codename, ball <question>, roll, echo <text>, disco, flip, quit"));
        con(L("calc <выражение>, date, whoami, xp, quests, themes, timer <мин> [текст], web, cinema, vis, fortune, coin, dice, rain, matrix", "calc <expression>, date, whoami, xp, quests, themes, timer <min> [text], web, cinema, vis, fortune, coin, dice, rain, matrix"));
    }
    else if (cmd == "version") con("PROJECT ZEUS " + ST["version"].str() + (ST["beta"].integer() ? " b" + std::to_string(ST["beta"].integer()) : "") + ", SDL " +
                                   std::to_string(SDL_MAJOR_VERSION) + "." + std::to_string(SDL_MINOR_VERSION) + ", Dear ImGui " + IMGUI_VERSION);
    else if (cmd == "paths") {
        con("game: " + ST["gameDir"].str());
        con("art: " + ST["artDir"].str());
        con("prefs: " + pf_path());
        const char *base = SDL_GetBasePath();
        con(std::string("base: ") + (base ? base : "?"));
    } else if (cmd == "clear" || cmd == "cls") g_con_lines.clear();
    else if (cmd == "fps") { setPF("fps", Json(!on("fps"))); con(on("fps") ? "fps on" : "fps off"); }
    else if (cmd == "theme") { setPF("theme", Json(arg.empty() ? "red" : lower8(arg))); con("theme " + pstr("theme")); }
    else if (cmd == "goto") {
        for (auto &s : screens())
            if (s.id == lower8(arg) || lower8(s.title) == lower8(arg)) { go_row(s.id, s.cats.empty() ? "" : s.cats[0].first, ""); modal(M_NONE); return; }
        con(L("нет такого раздела", "no such section"));
    } else if (cmd == "play") { modal(M_NONE); play(); }
    else if (cmd == "mute") { g_muted = !g_muted; con(g_muted ? "muted" : "sound on"); }
    else if (cmd == "shot") { g_shot_wanted = true; con("ok"); }
    else if (cmd == "stats") {
        con(L("открытий лаунчера: ", "launcher opens: ") + std::to_string(pint("opens")));
        con(L("в лаунчере: ", "in the launcher: ") + hms((long long)pnum("launcherSecs")));
        con(L("сессий игры: ", "game sessions: ") + std::to_string(PF("sessions").size()));
        con(L("серия дней: ", "day streak: ") + std::to_string(streak(false)) + " / " + std::to_string(streak(true)));
    } else if (cmd == "feats") {
        for (auto &f : feats()) con((feat_done(f) ? "[x] " : "[ ] ") + (f.hidden && !feat_done(f) ? std::string("???") : feat_name(f)));
    } else if (cmd == "sysinfo") {
        std::string s = sysinfo();
        size_t a = 0;
        while (a < s.size()) {
            size_t b = s.find('\n', a);
            con(s.substr(a, b == std::string::npos ? std::string::npos : b - a));
            if (b == std::string::npos) break;
            a = b + 1;
        }
    } else if (cmd == "time") con(clock_text(now_s()));
    else if (cmd == "uptime") con(hms(now_s() - g_open_at));
    else if (cmd == "pet") { setPF("petName", Json(arg)); con(arg.empty() ? "pet name reset" : "pet: " + arg); }
    else if (cmd == "game") { modal(M_NONE); void game_start(const std::string &); game_start(lower8(arg)); }
    else if (cmd == "codename") con(codename((unsigned)rand()));
    else if (cmd == "ball" || cmd == "8ball") con(pick(answers(), (unsigned)rand()));
    else if (cmd == "roll") con(std::to_string(1 + rand() % 6));
    else if (cmd == "echo") con(arg);
    else if (cmd == "disco") { g_disco_until = g_time + 20; secret("disco"); con("♪"); }
    else if (cmd == "flip") { g_flip_until = g_time + 15; secret("flip"); con("!dlrow olleh"); }
    else if (cmd == "quit" || cmd == "exit") { modal(M_NONE); g_exit_t0 = g_time; }
    else if (cmd == "mercer" || cmd == "blacklight") { secret("console_word"); con(L("Доступ запрещён. Попытка записана.", "Access denied. The attempt is logged.")); }
    else if (hundred_console(cmd, arg)) {
    } else con(L("неизвестная команда: ", "unknown command: ") + cmd + L(" (help — список)", " (help — the list)"));
}
void console_modal() {
    g_con.feed(160);
    if (!g_con_hist.empty()) {
        if (rk(ImGuiKey_UpArrow, true)) { g_con_hist_at = g_con_hist_at < 0 ? (int)g_con_hist.size() - 1 : ImMax(0, g_con_hist_at - 1); g_con.text = g_con_hist[(size_t)g_con_hist_at]; }
        if (rk(ImGuiKey_DownArrow, true) && g_con_hist_at >= 0) {
            g_con_hist_at++;
            if (g_con_hist_at >= (int)g_con_hist.size()) { g_con_hist_at = -1; g_con.text.clear(); }
            else g_con.text = g_con_hist[(size_t)g_con_hist_at];
        }
    }
    float a = ease_out(ImClamp((g_time - g_modal_t0) / 0.15f, 0.f, 1.f));
    float bottom = Y(0.5f) * a;
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, bottom), col(rgba(4, 0, 1), 0.94f));
    DL->AddLine(ImVec2(0, bottom), ImVec2(W_, bottom), col(RED), ImMax(1.f, H_ / 500));
    float h = U * 0.018f, x = X(0.02f), y = bottom - h * 2.6f;
    text(MONO, h / S, x, y, col(CREAM), "> " + g_con.text + (fmodf(g_time, 0.9f) < 0.5f ? "_" : ""));
    for (int i = (int)g_con_lines.size() - 1; i >= 0 && y > 0; --i) {
        y -= h * 1.35f;
        text(MONO, h / S, x, y, col(g_con_lines[(size_t)i].rfind("> ", 0) == 0 ? ORANGE : QUIET), g_con_lines[(size_t)i]);
    }
    if (g_con.escape || rk(ImGuiKey_GraveAccent)) { modal(M_NONE); return; }
    if (g_con.enter) {
        std::string line = g_con.text;
        g_con.text.clear();
        console_run(line);
    }
}

// ---------------------------------------------------------------- the mini-games
std::string g_game;
struct Snake { std::vector<ImVec2> body; int dx = 1, dy = 0, ndx = 1, ndy = 0; ImVec2 food; float step = 0; int score = 0; bool over = false; } g_snake;
struct Mines { int w = 12, h = 9, n = 16, cx = 0, cy = 0; std::vector<int> mine, open, flag; bool over = false, won = false, first = true; } g_mines;
struct Memory { std::vector<int> card, state; int a = -1, b = -1, cursor = 0, moves = 0; float flip_t = 0; bool won = false; } g_mem;
struct Reaction { int state = 0; float at = 0, go = 0; float result = 0; } g_react;  // 0 wait to start, 1 waiting, 2 go, 3 result, 4 too early
struct Merge { int c[4][4] = {}; int score = 0; bool over = false; } g_2048;
struct Hack { std::vector<std::string> words; std::string answer; int tries = 4, sel = 0; std::vector<std::string> log; bool over = false, won = false; } g_hack;
struct Life { int w = 48, h = 28; std::vector<int> c; bool run = false; float t = 0; int gens = 0, best = 0; } g_life;
struct Guess { std::vector<std::string> opts; std::string answer; int sel = 0, streak = 0; int state = 0; float t = 0; } g_guess;

void best_score(const char *game, double v, bool lower_is_better = false) {
    std::string k = std::string("best.") + game;
    double cur = pnum(k, 0);
    if (cur == 0 || (lower_is_better ? v < cur : v > cur)) {
        setPF(k, Json(v));
        if (cur != 0) toast(L("Новый рекорд!", "A new record!"), "ok");
    }
}
void snake_reset() {
    g_snake = Snake();
    for (int i = 0; i < 4; ++i) g_snake.body.push_back(ImVec2((float)(8 - i), 8));
    g_snake.food = ImVec2(16, 8);
}
void mines_reset() { g_mines = Mines(); g_mines.mine.assign(12 * 9, 0); g_mines.open.assign(12 * 9, 0); g_mines.flag.assign(12 * 9, 0); }
void memory_reset() {
    g_mem = Memory();
    for (int i = 0; i < 8; ++i) g_mem.card.push_back(i), g_mem.card.push_back(i);
    for (int i = 15; i > 0; --i) std::swap(g_mem.card[(size_t)i], g_mem.card[(size_t)(rand() % (i + 1))]);
    g_mem.state.assign(16, 0);
}
void merge_add() {
    std::vector<std::pair<int, int>> free_;
    for (int y = 0; y < 4; ++y)
        for (int x = 0; x < 4; ++x)
            if (!g_2048.c[y][x]) free_.push_back({x, y});
    if (free_.empty()) return;
    auto p = free_[(size_t)(rand() % free_.size())];
    g_2048.c[p.second][p.first] = rand() % 10 ? 2 : 4;
}
void merge_reset() { g_2048 = Merge(); merge_add(); merge_add(); }
void hack_reset() {
    static const char *pool[] = {"VIRUS", "BLADE", "SWARM", "HIVES", "TANKS", "ARMOR", "CLAWS", "GHOST", "HUNTS", "LABEL", "MOTHS", "STRIKE", "SPIKE",
                                 "TOXIN", "QUEEN", "LEASH", "HAVEN", "CORES", "SCARS", "BLAST", "RADAR", "PROBE", "TRACE", "NIGHT", "FLESH", "SKULL"};
    g_hack = Hack();
    std::vector<std::string> all;
    for (auto p : pool)
        if (strlen(p) == 5) all.push_back(p);
    for (int i = (int)all.size() - 1; i > 0; --i) std::swap(all[(size_t)i], all[(size_t)(rand() % (i + 1))]);
    all.resize(10);
    g_hack.words = all;
    g_hack.answer = all[(size_t)(rand() % all.size())];
}
void life_reset(bool random) {
    g_life.c.assign((size_t)(g_life.w * g_life.h), 0);
    g_life.gens = 0, g_life.run = false;
    if (random)
        for (auto &v : g_life.c) v = rand() % 6 == 0;
}
void guess_next() {
    const Json &list = LORE["tracks"];
    g_guess.opts.clear();
    if (list.size() < 4) { g_guess.state = 9; return; }
    std::set<size_t> pickd;
    while (pickd.size() < 4) pickd.insert((size_t)(rand() % list.size()));
    for (size_t i : pickd) g_guess.opts.push_back(list[i]["id"].str());
    g_guess.answer = g_guess.opts[(size_t)(rand() % 4)];
    g_guess.sel = 0;
    g_guess.state = 1;
    g_guess.t = g_time;
    g_player_id.clear();
    play_track(g_guess.answer);
}
void game_start(const std::string &g) {
    static const std::set<std::string> known = {"snake", "mines", "memory", "reaction", "2048", "hack", "life", "guess"};
    if (!known.count(g)) { toast(L("Нет такой игры", "No such game"), "bad"); return; }
    g_game = g;
    if (g == "snake") snake_reset();
    if (g == "mines") mines_reset();
    if (g == "memory") memory_reset();
    if (g == "reaction") g_react = Reaction();
    if (g == "2048") merge_reset();
    if (g == "hack") hack_reset();
    if (g == "life") life_reset(false);
    if (g == "guess") { g_guess = Guess(); guess_next(); }
    bump("gamesPlayed");
    modal(M_GAME);
}
bool g_up() { return rk(ImGuiKey_UpArrow, true) || rk(ImGuiKey_W, true) || rk(ImGuiKey_GamepadDpadUp, true); }
bool g_down() { return rk(ImGuiKey_DownArrow, true) || rk(ImGuiKey_S, true) || rk(ImGuiKey_GamepadDpadDown, true); }
bool g_left() { return rk(ImGuiKey_LeftArrow, true) || rk(ImGuiKey_A, true) || rk(ImGuiKey_GamepadDpadLeft, true); }
bool g_right() { return rk(ImGuiKey_RightArrow, true) || rk(ImGuiKey_D, true) || rk(ImGuiKey_GamepadDpadRight, true); }
bool g_ok() { return rk(ImGuiKey_Enter) || rk(ImGuiKey_Space) || rk(ImGuiKey_GamepadFaceDown); }

void game_snake(ImRect a) {
    Snake &s = g_snake;
    const int GW = 28, GH = 18;
    float cell = ImMin(a.GetWidth() / GW, (a.GetHeight() - U * 0.05f) / GH);
    ImVec2 o(a.GetCenter().x - cell * GW / 2, a.Min.y);
    DL->AddRect(o, ImVec2(o.x + cell * GW, o.y + cell * GH), col(RED_LINE));
    if (g_up() && s.dy == 0) s.ndx = 0, s.ndy = -1;
    if (g_down() && s.dy == 0) s.ndx = 0, s.ndy = 1;
    if (g_left() && s.dx == 0) s.ndx = -1, s.ndy = 0;
    if (g_right() && s.dx == 0) s.ndx = 1, s.ndy = 0;
    if (!s.over) {
        s.step += g_dt;
        float every = ImMax(0.05f, 0.14f - s.score * 0.003f);
        while (s.step > every) {
            s.step -= every;
            s.dx = s.ndx, s.dy = s.ndy;
            ImVec2 hd(s.body[0].x + s.dx, s.body[0].y + s.dy);
            bool hit = hd.x < 0 || hd.y < 0 || hd.x >= GW || hd.y >= GH;
            for (auto &b : s.body) hit |= b.x == hd.x && b.y == hd.y;
            if (hit) { s.over = true; s_back(); best_score("snake", s.score); break; }
            s.body.insert(s.body.begin(), hd);
            if (hd.x == s.food.x && hd.y == s.food.y) {
                ++s.score;
                sfx_pitch("ui_fe_ht_nav", 1.0f + s.score * 0.02f);
                for (int tries = 0; tries < 200; ++tries) {
                    ImVec2 f((float)(rand() % GW), (float)(rand() % GH));
                    bool on_body = false;
                    for (auto &b : s.body) on_body |= b.x == f.x && b.y == f.y;
                    if (!on_body) { s.food = f; break; }
                }
            } else s.body.pop_back();
        }
    } else if (g_ok()) snake_reset();
    DL->AddCircleFilled(ImVec2(o.x + (s.food.x + 0.5f) * cell, o.y + (s.food.y + 0.5f) * cell), cell * (0.3f + 0.08f * sinf(g_time * 8)), col(CREAM));
    for (size_t i = 0; i < s.body.size(); ++i) {
        float k = 1 - i / (float)(s.body.size() + 4);
        ImVec2 p(o.x + (s.body[i].x + 0.5f) * cell, o.y + (s.body[i].y + 0.5f) * cell);
        DL->AddCircleFilled(p, cell * (0.42f * k + 0.1f), col(i ? RED : ORANGE, 0.5f + 0.5f * k));
        if (i + 1 < s.body.size())
            DL->AddLine(p, ImVec2(o.x + (s.body[i + 1].x + 0.5f) * cell, o.y + (s.body[i + 1].y + 0.5f) * cell), col(RED, 0.8f * k), cell * 0.4f * k + 1);
    }
    float h = U * 0.022f;
    gtext(h, a.Min.x, a.Max.y - h * 1.3f, ORANGE, upper(L("Биомасса: ", "Biomass: ")) + std::to_string(s.score) + "   " + upper(L("Рекорд: ", "Best: ")) + std::to_string(pint("best.snake")));
    if (s.over) gtext(h * 1.4f, a.GetCenter().x - tw(h * 1.4f, upper(L("Щупальце оборвано · Enter", "The tendril is cut · Enter"))) / 2, a.GetCenter().y, CREAM, upper(L("Щупальце оборвано · Enter", "The tendril is cut · Enter")), true);
}

int mines_around(int x, int y) {
    int n = 0;
    for (int dy = -1; dy <= 1; ++dy)
        for (int dx = -1; dx <= 1; ++dx) {
            int xx = x + dx, yy = y + dy;
            if ((dx || dy) && xx >= 0 && yy >= 0 && xx < g_mines.w && yy < g_mines.h) n += g_mines.mine[(size_t)(yy * g_mines.w + xx)];
        }
    return n;
}
void mines_open(int x, int y) {
    Mines &m = g_mines;
    if (x < 0 || y < 0 || x >= m.w || y >= m.h) return;
    size_t i = (size_t)(y * m.w + x);
    if (m.open[i] || m.flag[i]) return;
    if (m.first) {  // the first cell is never a mine
        m.first = false;
        int placed = 0;
        while (placed < m.n) {
            int xx = rand() % m.w, yy = rand() % m.h;
            if (abs(xx - x) <= 1 && abs(yy - y) <= 1) continue;
            if (!m.mine[(size_t)(yy * m.w + xx)]) m.mine[(size_t)(yy * m.w + xx)] = 1, ++placed;
        }
    }
    m.open[i] = 1;
    if (m.mine[i]) { m.over = true; s_back(); return; }
    if (!mines_around(x, y))
        for (int dy = -1; dy <= 1; ++dy)
            for (int dx = -1; dx <= 1; ++dx)
                if (dx || dy) mines_open(x + dx, y + dy);
}
void game_mines(ImRect a) {
    Mines &m = g_mines;
    float cell = ImMin(a.GetWidth() / m.w, (a.GetHeight() - U * 0.03f) / m.h);
    ImVec2 o(a.GetCenter().x - cell * m.w / 2, a.Min.y);
    if (!m.over && !m.won) {
        if (g_up()) m.cy = (m.cy + m.h - 1) % m.h;
        if (g_down()) m.cy = (m.cy + 1) % m.h;
        if (g_left()) m.cx = (m.cx + m.w - 1) % m.w;
        if (g_right()) m.cx = (m.cx + 1) % m.w;
        ImVec2 mp = ImGui::GetIO().MousePos;
        int mx = (int)floorf((mp.x - o.x) / cell), my = (int)floorf((mp.y - o.y) / cell);
        bool in = mx >= 0 && my >= 0 && mx < m.w && my < m.h;
        if (in && mouse_moved()) m.cx = mx, m.cy = my;
        if (rk(ImGuiKey_Enter) || rk(ImGuiKey_GamepadFaceDown) || (in && ImGui::IsMouseClicked(0))) { mines_open(m.cx, m.cy); s_row(); }
        if (rk(ImGuiKey_F) || rk(ImGuiKey_Space) || rk(ImGuiKey_GamepadFaceUp) || (in && ImGui::IsMouseClicked(1))) {
            size_t i = (size_t)(m.cy * m.w + m.cx);
            if (!m.open[i]) m.flag[i] = !m.flag[i], s_value();
        }
        int closed = 0;
        for (size_t i = 0; i < m.open.size(); ++i) closed += !m.open[i];
        if (!m.first && closed == m.n && !m.over) { m.won = true; bump("won.mines"); sfx("ui_fe_main_select"); }
    } else if (g_ok()) mines_reset();
    for (int y = 0; y < m.h; ++y)
        for (int x = 0; x < m.w; ++x) {
            size_t i = (size_t)(y * m.w + x);
            ImVec2 p0(o.x + x * cell + 1, o.y + y * cell + 1), p1(o.x + (x + 1) * cell - 1, o.y + (y + 1) * cell - 1);
            bool show = m.open[i] || (m.over && m.mine[i]);
            DL->AddRectFilled(p0, p1, col(show ? rgba(20, 2, 4) : rgba(70, 4, 8)));
            if (x == m.cx && y == m.cy && !m.over && !m.won) DL->AddRect(p0, p1, col(CREAM), 0, 2);
            float h = cell * 0.6f;
            if (show && m.mine[i]) DL->AddCircleFilled(ImVec2((p0.x + p1.x) / 2, (p0.y + p1.y) / 2), cell * 0.25f, col(RED));
            else if (show) {
                int n = mines_around(x, y);
                if (n) gtext(h, (p0.x + p1.x) / 2 - tw(h, std::to_string(n)) / 2, (p0.y + p1.y) / 2 - h * 0.6f, n == 1 ? ORANGE : n == 2 ? MARKER : RED, std::to_string(n));
            } else if (m.flag[i]) DL->AddTriangleFilled(ImVec2(p0.x + cell * 0.3f, p0.y + cell * 0.2f), ImVec2(p0.x + cell * 0.75f, p0.y + cell * 0.38f), ImVec2(p0.x + cell * 0.3f, p0.y + cell * 0.56f), col(ORANGE));
        }
    float h = U * 0.022f;
    std::string st = m.won ? L("Квартал очищен · Enter", "Block cleared · Enter") : m.over ? L("Заражение · Enter", "Infected · Enter")
                                                                                       : L("Enter — открыть, F / ПКМ — флажок", "Enter — open, F / right click — flag");
    gtext(h, a.Min.x, a.Max.y - h * 0.5f, m.won ? CREAM : m.over ? RED : ORANGE, upper(st));
}

void game_memory(ImRect a) {
    Memory &m = g_mem;
    float gap = U * 0.012f, cw = (a.GetWidth() - gap * 3) / 4, ch = (a.GetHeight() - U * 0.04f - gap * 3) / 4;
    cw = ImMin(cw, ch * 1.6f);
    float ox = a.GetCenter().x - (cw * 4 + gap * 3) / 2;
    if (m.a >= 0 && m.b >= 0 && g_time - m.flip_t > 0.8f) {
        if (m.card[(size_t)m.a] == m.card[(size_t)m.b]) m.state[(size_t)m.a] = m.state[(size_t)m.b] = 2, sfx("ui_fe_ht_select");
        else m.state[(size_t)m.a] = m.state[(size_t)m.b] = 0;
        m.a = m.b = -1;
        bool all = true;
        for (int s : m.state) all &= s == 2;
        if (all && !m.won) { m.won = true; bump("won.memory"); best_score("memory", m.moves, true); }
    }
    if (g_left()) m.cursor = (m.cursor + 15) % 16;
    if (g_right()) m.cursor = (m.cursor + 1) % 16;
    if (g_up()) m.cursor = (m.cursor + 12) % 16;
    if (g_down()) m.cursor = (m.cursor + 4) % 16;
    int pickc = -1;
    const Json &art = ST["art"]["p1"];
    for (int i = 0; i < 16; ++i) {
        float x = ox + (i % 4) * (cw + gap), y = a.Min.y + (i / 4) * (ch + gap);
        ImRect r(ImVec2(x, y), ImVec2(x + cw, y + ch));
        if (ImGui::IsMouseHoveringRect(r.Min, r.Max)) { if (mouse_moved()) m.cursor = i; if (ImGui::IsMouseClicked(0)) pickc = i; }
        bool face = m.state[(size_t)i] > 0;
        if (face) {
            int v = m.card[(size_t)i];
            Picture *p = art.size() > (size_t)v ? picture(art_picture("p1", art[(size_t)(v * 3 % art.size())].str())) : nullptr;
            if (p) draw_picture(p, r, m.state[(size_t)i] == 2 ? 0.f : 0.6f, 1, 1);
            else {
                DL->AddRectFilled(r.Min, r.Max, col(rgba(40, 4, 6)));
                std::string s = std::string(1, (char)('A' + v));
                gtext(ch * 0.5f, r.GetCenter().x - tw(ch * 0.5f, s) / 2, r.GetCenter().y - ch * 0.3f, ORANGE, s);
            }
        } else {
            DL->AddRectFilled(r.Min, r.Max, col(rgba(60, 2, 6)));
            hatch(r, cw * 0.12f, RED_FAINT);
        }
        DL->AddRect(r.Min, r.Max, col(i == m.cursor ? CREAM : RED_LINE), 0, i == m.cursor ? 2.f : 1.f);
    }
    if (g_ok()) pickc = m.cursor;
    if (m.won && g_ok()) { memory_reset(); return; }
    if (pickc >= 0 && !m.won && m.state[(size_t)pickc] == 0 && (m.a < 0 || m.b < 0)) {
        m.state[(size_t)pickc] = 1;
        s_row();
        if (m.a < 0) m.a = pickc;
        else { m.b = pickc; m.flip_t = g_time; ++m.moves; }
    }
    float h = U * 0.022f;
    gtext(h, a.Min.x, a.Max.y - h, m.won ? CREAM : ORANGE, upper(m.won ? L("Все пары собраны · Enter", "All pairs matched · Enter") : L("Ходов: ", "Moves: ") + std::to_string(m.moves)));
}

void game_reaction(ImRect a) {
    Reaction &r = g_react;
    bool press = g_ok() || ImGui::IsMouseClicked(0);
    ImVec4 bg = rgba(20, 2, 4);
    std::string s;
    if (r.state == 0) { s = L("Нажмите, чтобы начать", "Press to start"); if (press) { r.state = 1; r.at = g_time; r.go = g_time + 1.5f + (rand() % 2500) / 1000.f; } }
    else if (r.state == 1) {
        s = L("Ждите красного…", "Wait for red…");
        bg = rgba(30, 10, 2);
        if (press) r.state = 4;
        else if (g_time >= r.go) r.state = 2;
    } else if (r.state == 2) {
        s = L("ЖМИ!", "NOW!");
        bg = rgba(200, 10, 20);
        if (press) { r.result = (g_time - r.go) * 1000; r.state = 3; best_score("reaction", r.result, true); }
    } else if (r.state == 3) { s = std::to_string((int)r.result) + L(" мс · ещё раз — Enter", " ms · again — Enter"); if (press) r.state = 0; }
    else { s = L("Рано! Ещё раз — Enter", "Too early! Again — Enter"); if (press) r.state = 0; }
    DL->AddRectFilled(a.Min, a.Max, col(bg));
    float h = U * 0.05f;
    gtext(h, a.GetCenter().x - tw(h, upper(s)) / 2, a.GetCenter().y - h * 0.6f, CREAM, upper(s), true);
    if (pnum("best.reaction") > 0) {
        std::string b = upper(L("Лучшее: ", "Best: ")) + std::to_string((int)pnum("best.reaction")) + L(" мс", " ms");
        gtext(U * 0.022f, a.Min.x + U * 0.02f, a.Max.y - U * 0.04f, ORANGE, b);
    }
}

bool merge_move(int dx, int dy) {
    bool moved = false;
    for (int pass = 0; pass < 4; ++pass) {
        int merged[4][4] = {};
        for (int i = 0; i < 4; ++i)
            for (int j = 0; j < 4; ++j) {
                int x = dx > 0 ? 3 - j : j, y = dy > 0 ? 3 - i : i;
                if (dx) y = i, x = dx > 0 ? 3 - j : j;
                else x = i, y = dy > 0 ? 3 - j : j;
                if (!g_2048.c[y][x]) continue;
                int nx = x + dx, ny = y + dy;
                if (nx < 0 || ny < 0 || nx > 3 || ny > 3) continue;
                if (!g_2048.c[ny][nx]) { g_2048.c[ny][nx] = g_2048.c[y][x]; g_2048.c[y][x] = 0; merged[ny][nx] = merged[y][x]; merged[y][x] = 0; moved = true; }
                else if (g_2048.c[ny][nx] == g_2048.c[y][x] && !merged[ny][nx] && !merged[y][x]) {
                    g_2048.c[ny][nx] *= 2;
                    g_2048.score += g_2048.c[ny][nx];
                    g_2048.c[y][x] = 0;
                    merged[ny][nx] = 1;
                    moved = true;
                }
            }
    }
    return moved;
}
void game_2048(ImRect a) {
    Merge &m = g_2048;
    if (!m.over) {
        bool mv = false;
        if (g_left()) mv = merge_move(-1, 0);
        else if (g_right()) mv = merge_move(1, 0);
        else if (g_up()) mv = merge_move(0, -1);
        else if (g_down()) mv = merge_move(0, 1);
        if (mv) {
            merge_add();
            s_row();
            int top = 0;
            for (auto &row : m.c)
                for (int v : row) top = ImMax(top, v);
            best_score("2048", top);
            bool can = false;
            for (int y = 0; y < 4; ++y)
                for (int x = 0; x < 4; ++x)
                    can |= !m.c[y][x] || (x < 3 && m.c[y][x] == m.c[y][x + 1]) || (y < 3 && m.c[y][x] == m.c[y + 1][x]);
            m.over = !can;
        }
    } else if (g_ok()) merge_reset();
    static const char *stage_ru[] = {"", "клетка", "вирус", "заражённый", "мутант", "охотник", "лидер", "улей", "гидра", "Mother", "Blacklight", "Зевс"};
    static const char *stage_en[] = {"", "cell", "virus", "infected", "mutant", "hunter", "leader", "hive", "hydra", "Mother", "Blacklight", "Zeus"};
    float s = ImMin(a.GetWidth(), a.GetHeight() - U * 0.04f), cell = s / 4;
    ImVec2 o(a.GetCenter().x - s / 2, a.Min.y);
    for (int y = 0; y < 4; ++y)
        for (int x = 0; x < 4; ++x) {
            int v = m.c[y][x], lv = 0;
            for (int k = v; k > 1; k >>= 1) ++lv;
            ImVec2 p0(o.x + x * cell + 3, o.y + y * cell + 3), p1(o.x + (x + 1) * cell - 3, o.y + (y + 1) * cell - 3);
            DL->AddRectFilled(p0, p1, col(v ? mix(rgba(80, 4, 8), rgba(255, 150, 54), ImMin(lv / 11.f, 1.f)) : rgba(20, 2, 4)), cell * 0.06f);
            if (v) {
                std::string n = std::to_string(v), st = upper(ru() ? stage_ru[ImMin(lv, 11)] : stage_en[ImMin(lv, 11)]);
                float h = cell * (n.size() > 3 ? 0.24f : 0.32f);
                gtext(h, (p0.x + p1.x) / 2 - tw(h, n) / 2, (p0.y + p1.y) / 2 - h * 0.85f, CREAM, n, true);
                gtext(cell * 0.11f, (p0.x + p1.x) / 2 - tw(cell * 0.11f, st) / 2, (p0.y + p1.y) / 2 + h * 0.35f, CREAM, st);
            }
        }
    float h = U * 0.022f;
    gtext(h, a.Min.x, a.Max.y - h, m.over ? RED : ORANGE, upper(m.over ? L("Ходов нет · Enter", "No moves · Enter") : L("Очки: ", "Score: ") + std::to_string(m.score)));
}

void game_hack(ImRect a) {
    Hack &k = g_hack;
    int n = (int)k.words.size();
    if (!k.over) {
        if (g_up()) k.sel = (k.sel + n - 1) % n;
        if (g_down()) k.sel = (k.sel + 1) % n;
    }
    float h = U * 0.026f, row = h * 1.5f;
    gtext(U * 0.02f, a.Min.x, a.Min.y, QUIET, upper(L("Терминал Gentek · пароль из 5 букв · попыток: ", "Gentek terminal · a 5-letter password · tries: ") + std::to_string(k.tries)));
    int pickw = -1;
    for (int i = 0; i < n; ++i) {
        float y = a.Min.y + U * 0.05f + i * row;
        ImRect r(ImVec2(a.Min.x, y), ImVec2(a.Min.x + X(0.15f), y + row));
        if (ImGui::IsMouseHoveringRect(r.Min, r.Max)) { if (mouse_moved()) k.sel = i; if (ImGui::IsMouseClicked(0)) pickw = i; }
        if (i == k.sel) DL->AddRectFilled(r.Min, r.Max, col(BAR));
        text(MONO, h / S, a.Min.x + h * 0.3f, y + row * 0.1f, col(i == k.sel ? CREAM : ORANGE), "0x" + std::to_string(4096 + i * 12 + (int)(hash32(k.words[(size_t)i]) % 9)) + "  " + k.words[(size_t)i]);
    }
    for (size_t i = 0; i < k.log.size(); ++i) text(MONO, h * 0.8f / S, a.Min.x + X(0.2f), a.Min.y + U * 0.05f + i * h * 1.3f, col(QUIET), k.log[i]);
    if (!k.over && g_ok()) pickw = k.sel;
    if (pickw >= 0 && !k.over) {
        const std::string &w = k.words[(size_t)pickw];
        int like = 0;
        for (size_t c = 0; c < 5; ++c) like += w[c] == k.answer[c];
        k.log.push_back("> " + w + "  " + L("совпадений: ", "likeness: ") + std::to_string(like));
        if (w == k.answer) { k.over = k.won = true; bump("won.hack"); sfx("ui_fe_main_select"); k.log.push_back(L("> ДОСТУП РАЗРЕШЁН", "> ACCESS GRANTED")); }
        else if (--k.tries <= 0) { k.over = true; s_back(); k.log.push_back(L("> ТЕРМИНАЛ ЗАБЛОКИРОВАН", "> TERMINAL LOCKED")); k.log.push_back("> " + k.answer); }
        else s_row();
    } else if (k.over && g_ok()) hack_reset();
}

void game_life(ImRect a) {
    Life &l = g_life;
    float cell = ImMin(a.GetWidth() / l.w, (a.GetHeight() - U * 0.04f) / l.h);
    ImVec2 o(a.GetCenter().x - cell * l.w / 2, a.Min.y);
    ImVec2 mp = ImGui::GetIO().MousePos;
    int mx = (int)floorf((mp.x - o.x) / cell), my = (int)floorf((mp.y - o.y) / cell);
    if (mx >= 0 && my >= 0 && mx < l.w && my < l.h && ImGui::IsMouseDown(0)) l.c[(size_t)(my * l.w + mx)] = 1;
    if (rk(ImGuiKey_Space) || rk(ImGuiKey_Enter) || rk(ImGuiKey_GamepadFaceDown)) l.run = !l.run;
    if (rk(ImGuiKey_R) || rk(ImGuiKey_GamepadFaceUp)) life_reset(true);
    if (rk(ImGuiKey_C)) life_reset(false);
    if (l.run && (l.t += g_dt) > 0.08f) {
        l.t = 0;
        std::vector<int> nx(l.c.size());
        for (int y = 0; y < l.h; ++y)
            for (int x = 0; x < l.w; ++x) {
                int n = 0;
                for (int dy = -1; dy <= 1; ++dy)
                    for (int dx = -1; dx <= 1; ++dx)
                        if (dx || dy) n += l.c[(size_t)(((y + dy + l.h) % l.h) * l.w + (x + dx + l.w) % l.w)];
                int c = l.c[(size_t)(y * l.w + x)];
                nx[(size_t)(y * l.w + x)] = (c && (n == 2 || n == 3)) || (!c && n == 3);
            }
        l.c.swap(nx);
        ++l.gens;
    }
    int alive = 0;
    for (int v : l.c) alive += v;
    int pct = (int)(alive * 100 / l.c.size());
    if (l.gens > 0) best_score("life", pct);
    DL->AddRect(o, ImVec2(o.x + cell * l.w, o.y + cell * l.h), col(RED_LINE));
    for (int y = 0; y < l.h; ++y)
        for (int x = 0; x < l.w; ++x)
            if (l.c[(size_t)(y * l.w + x)]) DL->AddRectFilled(ImVec2(o.x + x * cell + 1, o.y + y * cell + 1), ImVec2(o.x + (x + 1) * cell - 1, o.y + (y + 1) * cell - 1), col(RED));
    float h = U * 0.02f;
    gtext(h, a.Min.x, a.Max.y - h, ORANGE, upper(L("Заражено ", "Infected ")) + std::to_string(pct) + "%  ·  " + upper(L("поколение ", "generation ")) + std::to_string(l.gens) + "  ·  " +
                                                 upper(L("мышь — заразить, пробел — пуск, R — случайно, C — очистить", "mouse — infect, space — run, R — random, C — clear")));
}

void game_guess(ImRect a) {
    Guess &g = g_guess;
    float h = U * 0.026f;
    if (g.state == 9) { gtext(h, a.Min.x, a.Min.y, ORANGE, upper(L("Нужно хотя бы 4 трека: выберите папку игры.", "At least 4 tracks needed: choose the game folder."))); return; }
    if (g.state == 1) {
        std::string s = !g_player_wait.empty() ? L("Достаю трек из файлов игры…", "Getting the track from the game files…") : L("Что играет?", "What is playing?");
        gtext(h, a.Min.x, a.Min.y, CREAM, upper(s), true);
        if (g_up()) g.sel = (g.sel + 3) % 4;
        if (g_down()) g.sel = (g.sel + 1) % 4;
        int pickt = -1;
        for (int i = 0; i < 4; ++i) {
            float y = a.Min.y + U * 0.07f + i * h * 2;
            ImRect r(ImVec2(a.Min.x, y), ImVec2(a.Max.x, y + h * 1.7f));
            if (ImGui::IsMouseHoveringRect(r.Min, r.Max)) { if (mouse_moved()) g.sel = i; if (ImGui::IsMouseClicked(0)) pickt = i; }
            if (i == g.sel) DL->AddRectFilled(r.Min, r.Max, col(BAR));
            gtext(h, r.Min.x + h * 0.4f, y + h * 0.2f, i == g.sel ? CREAM : ORANGE, track_title(track_info(g.opts[(size_t)i])), false, r.GetWidth() - h);
        }
        if (g_ok()) pickt = g.sel;
        if (pickt >= 0) {
            bool right = g.opts[(size_t)pickt] == g.answer;
            g.streak = right ? g.streak + 1 : 0;
            if (right) best_score("guess", g.streak);
            g.state = right ? 2 : 3;
            g.t = g_time;
            right ? sfx("ui_fe_main_select") : s_back();
        }
    } else {
        bool right = g.state == 2;
        std::string s = right ? L("Верно!", "Right!") : L("Нет. Это было: ", "No. It was: ") + track_title(track_info(g.answer));
        gtext(h * 1.2f, a.Min.x, a.Min.y, right ? CREAM : RED, upper(s), true, a.GetWidth());
        gtext(h, a.Min.x, a.Min.y + h * 2.5f, ORANGE, upper(L("Серия: ", "Streak: ")) + std::to_string(g.streak) + "   " + upper(L("Рекорд: ", "Best: ")) + std::to_string(pint("best.guess")));
        gtext(h * 0.8f, a.Min.x, a.Min.y + h * 4.5f, QUIET, upper(L("Enter — дальше", "Enter — next")));
        if (g_ok() || g_time - g.t > 4) guess_next();
    }
}

void game_modal() {
    static const std::map<std::string, std::pair<const char *, const char *>> names = {
        {"snake", {"Щупальце", "Tendril"}}, {"mines", {"Карантин", "Quarantine"}}, {"memory", {"Память", "Memory"}}, {"reaction", {"Рефлексы", "Reflexes"}},
        {"2048", {"Мутация", "Mutation"}}, {"hack", {"Взлом Gentek", "Gentek Hack"}}, {"life", {"Заражение", "Outbreak"}}, {"guess", {"Угадай трек", "Name That Track"}}};
    auto it = names.find(g_game);
    std::string title = it == names.end() ? g_game : (ru() ? it->second.first : it->second.second);
    ImRect r = modal_box(X(0.62f), Y(0.76f), upper(title));
    float pad = U * 0.035f;
    ImRect a(ImVec2(r.Min.x + pad, r.Min.y + pad * 2.2f), ImVec2(r.Max.x - pad, r.Max.y - pad * 1.6f));
    if (g_game == "snake") game_snake(a);
    else if (g_game == "mines") game_mines(a);
    else if (g_game == "memory") game_memory(a);
    else if (g_game == "reaction") game_reaction(a);
    else if (g_game == "2048") game_2048(a);
    else if (g_game == "hack") game_hack(a);
    else if (g_game == "life") game_life(a);
    else if (g_game == "guess") game_guess(a);
    gtext(U * 0.015f, r.Min.x + pad, r.Max.y - pad * 0.9f, RED_DIM, upper(L("Esc — выйти", "Esc — quit")));
    if (rk(ImGuiKey_Escape) || rk(ImGuiKey_GamepadFaceRight)) {
        s_back();
        if (g_game == "guess") { g_player_id.clear(); g_player.ended = true; g_user_stop = true; }
        modal(M_NONE);
    }
}

// ---------------------------------------------------------------- the credits
void credits_modal() {
    static const std::vector<std::pair<const char *, const char *>> lines = {
        {"[PROJECT ZEUS]", "[PROJECT ZEUS]"}, {"", ""}, {"ПОРТ PROTOTYPE НА ПК", "THE PROTOTYPE PC PORT"}, {"petrishevgeorgii-debug", "petrishevgeorgii-debug"}, {"", ""},
        {"ЛАУНЧЕР", "THE LAUNCHER"}, {"SDL3 · Dear ImGui · FFmpeg · FreeType", "SDL3 · Dear ImGui · FFmpeg · FreeType"}, {"Шрифт Tektur (OFL)", "The Tektur font (OFL)"}, {"", ""},
        {"ИГРА", "THE GAME"}, {"Radical Entertainment · Activision, 2009", "Radical Entertainment · Activision, 2009"},
        {"Всё из игры берётся из ваших файлов: порт их не содержит.", "Everything of the game comes from your files: the port holds none of it."}, {"", ""},
        {"СПАСИБО", "THANKS"}, {"Всем, кто тестировал тестовые сборки", "Everyone who tried the test builds"}, {"и другу с английским дампом", "and the friend with the English dump"}, {"", ""},
        {"Конец связи.", "End of transmission."}};
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(1, 0, 1), 0.96f));
    float age = g_time - g_modal_t0;
    bool hold = rk(ImGuiKey_Space, true) || ImGui::IsKeyDown(ImGuiKey_Space) || ImGui::IsMouseDown(0);
    static float extra = 0;
    if (age < 0.05f) extra = 0;
    if (hold) extra += g_dt * 4;
    float y = H_ - (age + extra) * U * 0.06f, h = U * 0.03f;
    for (auto &l : lines) {
        std::string s = ru() ? l.first : l.second;
        bool big = s == "[PROTOTYPE]";
        float hh = big ? h * 2 : h;
        if (!s.empty()) gtext(hh, X(0.5f) - tw(hh, upper(s)) / 2, y, big ? CREAM : (s == upper(s) ? RED : ORANGE), upper(s), big);
        y += hh * 1.6f;
    }
    gtext(U * 0.015f, X(0.02f), Y(0.95f), RED_DIM, upper(L("Пробел — быстрее · Esc — выйти", "Space — faster · Esc — leave")));
    if (y < 0) {
        bump("creditsDone");
        if (age + extra > 1) { secret("credits"); toast(L("Секретная сцена: Алекс ещё вернётся.", "A secret scene: Alex will be back."), "ok"); }
        modal(M_NONE);
    }
    if (rk(ImGuiKey_Escape) || rk(ImGuiKey_GamepadFaceRight)) { s_back(); modal(M_NONE); }
}

// ---------------------------------------------------------------- the system, the reports
std::string sysinfo() {
    std::string s;
    s += std::string("OS: ") + SDL_GetPlatform() + "\n";
    s += "CPU: " + std::to_string(SDL_GetNumLogicalCPUCores()) + L(" потоков", " threads") + ", " + L("кэш ", "cache line ") + std::to_string(SDL_GetCPUCacheLineSize()) + " B\n";
    s += "RAM: " + std::to_string(SDL_GetSystemRAM()) + " MB\n";
    const char *rn = g_renderer ? SDL_GetRendererName(g_renderer) : nullptr;
    s += std::string(L("Отрисовка: ", "Renderer: ")) + (rn ? rn : "?") + "\n";
    if (const SDL_DisplayMode *m = SDL_GetCurrentDisplayMode(SDL_GetDisplayForWindow(app_window())))
        s += L("Экран: ", "Display: ") + std::to_string(m->w) + "×" + std::to_string(m->h) + " @ " + std::to_string((int)roundf(m->refresh_rate)) + " Hz\n";
    s += L("Окно: ", "Window: ") + std::to_string((int)W_) + "×" + std::to_string((int)H_) + "\n";
    s += "SDL " + std::to_string(SDL_MAJOR_VERSION) + "." + std::to_string(SDL_MINOR_VERSION) + "." + std::to_string(SDL_MICRO_VERSION) + " · Dear ImGui " + IMGUI_VERSION + "\n";
    s += L("Порт: ", "Port: ") + ST["version"].str() + (ST["beta"].integer() ? " b" + std::to_string(ST["beta"].integer()) : "") + "\n";
    s += L("Папка игры: ", "Game folder: ") + (on("streamer") ? std::string("***") : ST["gameDir"].str()) + "\n";
    const Json &pad = ST["pad"];
    s += L("Геймпад: ", "Gamepad: ") + (pad.is_null() ? L("нет", "none") : pad["name"].str()) + "\n";
    s += L("Лаунчер открыт: ", "Launcher open: ") + hms(now_s() - g_open_at);
    return s;
}
long long played_today() { long long t = now_s(); struct tm v = local_tm(t); v.tm_hour = v.tm_min = v.tm_sec = 0; return game_secs_between((long long)mktime(&v), t + 1); }
long long played_week(int ago) {
    long long t = now_s();
    struct tm v = local_tm(t);
    int wd = (v.tm_wday + 6) % 7;
    v.tm_hour = v.tm_min = v.tm_sec = 0;
    long long monday = (long long)mktime(&v) - wd * 86400LL - ago * 7 * 86400LL;
    return game_secs_between(monday, monday + 7 * 86400LL);
}
long long played_month(int ago) {
    struct tm v = local_tm(now_s());
    v.tm_mday = 1, v.tm_hour = v.tm_min = v.tm_sec = 0;
    v.tm_mon -= ago;
    long long a = (long long)mktime(&v);
    v.tm_mon += 1;
    return game_secs_between(a, (long long)mktime(&v));
}
std::string session_report() {
    long long s = now_s() - g_open_at;
    std::string r = L("ОТЧЁТ BLACKWATCH № ", "BLACKWATCH REPORT No. ") + std::to_string(1000 + hash32(std::to_string(g_open_at)) % 9000) + "\n\n";
    r += L("Объект: ", "Subject: ") + (ST["profile"]["name"].str().empty() ? L("не опознан", "unidentified") : ST["profile"]["name"].str()) + "\n";
    r += L("Кодовое имя: ", "Codename: ") + codename(hash32(ST["profile"]["name"].str())) + "\n";
    r += L("Наблюдение ведётся: ", "Under watch for: ") + hms(s) + "\n";
    r += L("Игра сегодня: ", "Played today: ") + hms(played_today()) + "\n";
    r += L("Серия дней: ", "Day streak: ") + std::to_string(streak(false)) + "\n";
    r += L("Достижений лаунчера: ", "Launcher achievements: ") + std::to_string(feats_done()) + " / " + std::to_string(feats().size()) + "\n";
    r += L("Прочитано записей: ", "Entries read: ") + std::to_string(map_size("read")) + "\n";
    r += L("Просмотрено роликов: ", "Films watched: ") + std::to_string(map_size("watched")) + "\n";
    int chaos = (int)ImMin(100.0, pnum("dontPress") * 0.5 + pnum("mutes") * 2 + pnum("settingsChanged") * 0.5 + pnum("gamesPlayed") * 3);
    r += L("Уровень хаоса: ", "Chaos level: ") + std::to_string(chaos) + "%\n\n";
    r += L("Вывод: ", "Conclusion: ") + (chaos > 60 ? L("крайне опасен. Не приближаться.", "extremely dangerous. Do not approach.")
                                                    : chaos > 25 ? L("подозрителен. Продолжать наблюдение.", "suspicious. Keep watching.") : L("вероятно, безобиден. Пока.", "probably harmless. For now."));
    return r;
}
std::string documents_dir() {
    const char *d = SDL_GetUserFolder(SDL_FOLDER_DOCUMENTS);
    std::string dir = std::string(d ? d : "") + "PROTOTYPE";
    SDL_CreateDirectory(dir.c_str());
    return dir + sep();
}
void export_stats(bool csv) {
    std::string out;
    if (csv) {
        out = "start,end,game,seconds\n";
        const Json &l = PF("sessions");
        for (size_t i = 0; i < l.size(); ++i)
            out += clock_text((long long)l[i][0].num()) + "," + clock_text((long long)l[i][1].num()) + "," + l[i][2].str() + "," + std::to_string((long long)(l[i][1].num() - l[i][0].num())) + "\n";
    } else out = g_pf.dump();
    std::string path = documents_dir() + (csv ? "launcher_sessions.csv" : "launcher_stats.json");
    bool ok = SDL_SaveFile(path.c_str(), out.data(), out.size());
    toast(ok ? L("Сохранено: ", "Saved: ") + path : L("Не удалось сохранить", "Could not save"), ok ? "ok" : "bad");
}
std::string g_import_file;
std::mutex g_import_lock;
void SDLCALL import_chosen(void *, const char *const *files, int) {
    if (files && files[0]) {
        std::lock_guard<std::mutex> g(g_import_lock);
        g_import_file = files[0];
    }
}

// ---------------------------------------------------------------- the Laboratory: tools, statistics, achievements, arcade, fun, journal, about
std::string weekday_name(int wd) {
    static const char *r_[] = {"воскресенье", "понедельник", "вторник", "среда", "четверг", "пятница", "суббота"};
    static const char *e_[] = {"Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"};
    return ru() ? r_[wd % 7] : e_[wd % 7];
}
Item ainfo(const std::string &label, const std::string &value) { return info(label, value, ORANGE); }
Content lab_(const std::string &cat);
Content lab(const std::string &cat) {
    Content c = lab_(cat);
    if (cat != "about") hundred_lab(c, cat);
    return c;
}
Content lab_(const std::string &cat) {
    Content c;
    if (cat == "tools") {
        c.items.push_back(action("pal", L("Палитра команд", "Command palette"), "Ctrl+K", [] { palette_open(false); }, L("Найти и открыть что угодно: раздел, команду, цель Цепи событий, трек, настройку.", "Find and open anything: a section, a command, a target, a track, a setting.")));
        c.items.push_back(action("search", L("Поиск", "Search"), "Ctrl+F", [] { palette_open(true); }, L("Поиск по архиву, музыке, трофеям и настройкам.", "Search the archive, the music, the trophies and the settings.")));
        c.items.push_back(action("console", L("Консоль", "Console"), "~", [] { modal(M_CONSOLE); }, L("Команды лаунчера: help покажет все.", "The launcher's commands: help lists them.")));
        c.items.push_back(action("rnd", L("Случайный раздел", "Random section"), "R", [] { random_section(); }, L("Куда-нибудь, наугад.", "Somewhere, at random.")));
        c.items.push_back(action("surprise", L("Удиви меня", "Surprise me"), "Ctrl+R", [] { surprise(); }, L("Случайный ролик Цепи событий или трек.", "A random Web of Intrigue film or track.")));
        c.items.push_back(action("web", L("Паутина Цепи событий", "The Web of Intrigue as a web"), "W", [] { web_open(); }, L("Все цели как паутина: масштаб, сдвиг, ролик по Enter.", "Every target as a web: zoom, pan, a film on Enter.")));
        c.items.push_back(action("cinema", L("Кинотеатр", "Cinema"), L("Все ролики", "Every film"), [] { cinema_start("all"); }, L("Хроника и Цепь событий подряд, одним сеансом.", "The Chronicle and the Web of Intrigue in a row, one sitting.")));
        c.items.push_back(action("vis", L("Визуализатор музыки", "Music visualiser"), "V", [] { vis_open(); }, L("Спектр играющего трека на весь экран.", "The playing track's spectrum, full screen.")));
        c.items.push_back(head(L("Система", "System")));
        c.items.push_back(action("sys", L("О системе", "System information"), t("g.open"), [] { show_info(L("Система", "System"), sysinfo()); }, L("ОС, процессор, память, экран, версии.", "OS, CPU, memory, display, versions.")));
        c.items.push_back(action("syscopy", L("Скопировать сведения", "Copy the information"), L("Копировать", "Copy"), [] { ImGui::SetClipboardText(sysinfo().c_str()); toast(L("Скопировано", "Copied"), "ok"); },
                                 L("Для сообщения об ошибке.", "For a bug report.")));
        c.items.push_back(action("prefsdir", L("Папка настроек лаунчера", "The launcher's settings folder"), t("g.open"), [] {
            char *d = SDL_GetPrefPath("PROTOTYPE", "launcher");
            if (d) { SDL_OpenURL((std::string("file:///") + d).c_str()); SDL_free(d); }
        }));
        c.items.push_back(head(L("Данные", "Data")));
        c.items.push_back(action("expjson", L("Экспорт статистики (JSON)", "Export the statistics (JSON)"), L("В Документы", "To Documents"), [] { export_stats(false); }));
        c.items.push_back(action("expcsv", L("Экспорт сессий (CSV)", "Export the sessions (CSV)"), L("В Документы", "To Documents"), [] { export_stats(true); }));
        c.items.push_back(action("import", L("Импорт настроек лаунчера", "Import launcher settings"), L("Выбрать файл", "Choose a file"), [] {
            static const SDL_DialogFileFilter f[] = {{"JSON", "json"}};
            SDL_ShowOpenFileDialog(import_chosen, nullptr, app_window(), f, 1, nullptr, false);
        }, L("Файл, сохранённый «Экспортом статистики» на этом или другом ПК (например, от друга).", "A file saved by Export on this or another PC (a friend's, say).")));
        c.items.push_back(action("resetlook", L("Вид по умолчанию", "Default looks"), t("g.do"), [] {
            for (const char *k : {"theme", "brightness", "nightMode", "textScale", "titleStyle", "wallMode", "wallDim", "wallEvery", "parallax", "scanlines", "grain", "vignette", "grid",
                                  "sweep", "spores", "tendrils", "trail", "ripple", "heartbeat", "infection", "pet", "events", "holidays"})
                setPF(k, Json());
            toast(L("Оформление сброшено", "The looks are reset"), "ok");
        }));
        c.items.push_back(action("resetstats", L("Сбросить статистику лаунчера", "Reset the launcher's statistics"), t("g.do"), [] {
            ask(L("Сбросить?", "Reset?"), L("Статистика, достижения и рекорды лаунчера удалятся. Настройки останутся.", "The launcher's statistics, achievements and records go. The settings stay."), "", t("g.reset"), [] {
                for (const char *k : {"sessions", "gameDays", "feats", "opens", "launcherSecs", "tracksPlayed", "plays", "watched", "read", "shots", "settingsChanged", "secrets",
                                      "best.snake", "best.reaction", "best.2048", "best.life", "best.guess", "best.memory", "won.mines", "won.hack", "won.memory", "dontPress"})
                    setPF(k, Json());
                toast(L("Статистика сброшена", "The statistics are reset"), "ok");
            });
        }));
    } else if (cat == "stats") {
        c.preview = 4;
        long long first = (long long)pnum("firstOpen");
        c.items.push_back(ainfo(L("Открытий лаунчера", "Launcher opened"), std::to_string(pint("opens"))));
        c.items.push_back(ainfo(L("Время в лаунчере", "Time in the launcher"), hms((long long)pnum("launcherSecs"))));
        c.items.push_back(ainfo(L("Первый запуск", "First start"), first ? clock_text(first) : "—"));
        c.items.push_back(ainfo(L("Открыт без игры", "Opened without playing"), std::to_string(pint("noPlayOpens"))));
        const Json &ss = PF("sessions");
        long long total = 0, shortest = 0, longest = 0;
        int byday[7] = {}, byhour[24] = {};
        for (size_t i = 0; i < ss.size(); ++i) {
            long long a = (long long)ss[i][0].num(), b = (long long)ss[i][1].num(), d = b - a;
            total += d;
            shortest = shortest ? ImMin(shortest, d) : d;
            longest = ImMax(longest, d);
            struct tm v = local_tm(a);
            byday[v.tm_wday] += (int)(d / 60), byhour[v.tm_hour] += (int)(d / 60);
        }
        c.items.push_back(head(L("Игра (с этой версии лаунчера)", "Play (since this launcher)")));
        c.items.push_back(ainfo(L("Сессий", "Sessions"), std::to_string(ss.size())));
        c.items.push_back(ainfo(L("Всего", "In all"), hms(total)));
        c.items.push_back(ainfo(L("Средняя сессия", "Average session"), ss.size() ? hms(total / (long long)ss.size()) : "—"));
        c.items.push_back(ainfo(L("Самая короткая", "Shortest"), ss.size() ? hms(shortest) : "—"));
        c.items.push_back(ainfo(L("Самая длинная", "Longest"), ss.size() ? hms(longest) : "—"));
        c.items.push_back(ainfo(L("Сегодня", "Today"), hms(played_today())));
        long long w0 = played_week(0), w1 = played_week(1);
        c.items.push_back(ainfo(L("Эта неделя", "This week"), hms(w0) + (w1 ? "  (" + std::string(w0 >= w1 ? "+" : "−") + hms(w0 >= w1 ? w0 - w1 : w1 - w0) + ")" : "")));
        c.items.push_back(ainfo(L("Этот месяц", "This month"), hms(played_month(0))));
        c.items.push_back(ainfo(L("Прошлый месяц", "Last month"), hms(played_month(1))));
        if (pint("weeklyGoal")) c.items.push_back(ainfo(L("Цель недели", "Weekly goal"), std::to_string((int)(w0 * 100 / (pint("weeklyGoal") * 3600LL))) + "%"));
        c.items.push_back(ainfo(L("Серия дней сейчас", "Current day streak"), std::to_string(streak(false))));
        c.items.push_back(ainfo(L("Лучшая серия", "Best day streak"), std::to_string(streak(true))));
        int bd = 0, bh = 0;
        for (int i = 0; i < 7; ++i) if (byday[i] > byday[bd]) bd = i;
        for (int i = 0; i < 24; ++i) if (byhour[i] > byhour[bh]) bh = i;
        c.items.push_back(ainfo(L("Любимый день", "Favourite day"), total ? upper(weekday_name(bd)) : "—"));
        c.items.push_back(ainfo(L("Любимое время", "Favourite time"), total ? pad2(bh) + ":00–" + pad2((bh + 1) % 24) + ":00" : "—"));
        c.items.push_back(head(L("Лаунчер", "Launcher")));
        c.items.push_back(ainfo(L("Ролики просмотрены", "Films watched"), std::to_string(map_size("watched")) + " / " + std::to_string(films_count())));
        c.items.push_back(ainfo(L("Треков послушано", "Tracks played"), std::to_string(pint("tracksPlayed"))));
        std::string top;
        double topn = 0;
        if (PF("plays").kind == Json::Object)
            for (auto &kv : PF("plays").o)
                if (kv.second.num() > topn) topn = kv.second.num(), top = kv.first;
        c.items.push_back(ainfo(L("Любимый трек", "Most played"), top.empty() ? "—" : track_title(track_info(top))));
        c.items.push_back(ainfo(L("Записей прочитано", "Entries read"), std::to_string(map_size("read"))));
        c.items.push_back(ainfo(L("Закладок", "Bookmarks"), std::to_string(map_size("bookmarks"))));
        c.items.push_back(ainfo(L("Снимков окна", "Window pictures"), std::to_string(pint("shots"))));
        c.items.push_back(ainfo(L("Настроек изменено", "Settings changed"), std::to_string(pint("settingsChanged"))));
        c.items.push_back(ainfo(L("Достижений", "Achievements"), std::to_string(feats_done()) + " / " + std::to_string(feats().size())));
        c.items.push_back(ainfo(L("Секретов найдено", "Secrets found"), std::to_string(map_size("secrets"))));
        long long release = 1244505600;  // June 9, 2009
        c.items.push_back(head("PROTOTYPE"));
        c.items.push_back(ainfo(L("Дней с выхода игры", "Days since release"), std::to_string((now_s() - release) / 86400)));
        struct tm nv = local_tm(now_s());
        struct tm bv = nv;
        bv.tm_mon = 5, bv.tm_mday = 9, bv.tm_hour = 0, bv.tm_min = bv.tm_sec = 0;
        long long next = (long long)mktime(&bv);
        if (next < now_s()) { bv.tm_year += 1; next = (long long)mktime(&bv); }
        c.items.push_back(ainfo(L("До годовщины", "To the anniversary"), std::to_string((next - now_s()) / 86400 + 1) + L(" дн.", " days")));
    } else if (cat == "feats") {
        c.style = Content::DETAIL;
        for (auto &f : feats()) {
            Item r;
            r.kind = Item::INFO;
            r.id = std::string("feat-") + f.id;
            bool done = feat_done(f);
            bool secret_ = f.hidden && !done;
            r.label = upper(secret_ ? "? ? ?" : feat_name(f));
            int pct = (int)(f.progress() * 100);
            r.value = done ? "✓" : std::to_string(pct) + "%";
            r.tone = done ? CREAM : QUIET;
            r.detail_title = r.label;
            r.detail.push_back(secret_ ? L("Скрытое достижение. Найдите сами.", "A hidden achievement. Find it yourself.") : (ru() ? f.dru : f.den));
            if (done) r.detail.push_back(L("Получено: ", "Unlocked: ") + clock_text((long long)pmap("feats", f.id).num()));
            else if (!secret_) r.detail.push_back(L("Прогресс: ", "Progress: ") + std::to_string(pct) + "%");
            if (done) {
                std::string name = feat_name(f);
                r.run = [name] { setPF("title", Json(name)); toast(L("Титул: ", "Title: ") + upper(name), "ok"); };
                r.run_hint = L("Сделать титулом", "Make it the title");
            }
            c.items.push_back(r);
        }
        c.header = upper(L("Достижения лаунчера: ", "Launcher achievements: ")) + std::to_string(feats_done()) + " / " + std::to_string(feats().size());
    } else if (cat == "arcade") {
        struct G { const char *id, *ru_, *en_, *hru, *hen, *best; };
        static const G games[] = {
            {"snake", "Щупальце", "Tendril", "Змейка из щупальца: собирайте клетки, не врезайтесь.", "A tendril snake: gather cells, don't crash.", "best.snake"},
            {"mines", "Карантин", "Quarantine", "Сапёр: найдите заражённые клетки квартала.", "Minesweeper: find the infected cells of the block.", "won.mines"},
            {"memory", "Память", "Memory", "Найдите пары картинок миссий.", "Match the mission pictures in pairs.", "best.memory"},
            {"reaction", "Рефлексы", "Reflexes", "Жмите, как только экран покраснеет.", "Press as soon as the screen turns red.", "best.reaction"},
            {"2048", "Мутация", "Mutation", "Сливайте одинаковые стадии мутации до Зевса.", "Merge the same mutation stages up to Zeus.", "best.2048"},
            {"hack", "Взлом Gentek", "Gentek Hack", "Угадайте пароль терминала по совпадениям букв.", "Guess the terminal's password by the letters that match.", "won.hack"},
            {"life", "Заражение", "Outbreak", "Клеточный автомат: заразите как можно больше города.", "A cellular automaton: infect as much of the city as you can.", "best.life"},
            {"guess", "Угадай трек", "Name That Track", "Узнайте трек игры по звучанию.", "Name the game's track by its sound.", "best.guess"},
        };
        for (auto &g : games) {
            std::string id = g.id;
            double b = pnum(g.best);
            std::string best = b > 0 ? (id == "reaction" ? std::to_string((int)b) + L(" мс", " ms") : id == "memory" ? std::to_string((int)b) + L(" ходов", " moves")
                                                                                                    : (id == "mines" || id == "hack") ? L("побед: ", "wins: ") + std::to_string((int)b) : std::to_string((int)b))
                                      : "—";
            Item r = action("game-" + id, ru() ? g.ru_ : g.en_, best, [id] { game_start(id); }, ru() ? g.hru : g.hen);
            r.run_hint = L("Играть", "Play");
            c.items.push_back(r);
        }
    } else if (cat == "fun") {
        c.items.push_back(action("ball", L("Спросить Алекса", "Ask Alex"), L("Спросить", "Ask"), [] { show_info(L("Ответ", "The answer"), pick(answers(), (unsigned)rand())); },
                                 L("Задайте вопрос мысленно и нажмите Enter (ответы придуманы лаунчером).", "Think of a question and press Enter (the answers are the launcher's own).")));
        c.items.push_back(action("horo", L("Гороскоп заражённого", "The infected's horoscope"), L("На сегодня", "Today"), [] { show_info(L("Гороскоп", "Horoscope"), horoscope()); }));
        c.items.push_back(action("code", L("Кодовое имя", "Codename"), codename((unsigned)(now_s() / 60)), [] { toast(codename((unsigned)rand())); }, L("Каждую минуту новое; Enter — ещё одно.", "A new one every minute; Enter for another.")));
        c.items.push_back(action("report", L("Отчёт Blackwatch о вас", "Blackwatch's report on you"), t("g.open"), [] { show_info(L("Отчёт", "Report"), session_report()); }));
        {
            const Json &pw = LORE["powers"];
            std::string today = pw.size() ? pw[(size_t)((now_s() / 86400) % pw.size())]["name"].str() : "—";
            c.items.push_back(ainfo(L("Способность дня", "Ability of the day"), upper(today)));
            c.items.back().help = L("Колесо фортуны выбирает каждый день новую: попробуйте играть в основном ею.", "The wheel picks a new one every day: try playing mostly with it.");
        }
        c.items.push_back(action("chal", L("Испытание на сессию", "A challenge for the session"), L("Новое", "New"), [] {
            setPF("challenge", Json(challenge((unsigned)rand())));
        }, pstr("challenge").empty() ? L("Enter — получить испытание.", "Enter — get a challenge.") : pstr("challenge")));
        c.items.push_back(action("dont", L("Не нажимать", "Do not press"), std::to_string(pint("dontPress")), [] {
            bump("dontPress");
            int n = pint("dontPress");
            if (n == 1) toast(L("Ну зачем?", "Why would you?"));
            else if (n % 25 == 0) { g_glitch_t0 = g_time; toast(L("Тревога Blackwatch!", "Blackwatch alert!"), "bad"); }
            else if (!calm()) g_shake_t0 = g_time;
        }, L("Красная кнопка. Не нажимать.", "A red button. Do not press.")));
        c.items.push_back(ptog("piano", L("Режим пианино", "Piano mode"), L("В главном меню клавиши A–L играют звуки интерфейса разной высоты.", "On the main menu the keys A to L play the interface's sounds at different pitches.")));
        c.items.push_back(action("disco", L("Диско", "Disco"), on("photoSafe") ? L("Выключено", "Off") : t("g.do"), [] {
            if (on("photoSafe")) { toast(L("Выключите «Без вспышек», чтобы танцевать.", "Turn off No flashes to dance."), "bad"); return; }
            g_disco_until = g_time + 20;
            random_track();
        }, L("20 секунд мигания и случайный трек. Осторожно: вспышки.", "Twenty seconds of flashing and a random track. Careful: flashes.")));
        c.items.push_back(action("petname", L("Имя питомца", "The pet's name"), pstr("petName").empty() ? L("Без имени", "Nameless") : pstr("petName"), [] {
            ask_text(L("Имя питомца", "The pet's name"), L("Как зовут вашу биомассу?", "What is your biomass called?"), pstr("petName"), [](const std::string &s) { setPF("petName", Json(s)); });
        }));
        c.items.push_back(action("credits", L("Титры лаунчера", "The launcher's credits"), t("g.open"), [] { modal(M_CREDITS); }));
    } else if (cat == "journal") {
        c.style = Content::DETAIL;
        Item add = action("jadd", L("Новая запись", "New entry"), "", [] {
            ask_text(L("Дневник", "Journal"), L("Что сегодня было в игре? (Enter — сохранить)", "What happened in the game today? (Enter — save)"), "", [](const std::string &s) {
                if (s.empty()) return;
                Json e = Json::object();
                e.set("t", Json((double)now_s()));
                e.set("text", Json(s));
                push_list("journal", e, 500);
                quest_bump("q.journal", 1);
            });
        });
        add.detail_title = add.label;
        add.detail.push_back(L("Записи хранятся только на этом ПК. Backspace на записи — удалить.", "The entries stay on this PC. Backspace on an entry deletes it."));
        c.items.push_back(add);
        const Json &j = PF("journal");
        for (int i = (int)j.size() - 1; i >= 0; --i) {
            Item r;
            r.kind = Item::INFO;
            r.id = "j-" + std::to_string(i);
            r.label = upper(clock_text((long long)j[(size_t)i]["t"].num()));
            r.detail_title = r.label;
            r.detail.push_back(j[(size_t)i]["text"].str());
            r.alt = [i] {
                pf_load();
                Json a = g_pf["journal"];
                if (i < (int)a.a.size()) a.a.erase(a.a.begin() + i);
                setPF("journal", a);
            };
            r.alt_hint = L("Удалить", "Delete");
            c.items.push_back(r);
        }
    } else {  // about
        c.style = Content::DETAIL;
        Item a;
        a.kind = Item::INFO;
        a.id = "about";
        a.label = upper(L("О порте", "About the port"));
        a.detail_title = "PROJECT ZEUS · " + upper(L("порт на ПК ", "PC port ")) + ST["version"].str() + (ST["beta"].integer() ? " b" + std::to_string(ST["beta"].integer()) : "");
        a.detail.push_back(L("PROJECT ZEUS — нативный порт PS4-версии PROTOTYPE и PROTOTYPE 2 на ПК. Игра запускается из ваших собственных файлов: порт их не содержит и не меняет.",
                             "PROJECT ZEUS: a native PC port of the PS4 PROTOTYPE and PROTOTYPE 2. The game runs from your own files: the port holds none of them and changes none."));
        a.detail.push_back(L("Лаунчер нарисован по меню самой игры: картинки, звуки, музыка и ролики берутся из ваших файлов.", "The launcher is drawn after the game's own menus: the pictures, sounds, music and films come from your files."));
        a.detail.push_back(L("Ctrl+K — палитра команд, ~ — консоль, F1 — клавиши.", "Ctrl+K — the command palette, ~ — the console, F1 — the keys."));
        a.run = [] { modal(M_CREDITS); };
        a.run_hint = L("Титры", "Credits");
        c.items.push_back(a);
        Item k;
        k.kind = Item::INFO;
        k.id = "hotkeys";
        k.label = upper(L("Горячие клавиши", "Hotkeys"));
        k.detail_title = k.label;
        for (auto s : {L("1–9 — пункты главного меню; первая буква — переход к пункту", "1–9 — the main menu's items; a first letter jumps to an item"),
                       L("Home / End — первый и последний пункт", "Home / End — the first and the last item"),
                       L("Ctrl+K — палитра, Ctrl+F — поиск, ~ — консоль", "Ctrl+K — palette, Ctrl+F — search, ~ — console"),
                       L("H — спрятать интерфейс, R — случайный раздел, Ctrl+R — удиви меня", "H — hide the interface, R — random section, Ctrl+R — surprise me"),
                       L("N / P — следующий трек / пауза музыки, [ ] — перемотка трека", "N / P — next track / pause the music, [ ] — seek the track"),
                       L("F — в закладки (архив) или в любимые (музыка), Ctrl+C — копировать текст записи", "F — bookmark (archive) or star (music), Ctrl+C — copy an entry's text"),
                       L("Удержание Esc — сразу в главное меню; двойной Esc в главном меню — выход", "Hold Esc — straight to the main menu; double Esc on the main menu — quit"),
                       L("F1 — клавиши, F5 — играть, F11 — полный экран, F12 — снимок, M — звук, - и = — громкость", "F1 — keys, F5 — play, F11 — full screen, F12 — picture, M — sound, - and = — volume")})
            k.detail.push_back(s);
        c.items.push_back(k);
        hundred_lab(c, "about");  // after the port's own: the levels, the daily tasks
    }
    return c;
}

// The statistics' picture: twelve weeks of play as a heat map, and this week by day.
float more_preview(const Content &) {
    ImRect r(ImVec2(X(0.335f), Y(0.112f)), ImVec2(X(0.775f), Y(0.34f)));
    float h = U * 0.016f;
    gtext(h, r.Min.x, r.Min.y, RED, upper(L("12 недель игры", "12 weeks of play")));
    long long t = now_s();
    struct tm v = local_tm(t);
    int wd = (v.tm_wday + 6) % 7;
    float cell = ImMin((r.GetWidth() * 0.55f) / 12, (r.GetHeight() - h * 2) / 7) * 0.9f, gap = cell * 0.15f;
    float x0 = r.Min.x, y0 = r.Min.y + h * 1.6f;
    double most = 1;
    const Json &days = PF("gameDays");
    for (int w = 0; w < 12; ++w)
        for (int d = 0; d < 7; ++d) {
            long long at = t - ((11 - w) * 7 + (wd - d)) * 86400LL;
            most = ImMax(most, pmap("gameDays", day_key(at)).num());
        }
    for (int w = 0; w < 12; ++w)
        for (int d = 0; d < 7; ++d) {
            long long at = t - ((11 - w) * 7 + (wd - d)) * 86400LL;
            if (at > t + 1) continue;
            double s = days.kind == Json::Object ? pmap("gameDays", day_key(at)).num() : 0;
            float k = (float)(s / most);
            ImVec2 p0(x0 + w * (cell + gap), y0 + d * (cell + gap));
            DL->AddRectFilled(p0, ImVec2(p0.x + cell, p0.y + cell), col(s > 0 ? mix(rgba(90, 4, 8), rgba(255, 150, 54), k) : CELL_OFF), cell * 0.2f);
        }
    // This week by day.
    float bx = r.Min.x + r.GetWidth() * 0.6f, bw = r.GetWidth() * 0.4f, by = r.Max.y - h * 1.4f, bh = r.GetHeight() - h * 3.5f;
    gtext(h, bx, r.Min.y, RED, upper(L("Эта неделя", "This week")));
    long long monday;
    {
        struct tm m = v;
        m.tm_hour = m.tm_min = m.tm_sec = 0;
        monday = (long long)mktime(&m) - wd * 86400LL;
    }
    double day[7], top = 1800;
    for (int d = 0; d < 7; ++d) day[d] = (double)game_secs_between(monday + d * 86400LL, monday + (d + 1) * 86400LL), top = ImMax(top, day[d]);
    static const char *dn_ru[] = {"ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"}, *dn_en[] = {"MO", "TU", "WE", "TH", "FR", "SA", "SU"};
    for (int d = 0; d < 7; ++d) {
        float cw = bw / 7, x = bx + d * cw, hh = (float)(day[d] / top) * bh;
        DL->AddRectFilled(ImVec2(x + cw * 0.2f, by - hh), ImVec2(x + cw * 0.8f, by), col(d == wd ? ORANGE : CELL));
        gtext(h * 0.8f, x + cw * 0.5f - tw(h * 0.8f, ru() ? dn_ru[d] : dn_en[d]) / 2, by + h * 0.2f, d == wd ? ORANGE : RED_DIM, ru() ? dn_ru[d] : dn_en[d]);
    }
    return r.Max.y + Y(0.03f);
}

// ---------------------------------------------------------------- the hooks the menus call
// Every frame, first: the preferences, the theme, the statistics, the window's ways.
float g_frame_at = 0;
bool g_first_frame = true;
void more_begin() {
    pf_load();
    if (g_first_frame) {
        g_first_frame = false;
        g_open_at = now_s();
        long long last = (long long)pnum("lastOpen");
        if (last && now_s() - last > 30 * 86400LL) setPF("comeback", Json(1));
        if (!pnum("firstOpen")) setPF("firstOpen", Json((double)now_s()));
        hundred_first_frame();
        bump("opens");
        setPF("lastOpen", Json((double)now_s()));
        int h = local_tm(now_s()).tm_hour;
        if (h < 5) setPF("nightOpen", Json(1));
        if (pstr("lastVersion") != ST["version"].str() + "b" + std::to_string(ST["beta"].integer()) && !pstr("lastVersion").empty())
            toast(L("Обновление: ", "Updated: ") + ST["version"].str() + (ST["beta"].integer() ? " b" + std::to_string(ST["beta"].integer()) : "") + L(" — что нового в «Дополнительно».", " — what's new is in Extras."), "ok");
        setPF("lastVersion", Json(ST["version"].str() + "b" + std::to_string(ST["beta"].integer())));
        if (on("remember") && !pstr("lastScreen").empty() && pstr("lastScreen") != "main") {
            std::string s = pstr("lastScreen");
            if (!screen_of(s).cats.empty()) { g_cat[s] = pint("lastCat"); g_screen.clear(); enter(s); }
        }
        if (on("bootSeq", true) && g_screen == "splash") modal(M_BOOT);
        std::string hol = on("holidays", true) ? holiday() : "";
        if (hol == "birthday") toast(L("9 июня: день рождения PROTOTYPE!", "June 9: PROTOTYPE's birthday!"), "ok");
        // A reminder to back up, a week without one.
        const Json &bk = ST["backups"][ST["game"].str()];
        long long newest = 0;
        for (size_t i = 0; i < bk.size(); ++i) newest = ImMax(newest, (long long)bk[i]["time"].num());
        setPF("playedThisRun", Json(false));
        if (ST["saves"][ST["game"].str()].size() && (!newest || now_s() - newest > 7 * 86400LL) && pstr("backupNag") != day_key(now_s()) && (setPF("backupNag", Json(day_key(now_s()))), true))
            toast(L("Резервной копии сохранений не было неделю: Сохранения › Резервные копии.", "No save backup for a week: Saves › Backups."));
    }
    theme_apply();
    // The statistics: a second at a time.
    if (g_time - g_tick_second >= 1) {
        float dt = g_time - g_tick_second;
        g_tick_second = g_time;
        if (dt < 5) bump("launcherSecs", dt);
        if (g_attract) bump("saverSecs", dt);
        hundred_second(dt);
        if (local_tm(now_s()).tm_hour == 4) setPF("owl", Json(1));
        bool running = ST["launch"]["running"].truthy();
        if (running && !g_game_was_running) { g_game_started = now_s(); setPF("playedThisRun", Json(true)); }
        if (!running && g_game_was_running && g_game_started) {
            long long d = now_s() - g_game_started;
            record_session(g_game_started, now_s(), ST["game"].str());
            if (d > pnum("longestSession")) setPF("longestSession", Json((double)d));
            if (pint("breakAfter", 120) && d > pint("breakAfter", 120) * 60LL) show_info(L("Перерыв", "A break"), L("Вы играли ", "You played ") + hms(d) + L(". Самое время размяться и попить воды.", ". Time to stretch and have some water."));
            if (pint("dailyLimit") && played_today() > pint("dailyLimit") * 60LL) toast(L("Дневной лимит игры превышен.", "The daily play limit is passed."), "bad");
            g_game_started = 0;
        }
        g_game_was_running = running;
        feats_check();
        if (g_pf_dirty && g_time - g_pf_at > 4) pf_save();
        // The window.
        static int on_top = -1, opacity = -1;
        int want_top = on("onTop") ? 1 : 0, want_op = pint("opacity", 100);
        if (want_top != on_top) { SDL_SetWindowAlwaysOnTop(app_window(), want_top); on_top = want_top; }
        if (want_op != opacity) { SDL_SetWindowOpacity(app_window(), want_op / 100.f); opacity = want_op; }
    }
}
// Every frame, last: what shows over the menus, the modals, the pacing.
void more_end() {
    bool menu = g_screen == "main" || g_screen == "splash";
    if (!g_attract && g_modal == M_NONE) {
        if (g_screen == "main") {
            hundred_main();
            tendrils();
            events();
            pet();
            infection_readout();
            const auto items = main_items();
            heartbeat(!items.empty() && g_main >= 0 && g_main < (int)items.size() && items[(size_t)g_main].id == "play");
        }
        const Json &ts = trophy_set();
        bool all_trophies = g_screen == "trophies" && ts["total"].integer() > 0 && ts["unlocked"].integer() >= ts["total"].integer();
        if (all_trophies && !calm() && g_sparks.size() < 160 && rand() % 100 < 50)
            g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.05f), (rand() % 100 - 50) * 0.002f * U, (0.03f + (rand() % 100) / 2000.f) * U, 0, 8, U * 0.004f, 2 + rand() % 4});
        sparks_tick(menu || g_screen == "main" || all_trophies);
    }
    screen_fx();
    cursor_fx();
    hud_overlays();
    if (g_modal == M_PALETTE) palette_modal();
    else if (g_modal == M_CONSOLE) console_modal();
    else if (g_modal == M_GAME) game_modal();
    else if (g_modal == M_TEXT) text_modal();
    else if (g_modal == M_CREDITS) credits_modal();
    else if (g_modal == M_INFO) info_modal();
    else if (g_modal == M_WEB) web_modal();
    else if (g_modal == M_VIS) vis_modal();
    else if (g_modal == M_BOOT) boot_modal();
    // Holding Esc (or the back button) a second: straight to the main menu, with a ring filling.
    if (g_modal == M_NONE && g_screen != "main" && g_screen != "splash" && (ImGui::IsKeyDown(ImGuiKey_Escape) || ImGui::IsKeyDown(ImGuiKey_GamepadFaceRight))) {
        g_hold_back += g_dt;
        if (g_hold_back > 0.25f) {
            ImVec2 c(X(0.06f), Y(0.909f) - U * 0.05f);
            float k = ImClamp((g_hold_back - 0.25f) / 0.75f, 0.f, 1.f);
            DL->PathArcTo(c, U * 0.018f, -1.5708f, -1.5708f + 6.2832f * k, 32);
            DL->PathStroke(col(ORANGE), U * 0.004f);
            if (k >= 1) { g_hold_back = -10; s_back(); g_screen.clear(); enter("main"); }
        }
    } else g_hold_back = 0;
    // Imports chosen in the file dialog.
    {
        std::string f;
        {
            std::lock_guard<std::mutex> g(g_import_lock);
            f.swap(g_import_file);
        }
        if (!f.empty()) {
            size_t n = 0;
            if (void *d = SDL_LoadFile(f.c_str(), &n)) {
                Json j = Json::parse(std::string((const char *)d, n));
                SDL_free(d);
                if (j.kind == Json::Object) {
                    for (auto &kv : j.o) g_pf.set(kv.first, kv.second);
                    g_pf_dirty = true;
                    toast(L("Настройки импортированы", "The settings are imported"), "ok");
                } else toast(L("Это не файл настроек лаунчера", "Not a launcher settings file"), "bad");
            }
        }
    }
    // The quit animation: static and a fade, then the window closes.
    if (g_exit_t0 >= 0) {
        float k = ImClamp((g_time - g_exit_t0) / 0.6f, 0.f, 1.f);
        DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(0, 0, 0), k));
        if (!calm())
            for (int i = 0; i < 14; ++i) {
                float y = (rand() % 1000) / 1000.f * H_;
                DL->AddRectFilled(ImVec2(0, y), ImVec2(W_, y + H_ / 200), col(RED, 0.3f * (1 - k)));
            }
        if (k >= 1) {
            pf_save();
            SDL_Event e{};
            e.type = SDL_EVENT_QUIT;
            SDL_PushEvent(&e);
            g_exit_t0 = -2;
        }
    }
}
// The vertices drawn this frame: shaken (the Do Not Press button, the start), or upside down (a secret).
int g_vtx_from = 0, g_cmd_from = 0;
void more_vertices_begin() { g_vtx_from = DL->VtxBuffer.Size; g_cmd_from = DL->CmdBuffer.Size; }
void more_vertices_end() {
    float shake = calm() ? 0 : ImClamp(1 - (g_time - g_shake_t0) / 0.35f, 0.f, 1.f);
    if (shake > 0) {
        float dx = ((rand() % 100) / 50.f - 1) * U * 0.008f * shake, dy = ((rand() % 100) / 50.f - 1) * U * 0.006f * shake;
        for (int i = g_vtx_from; i < DL->VtxBuffer.Size; ++i) DL->VtxBuffer[i].pos.x += dx, DL->VtxBuffer[i].pos.y += dy;
    }
    if (g_flip_until > g_time) {
        for (int i = g_vtx_from; i < DL->VtxBuffer.Size; ++i) DL->VtxBuffer[i].pos.y = H_ - DL->VtxBuffer[i].pos.y;
        for (int i = ImMax(0, g_cmd_from - 1); i < DL->CmdBuffer.Size; ++i) {
            ImVec4 &cr = DL->CmdBuffer[i].ClipRect;
            float y0 = H_ - cr.w, y1 = H_ - cr.y;
            cr.y = y0, cr.w = y1;
        }
    }
}
// The pacing: the launcher's own frame rate, slower in the background.
void more_pace() {
    int cap = pint("fpsCap", 0);
    bool bg = !(SDL_GetWindowFlags(app_window()) & SDL_WINDOW_INPUT_FOCUS);
    if (bg && on("idleSlow", true) && !ST["launch"]["running"].truthy()) cap = 15;
    if (cap > 0) {
        Uint64 now = SDL_GetTicksNS(), want = 1000000000ULL / (Uint64)cap;
        static Uint64 last = 0;
        if (last && now - last < want) SDL_DelayNS(want - (now - last));
        last = SDL_GetTicksNS();
    }
}

// Keys of their own, before the menus: true when they took the frame's input.
bool more_hotkeys() {
    ImGuiIO &io = ImGui::GetIO();
    if (g_modal != M_NONE) return true;
    if (g_editing || g_capture.on || g_block_input) return false;
    hundred_keys();
    // The keys pressed, for the overlay.
    if (on("keyOverlay"))
        for (int k = ImGuiKey_NamedKey_BEGIN; k < ImGuiKey_NamedKey_END; ++k)
            if (k < ImGuiKey_MouseLeft && ImGui::IsKeyPressed((ImGuiKey)k, false)) {
                g_keys_shown.push_back({upper(ImGui::GetKeyName((ImGuiKey)k)), g_time});
                if (g_keys_shown.size() > 8) g_keys_shown.pop_front();
            }
    if (io.KeyCtrl && rk(ImGuiKey_K)) { palette_open(false); return true; }
    if (io.KeyCtrl && rk(ImGuiKey_F)) { palette_open(true); return true; }
    if (io.KeyCtrl && rk(ImGuiKey_R)) { surprise(); return true; }
    if (rk(ImGuiKey_GraveAccent)) { modal(M_CONSOLE); return true; }
    if (io.KeyCtrl || io.KeyAlt) return false;
    if (rk(ImGuiKey_H) && g_screen != "splash") { setPF("hideUi", Json(!on("hideUi"))); return true; }
    if (on("hideUi") && (ImGui::IsMouseClicked(0) || rk(ImGuiKey_Escape))) { setPF("hideUi", Json(false)); return true; }
    if (rk(ImGuiKey_N)) { std::string nx = next_track(g_player_id.empty() ? (LORE["tracks"].size() ? LORE["tracks"][0]["id"].str() : "") : g_player_id); if (!nx.empty()) play_track(nx); }
    if (rk(ImGuiKey_P) && g_player.s) {
        static float saved = -1;
        if (!g_player.ended) { float tot; saved = track_seconds(g_player, &tot); g_player.ended = true; g_user_stop = true; osd(upper(L("Пауза", "Paused"))); }
        else if (saved >= 0) { g_player.ended = false; g_user_stop = false; track_seek(g_player, saved); osd(upper(L("Играет", "Playing"))); }
    }
    if (g_player.s && !g_player.ended) {
        float tot, at = track_seconds(g_player, &tot);
        if (rk(ImGuiKey_LeftBracket, true)) { track_seek(g_player, at - 5); osd(mmss(ImMax(0.f, at - 5)) + " / " + mmss(tot), tot > 0 ? (at - 5) / tot : 0); }
        if (rk(ImGuiKey_RightBracket, true)) { track_seek(g_player, at + 5); osd(mmss(at + 5) + " / " + mmss(tot), tot > 0 ? (at + 5) / tot : 0); }
    }
    if (rk(ImGuiKey_R) && g_screen == "main") { random_section(); return true; }
    if (g_screen == "main") {
        // Secret words, typed on the main menu.
        for (ImWchar ch : io.InputQueueCharacters)
            if (ch < 128 && isalpha((int)ch)) { g_typed += (char)toupper((int)ch); g_typed_at = g_time; }
        if (g_typed.size() > 16) g_typed.erase(0, g_typed.size() - 16);
        auto ends = [](const std::string &w) { return g_typed.size() >= w.size() && g_typed.compare(g_typed.size() - w.size(), w.size(), w) == 0; };
        if (ends("MERCER")) { g_typed.clear(); g_glitch_t0 = g_time; secret("mercer"); setPF("secretWords", Json(1)); toast(L("Субъект «Зевс» опознан.", "Subject ZEUS identified."), "ok"); }
        if (ends("BLACKLIGHT")) { g_typed.clear(); secret("blacklight"); setPF("themeTemp", Json("violet")); setPF("themeUntil", Json(g_time + 60)); toast(L("Вирус Blacklight активирован.", "The Blacklight virus is active."), "ok"); }
        if (ends("HELLER")) { g_typed.clear(); secret("heller"); if (ST["game"].str() != "p2") switch_game(1); toast(L("Сержант Хеллер на связи.", "Sergeant Heller here."), "ok"); }
        if (ends("FLIP")) { g_typed.clear(); secret("flip"); g_flip_until = g_time + 10; }
        if (ends("DISCO") && !on("photoSafe")) { g_typed.clear(); secret("disco"); g_disco_until = g_time + 20; }
        // The piano: A to L play the menu's sound at the notes of a scale.
        if (on("piano")) {
            static const ImGuiKey keys[] = {ImGuiKey_A, ImGuiKey_S, ImGuiKey_D, ImGuiKey_F, ImGuiKey_G, ImGuiKey_H, ImGuiKey_J, ImGuiKey_K, ImGuiKey_L};
            static const float notes[] = {1.f, 1.122f, 1.26f, 1.335f, 1.498f, 1.682f, 1.888f, 2.f, 2.245f};
            for (int i = 0; i < 9; ++i)
                if (rk(keys[i])) sfx_pitch("ui_fe_ht_select", notes[i] * 0.7f);
        }
    }
    return false;
}

// The main menu's own keys: numbers, first letters, Home / End, the wheel, a double Esc. Returns
// the item to open, or -1.
int more_main(const std::vector<MainItem> &items, int &sel) {
    if (!free_input()) return -1;
    int n = (int)items.size();
    ImGuiIO &io = ImGui::GetIO();
    for (int d = 0; d < 9 && d < n; ++d)
        if (rk((ImGuiKey)(ImGuiKey_1 + d)) || rk((ImGuiKey)(ImGuiKey_Keypad1 + d))) { sel = d; return d; }
    if (rk(ImGuiKey_Home)) { sel = 0; s_move(); }
    if (rk(ImGuiKey_End)) { sel = n - 1; s_move(); }
    if (!on("piano"))
        for (ImWchar ch : io.InputQueueCharacters) {
            if (io.KeyCtrl || ch == '`') continue;
            std::string c;
            char b[5];
            c.append(b, ImTextCharToUtf8(b, ch));
            c = lower8(c);
            for (int k = 1; k <= n; ++k) {
                int i = (sel + k) % n;
                std::string l = lower8(items[(size_t)i].label);
                if (l.compare(0, c.size(), c) == 0) { sel = i; s_move(); break; }
            }
        }
    if (mouse_in(ImRect(ImVec2(0, Y(0.3f)), ImVec2(X(0.3f), Y(0.73f)))) && io.MouseWheel != 0) { sel = (sel + (io.MouseWheel > 0 ? n - 1 : 1)) % n; s_move(); }
    if (ImGui::IsMouseClicked(4) && !pstr("lastScreen").empty() && pstr("lastScreen") != "main") enter(pstr("lastScreen"));  // the mouse's forward button
    return -1;
}
// Esc on the main menu: a second Esc within half a second quits at once; without the question if asked.
bool more_quit_now() {
    bool dbl = g_time - g_last_esc < 0.5f;
    g_last_esc = g_time;
    if (dbl || !on("confirmQuit", true)) {
        if (on("exitAnim", true) && !still()) g_exit_t0 = g_time;
        else { SDL_Event e{}; e.type = SDL_EVENT_QUIT; SDL_PushEvent(&e); }
        return true;
    }
    return false;
}

// A section: remember it, count it; the archive's bookmarks, notes and read marks; the music's stars.
void more_section(const std::string &cat, Content &c, int &sel) {
    if (g_screen != pstr("lastScreen") || g_cat[g_screen] != pint("lastCat")) { setPF("lastScreen", Json(g_screen)); setPF("lastCat", Json(g_cat[g_screen])); }
    if (!g_seen_screens.count(g_screen)) {
        g_seen_screens.insert(g_screen);
        set_in("visited", g_screen, Json(1));
        if (g_screen == "settings" && ++g_settings_opened_now >= 10) setPF("unsure", Json(1));
    }
    if (!free_input()) return;
    int n = (int)c.items.size();
    if (rk(ImGuiKey_Home) && n) { for (int i = 0; i < n; ++i) if (selectable(c.items[(size_t)i], c.style)) { sel = i; s_row(); break; } }
    if (rk(ImGuiKey_End) && n) { for (int i = n - 1; i >= 0; --i) if (selectable(c.items[(size_t)i], c.style)) { sel = i; s_row(); break; } }
    if (c.style == Content::ROWS && n) {
        int jump = rk(ImGuiKey_PageDown, true) ? 10 : rk(ImGuiKey_PageUp, true) ? -10 : 0;
        if (jump) {
            int to = ImClamp(sel + jump, 0, n - 1);
            while (to >= 0 && to < n && !selectable(c.items[(size_t)to], c.style)) to += jump > 0 ? 1 : -1;
            if (to >= 0 && to < n) { sel = to; s_row(); }
        }
    }
    hundred_section_keys(c, sel);
    if (g_screen == "archive" && rk(ImGuiKey_W)) { web_open(); return; }
    if (g_screen == "music" && rk(ImGuiKey_V)) { vis_open(); return; }
    if (sel < 0 || sel >= n) return;
    Item &cur = c.items[(size_t)sel];
    if (g_screen == "archive" && !cur.id.empty()) {
        if (pmap("read", cur.id).is_null()) { set_in("read", cur.id, Json((double)now_s())); quest_bump("q.read", 1); }
        if (rk(ImGuiKey_F)) {
            bool was = !pmap("bookmarks", cur.id).is_null();
            set_in("bookmarks", cur.id, was ? Json() : Json(cat));
            if (!was) quest_bump("q.mark", 1);
            toast(was ? L("Закладка убрана", "Bookmark removed") : L("В закладках", "Bookmarked"), "ok");
        }
        if (ImGui::GetIO().KeyCtrl && rk(ImGuiKey_C)) {
            std::string s = cur.detail_title;
            for (auto &p : cur.detail) s += "\n" + p;
            ImGui::SetClipboardText(s.c_str());
            toast(L("Текст скопирован", "Text copied"), "ok");
        }
        if (rk(ImGuiKey_N) && !ImGui::GetIO().KeyCtrl) {
            std::string id = cur.id;
            ask_text(L("Заметка", "Note"), cur.detail_title, pstr("note." + id), [id](const std::string &s) { setPF("note." + id, s.empty() ? Json() : Json(s)); });
        }
    }
    if (g_screen == "music" && cur.id.rfind("track-", 0) == 0 && rk(ImGuiKey_F)) {
        std::string id = cur.id.substr(6);
        bool was = !pmap("favTracks", id).is_null();
        set_in("favTracks", id, was ? Json() : Json(1));
        if (!was) quest_bump("q.star", 1);
        toast(was ? L("Убран из любимых", "Unstarred") : L("В любимых", "Starred"), "ok");
    }
    if (ImGui::GetIO().KeyCtrl && rk(ImGuiKey_C) && g_screen == "music" && cur.id.rfind("track-", 0) == 0) {
        ImGui::SetClipboardText(cur.label.c_str());
        toast(L("Название скопировано", "Title copied"), "ok");
    }
}
// What a section's rows get: the archive's marks and notes, the music's stars and counts.
void more_decorate(const std::string &screen, const std::string &cat, Content &c) {
    hundred_decorate(screen, c);
    if (screen == "archive") {
        int read = 0, all = 0;
        for (auto &it : c.items) {
            if (it.kind == Item::HEAD || it.id.empty()) continue;
            ++all;
            bool r = !pmap("read", it.id).is_null();
            read += r;
            if (!pmap("bookmarks", it.id).is_null()) it.tag = "★";
            else if (!r) it.tag = L("новое", "new");
            std::string note = pstr("note." + it.id);
            if (!note.empty()) it.detail.push_back(L("Ваша заметка: ", "Your note: ") + note);
            if (!pmap("watched", it.id).is_null() && it.value.rfind("▶", 0) == 0) it.value = "✓ " + it.value.substr(strlen("▶ "));
            if (it.alt_hint.empty() || it.alt_hint == t("g.randomEntry")) {}
        }
        if (all) c.header = upper(L("Прочитано ", "Read ")) + std::to_string(read) + " / " + std::to_string(all);
    }
    if (screen == "archive" && (cat == "woi" || cat == "chronicle") && !c.items.empty()) {
        Item cin;
        cin.kind = Item::INFO;
        cin.id = "cinema-" + cat;
        cin.label = upper(L("Кинотеатр: все ролики подряд", "Cinema: every film in a row"));
        cin.value = "▶▶";
        cin.detail_title = cin.label;
        cin.detail.push_back(L("Ролики раздела один за другим, с субтитрами. Esc — выйти из кинотеатра.", "The section's films one after another, with subtitles. Esc leaves the cinema."));
        std::string from = cat;
        cin.run = [from] { cinema_start(from); };
        cin.run_hint = L("Смотреть", "Watch");
        c.items.insert(c.items.begin(), cin);
        if (cat == "woi") {
            Item web;
            web.kind = Item::INFO;
            web.id = "web-graph";
            web.label = upper(L("Паутина", "The web"));
            web.value = "W";
            web.detail_title = upper(L("Цепь событий как паутина", "The Web of Intrigue as a web"));
            web.detail.push_back(L("Все цели на одной паутине: прочитанные краснее, поглощённые (ролик просмотрен) — оранжевые. Стрелки, колесо, перетаскивание, Enter — ролик.",
                                   "Every target on one web: the read ones redder, the consumed (film watched) orange. Arrows, the wheel, dragging, Enter plays the film."));
            web.run = [] { web_open(); };
            web.run_hint = L("Открыть", "Open");
            c.items.insert(c.items.begin(), web);
        }
    }
    if (screen == "music" && !c.items.empty()) {
        Item vis = action("vis", L("Визуализатор", "Visualiser"), "V", [] { vis_open(); }, L("Спектр играющего трека на весь экран (три вида).", "The playing track's spectrum, full screen (three styles)."));
        vis.run_hint = L("Открыть", "Open");
        c.items.insert(c.items.begin(), vis);
    }
    if (screen == "music") {
        for (auto &it : c.items) {
            if (it.id.rfind("track-", 0) != 0) continue;
            std::string id = it.id.substr(6);
            if (!pmap("favTracks", id).is_null()) it.tag = "★";
            int plays = (int)pmap("plays", id).num();
            if (plays && it.value.empty()) it.value = "×" + std::to_string(plays);
            if (it.run) { auto run = it.run; it.run = [run] { setPF("starredOnly", Json(false)); run(); }; }
            it.help = t("g.musicHelp") + " " + L("F — в любимые, Ctrl+C — название, [ ] — перемотка, N — следующий, P — пауза.", "F — star, Ctrl+C — the title, [ ] — seek, N — next, P — pause.");
        }
    }
}
// The music's extra sections: the favourites, the most played, the history.
Content more_music(const std::string &cat) {
    Content c;
    std::vector<std::pair<std::string, double>> list;
    if (cat == "fav" && PF("favTracks").kind == Json::Object)
        for (auto &kv : PF("favTracks").o) list.push_back({kv.first, 0});
    if (cat == "top" && PF("plays").kind == Json::Object) {
        for (auto &kv : PF("plays").o) list.push_back({kv.first, kv.second.num()});
        std::sort(list.begin(), list.end(), [](auto &a, auto &b) { return a.second > b.second; });
    }
    if (cat == "history") {
        const Json &h = PF("trackHistory");
        for (int i = (int)h.size() - 1; i >= 0 && list.size() < 50; --i) list.push_back({h[(size_t)i].str(), 0});
    }
    if (cat == "week" && LORE["tracks"].size()) {
        const Json &tr = LORE["tracks"][(size_t)((now_s() / (7 * 86400)) % LORE["tracks"].size())];
        list.push_back({tr["id"].str(), 0});
        c.items.push_back(head(L("Трек недели", "Track of the week")));
    }
    for (auto &p : list) {
        const Json *ti = track_info(p.first);
        if (!ti) continue;
        std::string id = p.first;
        Item r = action("track-" + id, track_title(ti), p.second > 0 ? "×" + std::to_string((int)p.second) : "", [id] { play_track(id); });
        r.label = track_title(ti);
        r.run_hint = id == g_player_id ? t("g.stop") : t("g.listen");
        c.items.push_back(r);
    }
    if (c.items.empty())
        c.empty = cat == "fav" ? L("Любимых треков пока нет: F на треке добавит его сюда.", "No starred tracks yet: F on a track adds it here.")
                               : L("Здесь пока пусто: послушайте что-нибудь.", "Nothing here yet: play something.");
    return c;
}
// The archive's extra sections: the bookmarks and the recently read.
Content more_archive(const std::string &cat) {
    Content c;
    c.style = Content::DETAIL;
    std::vector<std::pair<std::string, std::string>> ids;  // (row id, its section)
    if (cat == "marks" && PF("bookmarks").kind == Json::Object)
        for (auto &kv : PF("bookmarks").o) ids.push_back({kv.first, kv.second.str()});
    if (cat == "recent" && PF("read").kind == Json::Object) {
        std::vector<std::pair<double, std::string>> r;
        for (auto &kv : PF("read").o) r.push_back({kv.second.num(), kv.first});
        std::sort(r.rbegin(), r.rend());
        for (size_t i = 0; i < r.size() && i < 40; ++i) {
            const std::string &id = r[i].second;
            ids.push_back({id, id.rfind("woi-", 0) == 0 ? "woi" : id.rfind("power-", 0) == 0 ? "powers" : id.rfind("beast-", 0) == 0 ? "bestiary" : "chronicle"});
        }
    }
    std::map<std::string, Content> cache;
    for (auto &p : ids) {
        if (!cache.count(p.second)) cache[p.second] = archive(p.second);
        for (auto &it : cache[p.second].items)
            if (it.id == p.first) c.items.push_back(it);
    }
    if (c.items.empty())
        c.empty = cat == "marks" ? L("Закладок нет: F на записи архива добавит её сюда.", "No bookmarks: F on an archive entry adds it here.")
                                 : L("Вы ещё ничего не читали.", "Nothing read yet.");
    return c;
}

float more_level() { return track_level(g_player); }
void more_logo_click() {
    if (++g_logo_clicks == 10) {
        g_logo_clicks = 0;
        secret("logo");
        g_glitch_t0 = g_time;
        g_flip_until = g_time + 3;
        toast(L("Логотип не выдержал.", "The logo gave way."), "ok");
    } else sfx_pitch("ui_fe_ht_nav", 0.8f + g_logo_clicks * 0.08f);
}
void more_closing() {
    if (!on("playedThisRun")) bump("noPlayOpens");
    pf_save();
}
