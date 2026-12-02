// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: b15's hundred (included by proto.cpp after proto_games.inc):
// more looks (themes, weather, the skyline), clocks, settings that can be undone and reset, XP and
// levels, daily tasks, reports, records, a stopwatch, a pomodoro and reminders, more console
// commands, sounds, and the small things around the pet, the archive and the music.

// ---------------------------------------------------------------- XP, levels, daily tasks
long long xp() {
    return (long long)(total_played() / 60) + feats_done() * 50 + (long long)pnum("questsDone") * 30 + (long long)map_size("read") * 2 +
           (long long)map_size("watched") * 5 + (long long)pnum("tracksPlayed");
}
int level_of(long long x) { return 1 + (int)sqrt((double)x / 40.0); }
long long xp_for(int level) { return (long long)((level - 1) * (level - 1)) * 40; }
struct Quest { const char *id, *ru_, *en_; const char *counter; int goal; };
const std::vector<Quest> &quest_pool() {
    static const std::vector<Quest> q = {
        {"read3", "Прочитать 3 записи архива", "Read 3 archive entries", "q.read", 3},
        {"film1", "Посмотреть ролик", "Watch a film", "q.film", 1},
        {"track2", "Послушать 2 трека", "Play 2 tracks", "q.track", 2},
        {"play15", "Поиграть 15 минут", "Play for 15 minutes", "q.playMin", 15},
        {"pal", "Воспользоваться палитрой (Ctrl+K)", "Use the palette (Ctrl+K)", "q.palette", 1},
        {"pet", "Погладить биомассу", "Pet the biomass", "q.pet", 1},
        {"web", "Открыть Паутину", "Open the Web", "q.web", 1},
        {"journal", "Сделать запись в дневнике", "Write a journal entry", "q.journal", 1},
        {"star", "Добавить трек в любимые", "Star a track", "q.star", 1},
        {"mark", "Сделать закладку в архиве", "Bookmark an archive entry", "q.mark", 1},
    };
    return q;
}
std::vector<const Quest *> today_quests() {
    std::vector<const Quest *> out;
    const auto &pool = quest_pool();
    unsigned seed = hash32(day_key(now_s()));
    for (int i = 0; out.size() < 3 && i < 30; ++i) {
        const Quest *q = &pool[(seed + i * 7) % pool.size()];
        if (std::find(out.begin(), out.end(), q) == out.end()) out.push_back(q);
    }
    return out;
}
void quests_new_day() {
    std::string d = day_key(now_s());
    if (pstr("q.day") == d) return;
    setPF("q.day", Json(d));
    for (auto &q : quest_pool()) setPF(q.counter, Json());
    setPF("q.done", Json());
}
void quest_bump(const char *counter, double n = 1) {
    quests_new_day();
    bump(counter, n);
    for (auto *q : today_quests())
        if (!strcmp(q->counter, counter) && pnum(counter) >= q->goal && pmap("q.done", q->id).is_null()) {
            set_in("q.done", q->id, Json(1));
            bump("questsDone");
            bump("questStreakDays", 0);
            toast(L("Задание дня выполнено: ", "Daily task done: ") + std::string(ru() ? q->ru_ : q->en_) + "  +30 XP", "ok");
            sfx_pitch("ui_fe_main_select", 1.4f);
        }
}

// ---------------------------------------------------------------- the stopwatch, the pomodoro, reminders
double g_sw_start = -1, g_sw_acc = 0;
std::vector<double> g_sw_laps;
double stopwatch() { return g_sw_acc + (g_sw_start >= 0 ? g_time - g_sw_start : 0); }
std::string sw_text(double s) {
    char b[32];
    snprintf(b, sizeof b, "%02d:%02d.%d", (int)s / 60, (int)s % 60, (int)(s * 10) % 10);
    return b;
}
float g_pomo_until = -1;
bool g_pomo_break = false;
struct Reminder { float at; std::string text; };
std::vector<Reminder> g_reminders;
void timers_tick() {
    if (g_pomo_until > 0 && g_time > g_pomo_until) {
        g_pomo_break = !g_pomo_break;
        g_pomo_until = g_time + (g_pomo_break ? 5 : 25) * 60;
        show_info(L("Помидор", "Pomodoro"), g_pomo_break ? L("25 минут прошли. Пять минут перерыва.", "25 minutes are up. Five minutes' break.")
                                                         : L("Перерыв окончен. Снова 25 минут.", "The break is over. Another 25 minutes."));
        sfx_pitch("ui_fe_main_select", 0.8f);
    }
    for (auto &r : g_reminders)
        if (r.at > 0 && g_time > r.at) {
            r.at = -1;
            show_info(L("Напоминание", "Reminder"), r.text);
            sfx_pitch("ui_fe_main_select", 1.1f);
        }
    g_reminders.erase(std::remove_if(g_reminders.begin(), g_reminders.end(), [](const Reminder &r) { return r.at < 0; }), g_reminders.end());
}

// ---------------------------------------------------------------- undoing and resetting the launcher's own settings
std::string g_undo_key;
Json g_undo_old;
bool g_undo_set = false;
void remember_for_undo(const std::string &key) { g_undo_key = key, g_undo_old = PF(key), g_undo_set = true; }

