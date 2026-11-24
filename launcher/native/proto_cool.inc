// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: the Web (the Web of Intrigue's targets as a web to fly
// over), the music visualiser (the playing track's own spectrum), the cinema (every film in a row)
// and the Blackwatch terminal at start (included by proto.cpp after proto_games.inc).

bool g_left();
bool g_right();
bool g_up();
bool g_down();
bool g_ok();

// ---------------------------------------------------------------- the cinema: every film, one after another
std::deque<std::function<void()>> g_cinema;
int g_cinema_n = 0, g_cinema_at = 0;
void cinema_title() {
    g_film.title = upper(L("Кинотеатр ", "Cinema ")) + std::to_string(g_cinema_at) + " / " + std::to_string(g_cinema_n) + "  ·  " + g_film.title;
}
void cinema_start(const std::string &from) {  // "chronicle" first, then the Web of Intrigue (or only one of them)
    g_cinema.clear();
    for (const char *cat : {"chronicle", "woi"}) {
        if (from == "woi" && !strcmp(cat, "chronicle")) continue;
        Content c = archive(cat);
        for (auto &it : c.items)
            if (it.run && it.value.find("▶") != std::string::npos) g_cinema.push_back(it.run);
    }
    g_cinema_n = (int)g_cinema.size(), g_cinema_at = 0;
    if (g_cinema.empty()) { toast(L("Роликов нет: выберите папку игры.", "No films: choose the game folder."), "bad"); return; }
    auto first = g_cinema.front();
    g_cinema.pop_front();
    ++g_cinema_at;
    first();
    if (video_active()) cinema_title();
    bump("cinemaRuns");
}
bool more_cinema_next() {  // a film ended: the next one, if the cinema runs
    if (g_cinema.empty()) return false;
    more_film_close();
    auto next = g_cinema.front();
    g_cinema.pop_front();
    ++g_cinema_at;
    next();
    if (!video_active()) return false;
    cinema_title();
    g_film.end_at = -1;
    return true;
}
void more_cinema_stop() { g_cinema.clear(); }