// ---------------------------------------------------------------- weather and the city over the main menu
struct Drop { float x, y, v, len; };
std::vector<Drop> g_rain;
void weather() {
    if (calm()) return;
    if (on("rain")) {
        while (g_rain.size() < 140) g_rain.push_back({X((rand() % 1000) / 1000.f), Y((rand() % 1000) / 1000.f), U * (0.6f + (rand() % 100) / 150.f), U * (0.01f + (rand() % 100) / 6000.f)});
        for (auto &d : g_rain) {
            d.y += d.v * g_dt;
            d.x -= d.v * 0.15f * g_dt;
            if (d.y > H_) d.y = -d.len, d.x = X((rand() % 1100) / 1000.f);
            DL->AddLine(ImVec2(d.x, d.y), ImVec2(d.x - d.len * 0.15f, d.y + d.len), col(RED, 0.32f), ImMax(1.f, H_ / 800));
        }
    } else g_rain.clear();
    if (on("fog")) {
        for (int i = 0; i < 4; ++i) {
            float x = fmodf(g_time * U * 0.01f * (1 + i * 0.3f) + i * W_ * 0.3f, W_ * 1.6f) - W_ * 0.3f, y = Y(0.55f + 0.1f * i);
            DL->AddRectFilledMultiColor(ImVec2(x, y), ImVec2(x + W_ * 0.5f, y + Y(0.12f)), col(rgba(80, 10, 12), 0), col(rgba(80, 10, 12), 0.10f), col(rgba(80, 10, 12), 0.10f), col(rgba(80, 10, 12), 0));
        }
    }
    if (on("lightning") && !on("photoSafe")) {
        static float next = 20, at = -10;
        if (g_time > next) { at = g_time; next = g_time + 25 + rand() % 50; }
        float a = g_time - at;
        if (a < 0.35f) DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(CREAM, (a < 0.08f || (a > 0.15f && a < 0.22f)) ? 0.10f : 0.f));
    }
    if (on("snowAlways") && g_sparks.size() < 160 && rand() % 100 < 60)
        g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.05f), (rand() % 100 - 50) * 0.0004f * U, (0.02f + (rand() % 100) / 2500.f) * U, 0, 12, U * (0.002f + (rand() % 100) / 30000.f), 1});
    if (on("matrix")) {
        static float cols[40];
        float cw = W_ / 40, h = U * 0.014f;
        for (int i = 0; i < 40; ++i) {
            cols[i] += g_dt * U * (0.08f + (i * 37 % 11) * 0.01f);
            if (cols[i] > H_ + h * 12) cols[i] = -(float)(rand() % 400);
            for (int k = 0; k < 10; ++k) {
                char ch[2] = {(char)("01ABCDEFGHXZ#$%"[(i * 7 + k * 3 + (int)(g_time * 4)) % 15]), 0};
                text(MONO, h / S, i * cw + cw * 0.3f, cols[i] - k * h * 1.1f, col(k ? RED : CREAM, (k ? 0.35f : 0.6f) * (1 - k / 10.f)), ch);
            }
        }
    }
}
// Manhattan at the bottom of the main menu: a skyline with its windows going on and off.
void skyline() {
    if (!on("skyline", true)) return;
    static std::vector<ImVec4> towers;  // x, width, height (fractions), seed
    if (towers.empty()) {
        Uint32 seed = 0x4e594321;
        auto rnd = [&seed] { seed = seed * 1664525u + 1013904223u; return float(seed >> 8) / 16777216.0f; };
        for (float x = 0.2f; x < 0.98f;) {
            float w = 0.015f + rnd() * 0.03f;
            towers.push_back(ImVec4(x, w, 0.04f + rnd() * rnd() * 0.16f, rnd()));
            x += w + rnd() * 0.004f;
        }
    }
    float base = Y(0.888f);
    for (auto &t : towers) {
        ImVec2 a(X(t.x), base - Y(t.z)), b(X(t.x + t.y), base);
        DL->AddRectFilledMultiColor(a, ImVec2(b.x, b.y), col(rgba(60, 6, 10), 0.95f), col(rgba(60, 6, 10), 0.95f), col(rgba(20, 1, 3), 0.95f), col(rgba(20, 1, 3), 0.95f));
        DL->AddLine(a, ImVec2(b.x, a.y), col(RED_LINE, 0.6f), 1);
        if (t.z > 0.15f) DL->AddLine(ImVec2((a.x + b.x) / 2, a.y), ImVec2((a.x + b.x) / 2, a.y - Y(0.015f)), col(rgba(70, 8, 12)), 1.5f);
        if (t.z > 0.15f && fmodf(g_time + t.w * 3, 2.f) < 0.4f) DL->AddCircleFilled(ImVec2((a.x + b.x) / 2, a.y - Y(0.015f)), U * 0.002f, col(RED));
        float ww = ImMax(1.f, (b.x - a.x) / 6), wh = ImMax(1.f, Y(0.006f));
        for (float y = a.y + wh * 1.5f; y < b.y - wh; y += wh * 2.2f)
            for (float x = a.x + ww * 0.6f; x < b.x - ww; x += ww * 1.6f) {
                unsigned h = hash32(std::to_string((int)x) + ":" + std::to_string((int)y) + ":" + std::to_string((int)(g_time / 7)));
                if (h % 5 == 0) DL->AddRectFilled(ImVec2(x, y), ImVec2(x + ww, y + wh), col(h % 3 ? ORANGE : CREAM, 0.35f));
            }
    }
}