// ---------------------------------------------------------------- the Web: the targets as a spider's web
struct WebNode { ImVec2 p; int id; std::string row, name, memory; bool film; };
std::vector<WebNode> g_web;
std::vector<std::pair<int, int>> g_web_edges;
int g_web_sel = 0;
ImVec2 g_web_pan(0, 0), g_web_pan_to(0, 0);
float g_web_zoom = 1, g_web_zoom_to = 1;
void web_build() {
    g_web.clear();
    g_web_edges.clear();
    const Json &nodes = LORE["woi"];
    int n = (int)nodes.size();
    // Rings of 6, 12, 18... nodes around the centre (Alex), each a little turned.
    int ring = 0, in_ring = 0, cap = 6, first_of_ring = 0;
    std::vector<int> ring_start, ring_size;
    for (int i = 0; i < n; ++i) {
        if (in_ring == cap) { ring_start.push_back(first_of_ring); ring_size.push_back(cap); ++ring; in_ring = 0; first_of_ring = i; cap += 6; }
        float r = 0.16f + 0.13f * ring, a = (in_ring + 0.5f * (ring % 2)) / cap * 6.2831853f - 1.5708f;
        WebNode w;
        w.p = ImVec2(cosf(a) * r, sinf(a) * r);
        w.id = nodes[(size_t)i]["id"].integer();
        char id[24];
        snprintf(id, sizeof id, "woi-%03d", w.id);
        w.row = id;
        w.name = nodes[(size_t)i]["name"].str();
        w.memory = nodes[(size_t)i]["memory"].size() ? nodes[(size_t)i]["memory"][0].str() : "";
        w.film = !nodes[(size_t)i]["video"].str().empty();
        g_web.push_back(w);
        ++in_ring;
    }
    ring_start.push_back(first_of_ring), ring_size.push_back(in_ring);
    // The threads: around each ring, and from each node to the nearest of the ring inside.
    for (size_t k = 0; k < ring_start.size(); ++k) {
        int s = ring_start[k], m = ring_size[k];
        for (int i = 0; i < m; ++i) g_web_edges.push_back({s + i, s + (i + 1) % m});
        if (k == 0) continue;
        int ps = ring_start[k - 1], pm = ring_size[k - 1];
        for (int i = 0; i < m; ++i) {
            int best = ps;
            float bd = 1e9f;
            for (int j = 0; j < pm; ++j) {
                ImVec2 a = g_web[(size_t)(s + i)].p, b = g_web[(size_t)(ps + j)].p;
                float d = (a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y);
                if (d < bd) bd = d, best = ps + j;
            }
            g_web_edges.push_back({s + i, best});
        }
    }
    for (int i = 0; i < ImMin(6, n); ++i) g_web_edges.push_back({-1, i});  // the centre
    g_web_sel = 0;
    g_web_pan = g_web_pan_to = ImVec2(0, 0);
    g_web_zoom = g_web_zoom_to = 1;
}
void web_open() {
    if (!LORE["woi"].size()) { toast(L("Цепь событий появится, когда будет выбрана папка игры.", "The Web of Intrigue appears once the game folder is set."), "bad"); return; }
    web_build();
    modal(M_WEB);
    bump("webOpens");
    quest_bump("q.web", 1);
}
void web_play(const WebNode &w) {
    Content c = archive("woi");
    for (auto &it : c.items)
        if (it.id == w.row) {
            set_in("read", w.row, Json((double)now_s()));
            if (it.run) { modal(M_NONE); it.run(); }
            else toast(L("У этой цели нет ролика.", "This target has no film."));
            return;
        }
}
void web_modal() {
    ImGuiIO &io = ImGui::GetIO();
    float S0 = ImMin(W_, H_) * 0.5f;
    ImVec2 c(X(0.5f) + g_web_pan.x, Y(0.52f) + g_web_pan.y);
    auto at = [&](const ImVec2 &p) { return ImVec2(c.x + p.x * S0 * g_web_zoom, c.y + p.y * S0 * g_web_zoom); };
    // Input: the wheel zooms, a drag pans, the arrows go to the nearest target that way, Enter plays.
    if (io.MouseWheel != 0) g_web_zoom_to = ImClamp(g_web_zoom_to * (io.MouseWheel > 0 ? 1.15f : 1 / 1.15f), 0.6f, 4.f);
    if (ImGui::IsMouseDragging(0, 4)) { g_web_pan_to.x += io.MouseDelta.x; g_web_pan_to.y += io.MouseDelta.y; }
    if (rk(ImGuiKey_Equal, true) || rk(ImGuiKey_KeypadAdd, true) || rk(ImGuiKey_GamepadR1, true)) g_web_zoom_to = ImMin(4.f, g_web_zoom_to * 1.15f);
    if (rk(ImGuiKey_Minus, true) || rk(ImGuiKey_KeypadSubtract, true) || rk(ImGuiKey_GamepadL1, true)) g_web_zoom_to = ImMax(0.6f, g_web_zoom_to / 1.15f);
    g_web_zoom += (g_web_zoom_to - g_web_zoom) * (1 - expf(-g_dt * 10));
    g_web_pan.x += (g_web_pan_to.x - g_web_pan.x) * (1 - expf(-g_dt * 10));
    g_web_pan.y += (g_web_pan_to.y - g_web_pan.y) * (1 - expf(-g_dt * 10));
    int n = (int)g_web.size();
    if (!n) { modal(M_NONE); return; }
    ImVec2 dir(0, 0);
    if (g_left()) dir = ImVec2(-1, 0);
    if (g_right()) dir = ImVec2(1, 0);
    if (g_up()) dir = ImVec2(0, -1);
    if (g_down()) dir = ImVec2(0, 1);
    if (dir.x || dir.y) {
        ImVec2 from = g_web[(size_t)g_web_sel].p;
        int best = -1;
        float bs = 1e9f;
        for (int i = 0; i < n; ++i) {
            if (i == g_web_sel) continue;
            ImVec2 d(g_web[(size_t)i].p.x - from.x, g_web[(size_t)i].p.y - from.y);
            float along = d.x * dir.x + d.y * dir.y, side = fabsf(d.x * dir.y - d.y * dir.x);
            if (along <= 0.01f) continue;
            float score = along + side * 2.5f;
            if (score < bs) bs = score, best = i;
        }
        if (best >= 0) { g_web_sel = best; s_row(); }
        // Keep it in view.
        ImVec2 p = at(g_web[(size_t)g_web_sel].p);
        if (p.x < X(0.15f)) g_web_pan_to.x += X(0.15f) - p.x;
        if (p.x > X(0.85f)) g_web_pan_to.x -= p.x - X(0.85f);
        if (p.y < Y(0.15f)) g_web_pan_to.y += Y(0.15f) - p.y;
        if (p.y > Y(0.8f)) g_web_pan_to.y -= p.y - Y(0.8f);
    }
    // The picture.
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(2, 0, 1), 0.96f));
    for (float y = 0; y < H_; y += ImMax(2.f, H_ / 300)) DL->AddRectFilled(ImVec2(0, y), ImVec2(W_, y + 1), col(rgba(90, 0, 4), 0.06f));
    ImVec2 centre = at(ImVec2(0, 0));
    for (auto &e : g_web_edges) {
        ImVec2 a = e.first < 0 ? centre : at(g_web[(size_t)e.first].p), b = at(g_web[(size_t)e.second].p);
        bool lit = (e.first == g_web_sel || e.second == g_web_sel);
        DL->AddLine(a, b, col(lit ? ORANGE : RED_LINE, lit ? 0.9f : 0.35f), ImMax(1.f, H_ / (lit ? 500 : 900)));
        if (!calm()) {  // a spark running along each thread
            float t = fmodf(g_time * 0.4f + (e.second * 0.137f), 1.f);
            DL->AddCircleFilled(ImVec2(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t), ImMax(1.f, U * 0.0018f), col(RED, 0.6f));
        }
    }
    // The centre: the subject.
    float cr = U * 0.03f * g_web_zoom * (1 + 0.05f * sinf(g_time * 2));
    DL->AddCircleFilled(centre, cr, col(rgba(90, 0, 6)));
    DL->AddCircle(centre, cr, col(RED), 32, ImMax(1.f, U * 0.003f));
    std::string zeus = upper(L("Объект «Зевс»", "Subject ZEUS"));
    gtext(U * 0.016f, centre.x - tw(U * 0.016f, zeus) / 2, centre.y + cr * 1.2f, CREAM, zeus);
    int hover = -1;
    for (int i = 0; i < n; ++i) {
        const WebNode &w = g_web[(size_t)i];
        ImVec2 p = at(w.p);
        bool read = !pmap("read", w.row).is_null(), seen = !pmap("watched", w.row).is_null(), sel = i == g_web_sel;
        float r = U * (0.006f + (seen ? 0.003f : 0)) * ImMin(g_web_zoom, 2.f) * (sel ? 1.6f : 1.f);
        if (ImGui::IsMouseHoveringRect(ImVec2(p.x - r * 2, p.y - r * 2), ImVec2(p.x + r * 2, p.y + r * 2))) hover = i;
        ImVec4 cc = seen ? ORANGE : read ? RED : RED_DIM;
        if (sel) DL->AddCircle(p, r * 2.2f, col(CREAM, 0.6f + 0.4f * sinf(g_time * 6)), 24, ImMax(1.f, U * 0.002f));
        DL->AddCircleFilled(p, r, col(cc));
        if (w.film) DL->AddCircle(p, r * 1.4f, col(cc, 0.6f), 16, 1);
        if (g_web_zoom > 1.8f || sel) {
            char num[8];
            snprintf(num, sizeof num, "%03d", w.id);
            gtext(U * 0.011f, p.x + r * 1.6f, p.y - U * 0.007f, sel ? CREAM : QUIET, num);
        }
    }
    if (hover >= 0) {
        if (mouse_moved()) g_web_sel = hover;
        if (ImGui::IsMouseReleased(0) && !ImGui::IsMouseDragging(0, 4)) web_play(g_web[(size_t)hover]);
    }
    // The selected target's card.
    const WebNode &w = g_web[(size_t)g_web_sel];
    ImRect card(ImVec2(X(0.03f), Y(0.72f)), ImVec2(X(0.45f), Y(0.9f)));
    DL->AddRectFilled(card.Min, card.Max, col(rgba(8, 0, 1), 0.92f));
    brackets(card, U * 0.014f, RED_LINE);
    char num[16];
    snprintf(num, sizeof num, "#%03d  ", w.id);
    float pad = U * 0.015f;
    gtext(U * 0.024f, card.Min.x + pad, card.Min.y + pad * 0.6f, ORANGE, num + upper(w.name), true, card.GetWidth() - pad * 2);
    DL->PushClipRect(card.Min, card.Max, true);
    gpara(U * 0.018f, card.Min.x + pad, card.Min.y + pad * 0.6f + U * 0.035f, card.GetWidth() - pad * 2, BODY_TEXT, w.memory.empty() ? t("woiNoMemory") : w.memory, 1.35f);
    DL->PopClipRect();
    int read = 0, seen = 0;
    for (auto &x : g_web) read += !pmap("read", x.row).is_null(), seen += !pmap("watched", x.row).is_null();
    std::string head_ = upper(L("Паутина · Цепь событий", "The Web · Web of Intrigue")), stat = upper(L("Прочитано ", "Read ")) + std::to_string(read) + " / " + std::to_string(n) + "   " +
                                                                                                 upper(L("Поглощено ", "Consumed ")) + std::to_string(seen);
    gtext(U * 0.03f, X(0.03f), Y(0.04f), RED, head_, true);
    gtext(U * 0.016f, X(0.03f), Y(0.04f) + U * 0.042f, ORANGE, stat);
    gtext(U * 0.015f, X(0.55f), Y(0.93f), RED_DIM, upper(L("Стрелки — к соседней цели · колесо/+/- — масштаб · перетаскивание — сдвиг · Enter — ролик · Esc — выйти",
                                                         "Arrows — the next target · wheel/+/- — zoom · drag — pan · Enter — film · Esc — leave")),
          false, X(0.43f));
    if (g_ok()) web_play(w);
    if (rk(ImGuiKey_Escape) || rk(ImGuiKey_GamepadFaceRight) || ImGui::IsMouseClicked(1)) { s_back(); modal(M_NONE); }
}