// ---------------------------------------------------------------- extra rows for the settings
void hundred_settings(Content &c, const std::string &cat) {
    if (cat == "look") {
        c.items.push_back(head(L("Ещё", "More")));
        c.items.push_back(ptog("gameMenu", L("Главное меню из игры", "The game's main menu"),
                               L("Главное меню — сам ролик меню игры из её файлов (с видом выбранного мода), пункты лаунчера на его кнопках. Выключено — меню рисует лаунчер.",
                                 "The main menu is the game's own menu movie from its files (in the chosen mod's look), the launcher's items on its buttons. Off: the launcher draws the menu."), true));
        c.items.push_back(pcells("hue", L("Свой оттенок", "Custom hue"), L("Для темы «Свой»: поворот цвета от красного по кругу.", "For the Custom theme: the colour turned round from red."), 0, 0, 350, 35));
        c.items.push_back(pcells("saturation", L("Насыщенность", "Saturation"), L("Насколько цвета яркие.", "How vivid the colours are."), 100, 0, 100, 10));
        c.items.push_back(ptog("randomTheme", L("Случайная тема при запуске", "A random theme at start"), L("Каждый запуск — новая тема.", "Each start, another theme.")));
        c.items.push_back(pchoice("logoGlitch", L("Помехи логотипа", "Logo glitches"), L("Как часто логотип рвётся помехами.", "How often the logo tears."), Json(1),
                                  {{Json(0), OFF()}, {Json(1), L("Как в игре", "As in the game")}, {Json(2), L("Часто", "Often")}}));
        c.items.push_back(ptog("hoverGlitch", L("Помехи при наведении", "Glitch on hover"), L("Пункт главного меню дрожит, когда на него наводишь.", "A main menu item shivers when pointed at.")));
        c.items.push_back(ptog("skyline", L("Силуэт Манхэттена", "Manhattan skyline"), L("Небоскрёбы с окнами внизу главного меню.", "Skyscrapers with their windows at the bottom of the main menu."), true));
        c.items.push_back(ptog("rain", L("Дождь", "Rain"), L("Красный дождь над меню.", "Red rain over the menus.")));
        c.items.push_back(ptog("fog", L("Туман", "Fog"), L("Медленный туман у земли.", "A slow fog near the ground.")));
        c.items.push_back(ptog("lightning", L("Молнии", "Lightning"), L("Иногда небо вспыхивает (выключено при «Без вспышек»).", "Now and then the sky flashes (off with No flashes).")));
        c.items.push_back(ptog("snowAlways", L("Снег всегда", "Snow all year"), L("Снег не только зимой.", "Snow not only in winter.")));
        c.items.push_back(ptog("matrix", L("Цифровой дождь", "Digital rain"), L("Колонки знаков стекают по экрану.", "Columns of signs run down the screen.")));
        c.items.push_back(ptog("clean", L("Чистый экран", "Clean screen"), L("Без шкал и штрихов в правой колонке.", "No scales and dashes in the right column.")));
        c.items.push_back(ptog("minimal", L("Без верхней строки", "No top band"), L("Прячет строку с версией, часами и именем.", "Hides the band with the version, the clock and the name.")));
        c.items.push_back(head(L("Часы", "Clock")));
        c.items.push_back(ptog("clockSeconds", L("Секунды", "Seconds"), L("Часы в верхней строке с секундами.", "The top band's clock with seconds.")));
        c.items.push_back(ptog("clock12", L("12-часовой формат", "12-hour clock"), L("AM/PM вместо 24 часов.", "AM/PM instead of 24 hours.")));
        c.items.push_back(ptog("clockDate", L("Дата", "Date"), L("Дата рядом с часами.", "The date by the clock.")));
        c.items.push_back(ptog("showLevel", L("Уровень у имени", "Level by the name"), L("Уровень лаунчера рядом с именем в верхней строке.", "The launcher level by the name in the top band."), true));
    } else if (cat == "sound") {
        c.items.push_back(head(L("Звуки лаунчера", "The launcher's sounds")));
        c.items.push_back(ptog("startSound", L("Звук при запуске", "A sound at start"), L("Звук меню игры, когда лаунчер открывается.", "A menu sound when the launcher opens."), true));
        c.items.push_back(ptog("exitSound", L("Звук при выходе", "A sound on quitting"), L("Звук при закрытии лаунчера.", "A sound when the launcher closes."), true));
        c.items.push_back(ptog("toastSound", L("Звук уведомлений", "Notification sound"), L("Тихий звук, когда появляется уведомление.", "A quiet sound when a notice appears.")));
        c.items.push_back(ptog("sleepFade", L("Плавный таймер сна", "A gentle sleep timer"), L("Последнюю минуту таймера сна музыка затихает постепенно.", "The sleep timer's last minute fades the music out."), true));
    }
}

// ---------------------------------------------------------------- the Laboratory's new things
void hundred_lab(Content &c, const std::string &cat) {
    if (cat == "tools") {
        c.items.push_back(head(L("Время", "Time")));
        Item sw = action("sw", L("Секундомер", "Stopwatch"), sw_text(stopwatch()), [] {
            if (g_sw_start >= 0) { g_sw_acc += g_time - g_sw_start; g_sw_start = -1; }
            else { g_sw_start = g_time; bump("swUses"); }
        }, L("Enter — старт/стоп, Backspace — круг (или сброс, если стоит). Пока идёт, виден в верхней строке.", "Enter — start/stop, Backspace — a lap (or reset when stopped). It shows in the top band while running."));
        sw.run_hint = g_sw_start >= 0 ? L("Стоп", "Stop") : L("Старт", "Start");
        sw.alt = [] {
            if (g_sw_start >= 0) { g_sw_laps.push_back(stopwatch()); toast(L("Круг ", "Lap ") + std::to_string(g_sw_laps.size()) + ": " + sw_text(stopwatch())); }
            else { g_sw_acc = 0; g_sw_laps.clear(); }
        };
        sw.alt_hint = g_sw_start >= 0 ? L("Круг", "Lap") : L("Сброс", "Reset");
        c.items.push_back(sw);
        for (size_t i = 0; i < g_sw_laps.size(); ++i) c.items.push_back(info(L("Круг ", "Lap ") + std::to_string(i + 1), sw_text(g_sw_laps[i] - (i ? g_sw_laps[i - 1] : 0)), ORANGE));
        Item po = action("pomo", L("Помидор (25 + 5)", "Pomodoro (25 + 5)"), g_pomo_until > 0 ? mmss(ImMax(0.f, g_pomo_until - g_time)) : L("Выкл", "Off"), [] {
            if (g_pomo_until > 0) { g_pomo_until = -1; toast(L("Помидор остановлен", "Pomodoro stopped")); }
            else { g_pomo_break = false; g_pomo_until = g_time + 25 * 60; toast(L("25 минут пошли", "25 minutes started"), "ok"); }
        }, L("25 минут дела, 5 минут перерыва, по кругу. Лаунчер напомнит.", "25 minutes of work, 5 of rest, round and round. The launcher reminds you."));
        c.items.push_back(po);
        Item rm = action("remind", L("Напомнить через…", "Remind me in…"), L("Выбрать", "Choose"), [] {
            ask_text(L("Напоминание", "Reminder"), L("Минуты и текст, например: 20 выключить духовку", "Minutes and the text, e.g.: 20 take the oven off"), "", [](const std::string &s) {
                int m = atoi(s.c_str());
                if (m <= 0) { toast(L("Начните с числа минут", "Start with the minutes"), "bad"); return; }
                std::string text = s.find(' ') != std::string::npos ? s.substr(s.find(' ') + 1) : L("Время!", "Time!");
                g_reminders.push_back({g_time + m * 60.f, text});
                bump("remindUses");
                toast(L("Напомню через ", "I'll remind you in ") + std::to_string(m) + L(" мин", " min"), "ok");
            });
        });
        c.items.push_back(rm);
        c.items.push_back(head(L("Архив и музыка", "Archive and music")));
        c.items.push_back(action("expmarks", L("Закладки в текстовый файл", "Bookmarks to a text file"), L("В Документы", "To Documents"), [] {
            std::string out;
            for (const char *cat2 : {"chronicle", "woi", "powers", "bestiary"}) {
                Content a = archive(cat2);
                for (auto &it : a.items)
                    if (!pmap("bookmarks", it.id).is_null()) {
                        out += it.detail_title + "\n";
                        for (auto &p : it.detail) out += "  " + p + "\n";
                        std::string note = pstr("note." + it.id);
                        if (!note.empty()) out += "  * " + note + "\n";
                        out += "\n";
                    }
            }
            if (out.empty()) { toast(L("Закладок нет", "No bookmarks"), "bad"); return; }
            std::string path = documents_dir() + "launcher_bookmarks.txt";
            bool ok = SDL_SaveFile(path.c_str(), out.data(), out.size());
            toast(ok ? L("Сохранено: ", "Saved: ") + path : L("Не удалось сохранить", "Could not save"), ok ? "ok" : "bad");
        }, L("Записи архива с закладками и ваши заметки к ним — только на этом ПК.", "The bookmarked archive entries and your notes — on this PC only.")));
        c.items.push_back(action("readall", L("Отметить архив прочитанным", "Mark the archive read"), t("g.do"), [] {
            ask(L("Отметить всё?", "Mark everything?"), L("Метки «новое» пропадут со всех записей архива.", "The «new» marks go from every archive entry."), "", L("Отметить", "Mark"), [] {
                for (const char *cat2 : {"chronicle", "woi", "powers", "bestiary"}) {
                    Content a = archive(cat2);
                    for (auto &it : a.items)
                        if (!it.id.empty() && pmap("read", it.id).is_null()) set_in("read", it.id, Json((double)now_s()));
                }
            });
        }));
        c.items.push_back(action("shufstar", L("Перемешать любимые треки", "Shuffle the starred tracks"), L("Играть", "Play"), [] {
            std::vector<std::string> ids;
            if (PF("favTracks").kind == Json::Object)
                for (auto &kv : PF("favTracks").o) ids.push_back(kv.first);
            if (ids.empty()) { toast(L("Любимых треков нет: F на треке.", "No starred tracks: F on a track."), "bad"); return; }
            play_track(ids[(size_t)(rand() % ids.size())]);
            setPF("starredOnly", Json(true));
        }, L("Следующим всегда будет любимый трек, пока не выберете другой сами.", "The next is always a starred track until you pick another yourself.")));
        c.items.push_back(action("unwatched", L("Случайный непросмотренный ролик", "A random unwatched film"), L("Смотреть", "Watch"), [] {
            std::vector<std::pair<std::string, std::string>> can;
            for (const char *cat2 : {"chronicle", "woi"}) {
                Content a = archive(cat2);
                for (auto &it : a.items)
                    if (it.run && it.value.find("▶") != std::string::npos && pmap("watched", it.id).is_null()) can.push_back({cat2, it.id});
            }
            if (can.empty()) { toast(L("Вы посмотрели всё!", "You have seen them all!"), "ok"); return; }
            auto p = can[(size_t)(rand() % can.size())];
            go_row("archive", p.first, p.second);
            Content a = archive(p.first);
            for (auto &it : a.items)
                if (it.id == p.second && it.run) it.run();
        }));
    } else if (cat == "stats") {
        long long x = xp();
        int lv = level_of(x);
        c.items.insert(c.items.begin(), ainfo(L("Опыт", "XP"), std::to_string(x) + "  (" + std::to_string(x - xp_for(lv)) + " / " + std::to_string(xp_for(lv + 1) - xp_for(lv)) + ")"));
        c.items.insert(c.items.begin(), ainfo(L("Уровень лаунчера", "Launcher level"), std::to_string(lv)));
        c.items.push_back(head(L("Ещё", "More")));
        c.items.push_back(ainfo(L("Ролики: время просмотра", "Films: time watched"), hms((long long)pnum("filmSecs"))));
        c.items.push_back(ainfo(L("Музыка: время прослушивания", "Music: time listened"), hms((long long)pnum("musicSecs"))));
        long long opens = ImMax(1, pint("opens"));
        c.items.push_back(ainfo(L("Средняя сессия лаунчера", "Average launcher session"), hms((long long)(pnum("launcherSecs") / opens))));
        c.items.push_back(ainfo(L("Дней подряд с лаунчером", "Days in a row with the launcher"), std::to_string(pint("openStreak", 1))));
        c.items.push_back(ainfo(L("Заданий дня выполнено", "Daily tasks done"), std::to_string(pint("questsDone"))));
        std::string best_month;
        long long best = 0;
        for (int m = 0; m < 12; ++m) {
            long long s = played_month(m);
            if (s > best) {
                best = s;
                struct tm v = local_tm(now_s());
                v.tm_mday = 1, v.tm_mon -= m;
                mktime(&v);
                char b[16];
                strftime(b, sizeof b, "%m.%Y", &v);
                best_month = b;
            }
        }
        c.items.push_back(ainfo(L("Самый активный месяц", "The busiest month"), best ? best_month + "  ·  " + hms(best) : "—"));
        static const char *secs[] = {"chronicle", "woi", "powers", "bestiary"};
        static const char *names_ru[] = {"Хроника", "Цепь событий", "Способности", "Бестиарий"}, *names_en[] = {"Chronicle", "Web of Intrigue", "Abilities", "Bestiary"};
        c.items.push_back(head(L("Прогресс архива", "Archive progress")));
        for (int i = 0; i < 4; ++i) {
            Content a = archive(secs[i]);
            int all = 0, read = 0;
            for (auto &it : a.items)
                if (!it.id.empty() && it.kind != Item::HEAD) ++all, read += !pmap("read", it.id).is_null();
            c.items.push_back(ainfo(ru() ? names_ru[i] : names_en[i], all ? std::to_string(read * 100 / all) + "%" : "—"));
        }
        c.items.push_back(head(L("Рекорды лаунчера", "The launcher's records")));
        c.items.push_back(ainfo(L("Самая долгая сессия лаунчера", "Longest launcher session"), hms((long long)pnum("longestOpen"))));
        c.items.push_back(ainfo(L("Больше всего треков за день", "Most tracks in a day"), std::to_string(pint("mostTracksDay"))));
        c.items.insert(c.items.begin(), action("year", L("Итоги года", "The year in review"), t("g.open"), [] {
            struct tm v = local_tm(now_s());
            v.tm_mon = 0, v.tm_mday = 1, v.tm_hour = v.tm_min = v.tm_sec = 0;
            long long from = (long long)mktime(&v);
            long long played = game_secs_between(from, now_s() + 1);
            int sessions = 0;
            const Json &l = PF("sessions");
            for (size_t i = 0; i < l.size(); ++i) sessions += l[i][0].num() >= from;
            int feats_year = 0;
            for (auto &f : feats()) feats_year += feat_done(f) && pmap("feats", f.id).num() >= from;
            std::string s = L("Сыграно: ", "Played: ") + hms(played) + "\n" + L("Сессий: ", "Sessions: ") + std::to_string(sessions) + "\n" + L("Достижений лаунчера: ", "Launcher achievements: ") +
                            std::to_string(feats_year) + "\n" + L("Лучшая серия дней: ", "Best day streak: ") + std::to_string(streak(true)) + "\n" + L("Уровень: ", "Level: ") + std::to_string(level_of(xp())) +
                            "\n\n" + (played > 36000 ? L("Манхэттен запомнит этот год.", "Manhattan will remember this year.") : L("Год только начинается.", "The year has only just begun."));
            show_info(L("Итоги ", "The year ") + std::to_string(v.tm_year + 1900), s);
        }));
    } else if (cat == "fun") {
        c.items.push_back(head(L("Ещё", "More")));
        c.items.push_back(ainfo(L("Совет Blackwatch на сегодня", "Blackwatch's advice for today"), ""));
        static const std::vector<std::pair<const char *, const char *>> advice = {
            {"Проверяй документы у всех. Даже у своих.", "Check everyone's papers. Even our own."}, {"Не стой под вертолётом.", "Don't stand under a helicopter."},
            {"Если охотник смотрит на тебя — уже поздно.", "If a hunter is looking at you, it's already too late."}, {"Детектор не врёт. Почти.", "The detector does not lie. Almost."},
            {"Держись подальше от водонапорных башен.", "Keep away from the water towers."}, {"Командир знает больше, чем говорит.", "The commander knows more than he says."},
            {"Не принимай пакеты от незнакомцев в капюшоне.", "Don't take parcels from strangers in hoods."}};
        c.items.back().help = pick(advice, (unsigned)(now_s() / 86400));
        c.items.back().value = upper(L("Наведите", "Point at it"));
        static const std::vector<std::pair<const char *, const char *>> facts = {
            {"Лаунчер рисует себя сам, без браузера: SDL3 и Dear ImGui.", "The launcher draws itself, with no browser: SDL3 and Dear ImGui."},
            {"Ролики играют прямо из архивов игры, ничего не распаковывая.", "The films play straight from the game's archives, unpacking nothing."},
            {"Звуки меню — настоящие звуки игры из boot_strap.p3d.", "The menu sounds are the game's own, from boot_strap.p3d."},
            {"Тексты архива читаются из ваших файлов, порт их не содержит.", "The archive's texts are read from your files; the port holds none."},
            {"В консоли (~) есть команды, которых нет в help.", "The console (~) has commands help does not list."}};
        Item fact = action("fact", L("Факт о порте", "A fact about the port"), L("Ещё", "Another"), [] { toast(pick(facts, (unsigned)rand())); });
        fact.help = pick(facts, (unsigned)(now_s() / 3600));
        c.items.push_back(fact);
        c.items.push_back(action("coin", L("Подбросить монетку", "Toss a coin"), L("Бросить", "Toss"), [] { toast(rand() % 2 ? L("Орёл", "Heads") : L("Решка", "Tails")); }));
        c.items.push_back(action("dice", L("Бросить кубик", "Roll a die"), L("Бросить", "Roll"), [] { toast(L("Выпало: ", "Rolled: ") + std::to_string(1 + rand() % 6)); }));
        c.items.push_back(action("creature", L("Имя для мутанта", "A name for a mutant"), L("Придумать", "Make one"), [] {
            static const char *a_ru[] = {"Ползучий", "Костяной", "Вопящий", "Слепой", "Багровый", "Многоглазый"}, *b_ru[] = {"жнец", "рой", "кокон", "мясник", "прыгун", "улей"};
            static const char *a_en[] = {"Creeping", "Bone", "Screaming", "Blind", "Crimson", "Many-eyed"}, *b_en[] = {"reaper", "swarm", "cocoon", "butcher", "leaper", "hive"};
            int i = rand() % 6, j = rand() % 6;
            toast(upper(std::string(ru() ? a_ru[i] : a_en[i]) + " " + (ru() ? b_ru[j] : b_en[j])));
        }));
        c.items.push_back(action("party", L("Праздник", "Party"), t("g.do"), [] {
            for (int i = 0; i < 120; ++i)
                g_sparks.push_back({X((rand() % 1000) / 1000.f), Y(0.05f) - (rand() % 300), (rand() % 100 - 50) * 0.002f * U, (0.03f + (rand() % 100) / 2000.f) * U, 0, 8, U * 0.004f, 2 + rand() % 4});
            sfx_pitch("ui_fe_main_select", 1.5f);
        }, L("Конфетти из клеток.", "Confetti made of cells.")));
        c.items.push_back(action("feed", L("Покормить биомассу", "Feed the biomass"), std::to_string(pint("petFed")), [] {
            bump("petFed");
            toast(L("Биомасса довольно булькает.", "The biomass gurgles contentedly."));
        }, L("Чем чаще кормите, тем веселее питомец.", "The more you feed it, the happier the pet.")));
    } else if (cat == "feats") {
        Item share = action("share", L("Скопировать список достижений", "Copy the achievements list"), L("Копировать", "Copy"), [] {
            std::string s = L("Достижения лаунчера PROTOTYPE: ", "PROTOTYPE launcher achievements: ") + std::to_string(feats_done()) + " / " + std::to_string(feats().size()) + "\n";
            for (auto &f : feats())
                if (feat_done(f)) s += "✓ " + feat_name(f) + "\n";
            ImGui::SetClipboardText(s.c_str());
            toast(L("Скопировано: можно отправить другу", "Copied: you can send it to a friend"), "ok");
        });
        share.detail_title = share.label;
        share.detail.push_back(L("Список полученных достижений в буфер обмена.", "The unlocked achievements to the clipboard."));
        c.items.insert(c.items.begin(), share);
        // Today's tasks above the achievements.
        quests_new_day();
        auto qs = today_quests();
        for (int i = (int)qs.size() - 1; i >= 0; --i) {
            const Quest *q = qs[(size_t)i];
            Item r;
            r.kind = Item::INFO;
            r.id = std::string("quest-") + q->id;
            bool done = !pmap("q.done", q->id).is_null();
            r.label = upper(ru() ? q->ru_ : q->en_);
            r.value = done ? "✓" : std::to_string(ImMin((int)pnum(q->counter), q->goal)) + " / " + std::to_string(q->goal);
            r.tone = done ? CREAM : ORANGE;
            r.detail_title = upper(L("Задание дня", "Daily task"));
            r.detail.push_back(std::string(ru() ? q->ru_ : q->en_) + L(". Награда: 30 опыта.", ". Reward: 30 XP."));
            c.items.insert(c.items.begin(), r);
        }
    } else if (cat == "about") {
        Item lv;
        lv.kind = Item::INFO;
        lv.id = "levels";
        lv.label = upper(L("Опыт и уровни", "XP and levels"));
        lv.detail_title = lv.label;
        lv.detail.push_back(L("Опыт идёт за минуты в игре, достижения (50), задания дня (30), ролики (5), записи архива (2) и треки (1). Уровень растёт всё медленнее.",
                              "XP comes from the minutes played, achievements (50), daily tasks (30), films (5), archive entries (2) and tracks (1). Each level takes longer."));
        c.items.push_back(lv);
    }
}