// ---------------------------------------------------------------- the visualiser: the playing track's spectrum
float g_vis_bands[48] = {}, g_vis_peaks[48] = {};
int g_vis_style = 0;
void vis_spectrum(const Track &tr, float *out, int bands) {
    for (int b = 0; b < bands; ++b) out[b] = 0;
    if (!tr.s || !tr.wav || !tr.second || tr.gain <= 0) return;
    const int N = 1024;
    float rate = tr.second / 4.f;  // 16-bit stereo
    int queued = SDL_GetAudioStreamQueued(tr.s);
    long long pos = (long long)tr.pos - (queued > 0 ? queued : 0);
    if (pos < 0) pos += tr.len;
    pos -= pos % 4;
    if (pos + N * 4 > (long long)tr.len) pos = ImMax(0LL, (long long)tr.len - N * 4);
    static float x[N];
    for (int i = 0; i < N; ++i) {
        Sint16 l = 0, r = 0;
        if (pos + i * 4 + 4 <= (long long)tr.len) { memcpy(&l, tr.wav + pos + i * 4, 2); memcpy(&r, tr.wav + pos + i * 4 + 2, 2); }
        float hann = 0.5f - 0.5f * cosf(6.2831853f * i / (N - 1));
        x[i] = (l + r) / 65536.f * hann;
    }
    for (int b = 0; b < bands; ++b) {  // Goertzel at log-spaced frequencies, 40 Hz to 14 kHz
        float f = 40.f * powf(14000.f / 40.f, (b + 0.5f) / bands);
        float k = 2 * cosf(6.2831853f * f / rate), s1 = 0, s2 = 0;
        for (int i = 0; i < N; ++i) { float s = x[i] + k * s1 - s2; s2 = s1; s1 = s; }
        float p = s1 * s1 + s2 * s2 - k * s1 * s2;
        out[b] = ImClamp(log10f(1 + sqrtf(ImMax(0.f, p)) * 0.8f) * 0.55f, 0.f, 1.f) * tr.gain / ImMax(0.05f, volume() * 0.62f);
    }
}
void vis_open() {
    if (!(g_player.s && !g_player.ended) && !g_menu.s) { toast(L("Сначала включите трек.", "Play a track first.")); return; }
    modal(M_VIS);
    bump("visOpens");
}
void vis_modal() {
    Track &tr = g_player.s && !g_player.ended ? g_player : g_menu;
    float now[48];
    vis_spectrum(tr, now, 48);
    for (int b = 0; b < 48; ++b) {
        g_vis_bands[b] += (now[b] - g_vis_bands[b]) * (now[b] > g_vis_bands[b] ? 0.6f : 0.15f);
        g_vis_peaks[b] = ImMax(g_vis_peaks[b] - g_dt * 0.35f, g_vis_bands[b]);
    }
    float bass = (g_vis_bands[0] + g_vis_bands[1] + g_vis_bands[2] + g_vis_bands[3]) / 4;
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(1, 0, 1)));
    if (Tex *glow = fe("glow2", true)) {
        float g = 0.4f + bass * (calm() ? 0.3f : 1.2f);
        image(glow, ImRect(ImVec2(X(0.2f), Y(0.1f)), ImVec2(X(0.8f), Y(0.9f))), ImVec4(1, 1, 1, ImClamp(g, 0.f, 1.f)));
    }
    ImVec2 c(X(0.5f), Y(0.48f));
    if (g_vis_style == 0) {  // mirrored bars
        float bw = X(0.8f) / 48, base = Y(0.62f);
        for (int b = 0; b < 48; ++b) {
            float h = g_vis_bands[b] * Y(0.42f), x = X(0.1f) + b * bw;
            DL->AddRectFilled(ImVec2(x + bw * 0.15f, base - h), ImVec2(x + bw * 0.85f, base), col(mix(RED, ORANGE, (float)b / 48)));
            DL->AddRectFilled(ImVec2(x + bw * 0.15f, base + 2), ImVec2(x + bw * 0.85f, base + 2 + h * 0.35f), col(RED, 0.18f));
            DL->AddRectFilled(ImVec2(x + bw * 0.15f, base - g_vis_peaks[b] * Y(0.42f) - 3), ImVec2(x + bw * 0.85f, base - g_vis_peaks[b] * Y(0.42f) - 1), col(CREAM, 0.8f));
        }
    } else if (g_vis_style == 1) {  // a ring, as the virus spreading
        float r0 = U * 0.12f * (1 + bass * (calm() ? 0.05f : 0.25f));
        for (int b = 0; b < 96; ++b) {
            int k = b < 48 ? b : 95 - b;
            float a = b / 96.f * 6.2831853f - 1.5708f + g_time * 0.05f, l = r0 + g_vis_bands[k] * U * 0.25f;
            DL->AddLine(ImVec2(c.x + cosf(a) * r0, c.y + sinf(a) * r0), ImVec2(c.x + cosf(a) * l, c.y + sinf(a) * l), col(mix(RED, ORANGE, g_vis_bands[k])), ImMax(2.f, U * 0.006f));
        }
        DL->AddCircle(c, r0, col(RED_LINE), 64, ImMax(1.f, U * 0.002f));
    } else {  // a wave line
        std::vector<ImVec2> pts;
        for (int b = 0; b < 48; ++b) pts.push_back(ImVec2(X(0.1f) + X(0.8f) * b / 47, c.y - g_vis_bands[b] * Y(0.3f) * sinf(g_time * 3 + b * 0.4f)));
        DL->AddPolyline(pts.data(), (int)pts.size(), col(ORANGE), ImMax(2.f, U * 0.004f));
        for (auto &p : pts) p.y = 2 * c.y - p.y;
        DL->AddPolyline(pts.data(), (int)pts.size(), col(RED, 0.6f), ImMax(1.f, U * 0.003f));
    }
    // The logo beats with the bass.
    float lw = X(0.22f) * (1 + bass * (calm() ? 0.02f : 0.12f)), lh = lw * 0.25f;
    if (g_vis_style == 1) logo(ImRect(ImVec2(c.x - lw / 2, c.y - lh / 2), ImVec2(c.x + lw / 2, c.y + lh / 2)), 0.9f);
    else logo(ImRect(ImVec2(X(0.5f) - lw / 2, Y(0.12f)), ImVec2(X(0.5f) + lw / 2, Y(0.12f) + lh)), 0.9f);
    std::string id = &tr == &g_player ? g_player_id : (V("menu_track").str().empty() ? "front_end_surround" : V("menu_track").str());
    float tot, at = track_seconds(tr, &tot), h = U * 0.026f;
    std::string title = track_title(track_info(id));
    gtext(h, X(0.5f) - tw(h, title) / 2, Y(0.78f), ORANGE, title, true);
    std::string tm = mmss(at) + " / " + mmss(tot);
    gtext(h * 0.8f, X(0.5f) - tw(h * 0.8f, tm) / 2, Y(0.78f) + h * 1.5f, RED, tm);
    gtext(U * 0.015f, X(0.03f), Y(0.95f), RED_DIM, upper(L("V / Tab — вид · N — следующий трек · ← → — перемотка · Esc — выйти", "V / Tab — style · N — next track · ← → — seek · Esc — leave")));
    if (rk(ImGuiKey_V) || rk(ImGuiKey_Tab) || rk(ImGuiKey_GamepadR1)) g_vis_style = (g_vis_style + 1) % 3;
    if (rk(ImGuiKey_N)) { std::string nx = next_track(g_player_id.empty() ? id : g_player_id); if (!nx.empty()) play_track(nx); }
    if (rk(ImGuiKey_LeftArrow, true)) track_seek(tr, at - 5);
    if (rk(ImGuiKey_RightArrow, true)) track_seek(tr, at + 5);
    if (rk(ImGuiKey_Escape) || rk(ImGuiKey_GamepadFaceRight) || ImGui::IsMouseClicked(1)) { s_back(); modal(M_NONE); }
}