// ---------------------------------------------------------------- every second and every frame
void hundred_start_sound();
void hundred_second(float dt) {
    hundred_start_sound();
    quests_new_day();
    if (video_active() && !video_paused()) bump("filmSecs", dt);
    if (g_player.s && !g_player.ended && !g_player_id.empty()) bump("musicSecs", dt);
    long long open_now = now_s() - g_open_at;
    if (open_now > pnum("longestOpen")) setPF("longestOpen", Json((double)open_now));
    static long long played_counted = 0;  // the daily task's minutes of play
    long long today = played_today() / 60;
    if (today > played_counted) { if (played_counted) quest_bump("q.playMin", (double)(today - played_counted)); played_counted = today; }
    int lv = level_of(xp());
    if (lv > pint("level", 1)) {
        if (pint("level", 0)) toast(L("Новый уровень лаунчера: ", "A new launcher level: ") + std::to_string(lv), "ok");
        setPF("level", Json(lv));
    }
    timers_tick();
}
void hundred_first_frame() {
    // The launcher's own days in a row.
    std::string today = day_key(now_s()), last = pstr("lastOpenDay");
    if (last != today) {
        setPF("openStreak", Json(last == day_key(now_s() - 86400) ? pint("openStreak", 0) + 1 : 1));
        setPF("lastOpenDay", Json(today));
        setPF("tracksToday", Json(0));
    }
    // A random theme at start.
    if (on("randomTheme")) {
        static const char *th[] = {"red", "blue", "green", "amber", "violet", "cyan", "gold", "toxic", "sepia", "matrix"};
        setPF("theme", Json(th[rand() % 10]));
    }
    // Monday: last week's report.
    struct tm v = local_tm(now_s());
    if (v.tm_wday == 1 && pstr("weekReport") != today) {
        setPF("weekReport", Json(today));
        long long w = played_week(1);
        if (w > 0) toast(L("Прошлая неделя: ", "Last week: ") + hms(w) + L(" в игре.", " played."), "ok");
    }
}
void hundred_track_played() {
    quest_bump("q.track");
    bump("tracksToday");
    if (pnum("tracksToday") > pnum("mostTracksDay")) setPF("mostTracksDay", Json(pnum("tracksToday")));
}
// Over the main menu: the weather, the city.
void hundred_main() { weather(); }
void hundred_skyline() { skyline(); }
// The top band's clock: seconds, AM/PM, the date.
std::string hundred_clock(const struct tm &tmv, bool blink) {
    char b[48];
    std::string f = on("clock12") ? (on("clockSeconds") ? "%I:%M:%S %p" : "%I:%M %p") : (on("clockSeconds") ? "%H:%M:%S" : "%H:%M");
    if (on("clockDate")) f = (ru() ? "%d.%m  " : "%m/%d  ") + f;
    strftime(b, sizeof b, f.c_str(), &tmv);
    std::string s = b;
    if (blink && !on("clockSeconds")) {
        size_t c = s.rfind(':');
        if (c != std::string::npos) s[c] = ' ';
    }
    if (g_sw_start >= 0) s = "⏱ " + sw_text(stopwatch()) + "   " + s;
    if (g_pomo_until > 0) s = (g_pomo_break ? "☕ " : "● ") + mmss(ImMax(0.f, g_pomo_until - g_time)) + "   " + s;
    return s;
}

// ---------------------------------------------------------------- keys: undo, reset, the next picture, a random unread entry, quick themes
bool g_wall_next = false;
void hundred_keys() {
    ImGuiIO &io = ImGui::GetIO();
    if (io.KeyCtrl && rk(ImGuiKey_Z) && g_undo_set) {
        Json now = PF(g_undo_key);
        setPF(g_undo_key, g_undo_old);
        g_undo_old = now;
        toast(L("Отменено", "Undone"));
        return;
    }
    if (io.KeyCtrl || io.KeyAlt) return;
    if (rk(ImGuiKey_Period)) g_wall_next = true;
    if (rk(ImGuiKey_F9)) {
        static const char *th[] = {"red", "blue", "green", "amber", "violet", "cyan", "gold", "toxic", "sepia", "matrix", "mono", "thermal"};
        std::string cur = pstr("theme", "red");
        int i = 0;
        for (int k = 0; k < 12; ++k)
            if (cur == th[k]) i = k;
        remember_for_undo("theme");
        setPF("theme", Json(th[(i + 1) % 12]));
        set_in("themesTried", th[(i + 1) % 12], Json(1));
        osd(upper(L("Тема: ", "Theme: ")) + upper(th[(i + 1) % 12]));
    }
    if (rk(ImGuiKey_F8)) random_track();
}
void hundred_section_keys(Content &c, int &sel) {
    if (!free_input()) return;
    int n = (int)c.items.size();
    if (g_screen == "archive" && rk(ImGuiKey_U)) {
        std::vector<int> unread;
        for (int i = 0; i < n; ++i)
            if (!c.items[(size_t)i].id.empty() && c.items[(size_t)i].kind != Item::HEAD && pmap("read", c.items[(size_t)i].id).is_null()) unread.push_back(i);
        if (!unread.empty()) { sel = unread[(size_t)(rand() % unread.size())]; s_row(); }
        else toast(L("Здесь всё прочитано", "Everything here is read"));
    }
    if (g_screen == "settings" && sel >= 0 && sel < n && rk(ImGuiKey_R) && !ImGui::GetIO().KeyCtrl) {  // R: the row's default
        const std::string &id = c.items[(size_t)sel].id;
        if (!PF(id).is_null()) { remember_for_undo(id); setPF(id, Json()); toast(L("По умолчанию: ", "Default: ") + c.items[(size_t)sel].label); }
    }
}
void hundred_decorate(const std::string &screen, Content &c) {
    if (screen != "settings") return;
    for (auto &it : c.items)
        if (it.kind != Item::HEAD && !it.id.empty() && g_pf.kind == Json::Object && !PF(it.id).is_null() && it.tag.empty()) it.tag = L("изм.", "changed");
}
// The pet's extras: a hat in winter, asleep at night, happier when fed.
void hundred_pet(ImVec2 c, float r) {
    if (!on("pet", true)) return;
    int h = local_tm(now_s()).tm_hour;
    if (h < 6) gtext(U * 0.014f, c.x + r * 0.9f, c.y - r * 1.4f - sinf(g_time) * r * 0.2f, CREAM, "z z");
    std::string hol = on("holidays", true) ? holiday() : "";
    if (hol == "winter") {
        DL->AddTriangleFilled(ImVec2(c.x - r * 0.6f, c.y - r * 0.75f), ImVec2(c.x + r * 0.6f, c.y - r * 0.75f), ImVec2(c.x + r * 0.2f, c.y - r * 1.7f), col(rgba(200, 20, 30)));
        DL->AddRectFilled(ImVec2(c.x - r * 0.65f, c.y - r * 0.85f), ImVec2(c.x + r * 0.65f, c.y - r * 0.7f), col(CREAM));
        DL->AddCircleFilled(ImVec2(c.x + r * 0.2f, c.y - r * 1.7f), r * 0.12f, col(CREAM));
    }
    if (pint("petFed") >= 10) DL->AddBezierQuadratic(ImVec2(c.x - r * 0.3f, c.y + r * 0.25f), ImVec2(c.x, c.y + r * 0.45f), ImVec2(c.x + r * 0.3f, c.y + r * 0.25f), col(CREAM), ImMax(1.f, r * 0.08f));
}
bool pet_asleep() { return local_tm(now_s()).tm_hour < 6; }