// ---------------------------------------------------------------- the Blackwatch terminal at start
void boot_modal() {
    float age = g_time - g_modal_t0;
    std::string name = ST["profile"]["name"].str().empty() || on("streamer") ? L("НЕ ОПОЗНАН", "UNIDENTIFIED") : upper(ST["profile"]["name"].str());
    std::string lines[] = {
        "BLACKWATCH SECURE TERMINAL  v2.09  (c) 2009",
        L("ПРОВЕРКА ВИРУСНОЙ СИГНАТУРЫ ........ ", "CHECKING VIRAL SIGNATURE ........ ") + std::string(age > 1.0f ? L("ЧИСТО", "CLEAN") : ""),
        L("ЗАГРУЗКА ДОСЬЕ: ", "LOADING FILE: ") + name,
        L("КАРАНТИН МАНХЭТТЕНА ................ ", "MANHATTAN QUARANTINE .......... ") + std::string(age > 1.6f ? L("АКТИВЕН", "ACTIVE") : ""),
        L("ОБЪЕКТ «ЗЕВС» ...................... ", "SUBJECT ZEUS .................. ") + std::string(age > 2.0f ? L("НЕ ЗАДЕРЖАН", "AT LARGE") : ""),
        age > 2.4f ? L("ДОСТУП РАЗРЕШЁН.", "ACCESS GRANTED.") : "",
    };
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(0, 0, 0)));
    float h = U * 0.022f, y = Y(0.3f);
    for (int i = 0; i < 6; ++i) {
        float shown = (age - i * 0.4f) / 0.35f;
        if (shown <= 0 || lines[i].empty()) continue;
        std::string s = lines[i];
        size_t chars = (size_t)(ImClamp(shown, 0.f, 1.f) * s.size());
        while (chars < s.size() && ((unsigned char)s[chars] & 0xc0) == 0x80) ++chars;
        text(MONO, h / S, X(0.18f), y, col(i == 5 ? CREAM : ORANGE), s.substr(0, chars) + (shown < 1 && fmodf(g_time, 0.5f) < 0.25f ? "_" : ""));
        y += h * 1.6f;
    }
    if (age > 3.1f || ((rk(ImGuiKey_Escape) || rk(ImGuiKey_Enter) || rk(ImGuiKey_Space) || ImGui::IsMouseClicked(0) || rk(ImGuiKey_GamepadFaceDown)) && age > 0.15f)) modal(M_NONE);
}