std::string more_next_starred() {
    if (!on("starredOnly") || PF("favTracks").kind != Json::Object || PF("favTracks").o.empty()) return "";
    const auto &o = PF("favTracks").o;
    return o[(size_t)(rand() % o.size())].first;
}
void hundred_start_sound() {
    static bool done = false;
    if (done || ST["sounds"].str().empty()) return;
    done = true;
    if (on("startSound", true)) sfx("ui_fe_main_select");
}

// ---------------------------------------------------------------- the console's new commands
double calc_expr(const char *&p);
double calc_atom(const char *&p) {
    while (*p == ' ') ++p;
    if (*p == '(') { ++p; double v = calc_expr(p); while (*p == ' ') ++p; if (*p == ')') ++p; return v; }
    if (*p == '-') { ++p; return -calc_atom(p); }
    char *end;
    double v = strtod(p, &end);
    p = end;
    return v;
}
double calc_term(const char *&p) {
    double v = calc_atom(p);
    for (;;) {
        while (*p == ' ') ++p;
        if (*p == '*') { ++p; v *= calc_atom(p); }
        else if (*p == '/') { ++p; double d = calc_atom(p); v = d != 0 ? v / d : NAN; }
        else if (*p == '%') { ++p; double d = calc_atom(p); v = d != 0 ? fmod(v, d) : NAN; }
        else return v;
    }
}
double calc_expr(const char *&p) {
    double v = calc_term(p);
    for (;;) {
        while (*p == ' ') ++p;
        if (*p == '+') { ++p; v += calc_term(p); }
        else if (*p == '-') { ++p; v -= calc_term(p); }
        else return v;
    }
}
bool hundred_console(const std::string &cmd, const std::string &arg) {
    if (cmd == "calc" || cmd == "=") {
        const char *p = arg.c_str();
        double v = calc_expr(p);
        char b[64];
        snprintf(b, sizeof b, "%.10g", v);
        con(arg + " = " + b);
    } else if (cmd == "date") con(day_key(now_s()) + "  " + weekday_name(local_tm(now_s()).tm_wday));
    else if (cmd == "whoami") {
        con((ST["profile"]["name"].str().empty() ? L("агент без имени", "a nameless agent") : ST["profile"]["name"].str()) + "  ·  " + codename(hash32(ST["profile"]["name"].str())));
        con(L("уровень ", "level ") + std::to_string(level_of(xp())) + "  ·  " + std::to_string(feats_done()) + L(" достижений", " achievements"));
    } else if (cmd == "xp") con(std::to_string(xp()) + " XP, " + L("уровень ", "level ") + std::to_string(level_of(xp())) + L(", до следующего ", ", to the next ") + std::to_string(xp_for(level_of(xp()) + 1) - xp()));
    else if (cmd == "quests") {
        quests_new_day();
        for (auto *q : today_quests()) con((pmap("q.done", q->id).is_null() ? "[ ] " : "[x] ") + std::string(ru() ? q->ru_ : q->en_) + "  " + std::to_string((int)pnum(q->counter)) + "/" + std::to_string(q->goal));
    } else if (cmd == "themes") con("red blue green amber violet cyan mono thermal gold toxic sepia matrix custom auto");
    else if (cmd == "timer") {
        int m = atoi(arg.c_str());
        if (m <= 0) { con("timer <min> [text]"); return true; }
        std::string text = arg.find(' ') != std::string::npos ? arg.substr(arg.find(' ') + 1) : L("Время!", "Time!");
        g_reminders.push_back({g_time + m * 60.f, text});
        bump("remindUses");
        con(L("напомню через ", "reminding in ") + std::to_string(m) + L(" мин", " min"));
    } else if (cmd == "web") { modal(M_NONE); web_open(); }
    else if (cmd == "cinema") { modal(M_NONE); cinema_start("all"); }
    else if (cmd == "vis") { modal(M_NONE); vis_open(); }
    else if (cmd == "fortune") con(horoscope());
    else if (cmd == "coin") con(rand() % 2 ? L("орёл", "heads") : L("решка", "tails"));
    else if (cmd == "dice") con(std::to_string(1 + rand() % 6) + " " + std::to_string(1 + rand() % 6));
    else if (cmd == "rain") { setPF("rain", Json(!on("rain"))); con(on("rain") ? "rain on" : "rain off"); }
    else if (cmd == "matrix") { setPF("matrix", Json(!on("matrix"))); secret("matrix"); con(on("matrix") ? L("Проснись, Алекс…", "Wake up, Alex…") : "matrix off"); }
    else if (cmd == "zeus") { secret("zeus"); con(L("Объект «Зевс»: местонахождение неизвестно.", "Subject ZEUS: whereabouts unknown.")); }
    else return false;
    return true;
}
