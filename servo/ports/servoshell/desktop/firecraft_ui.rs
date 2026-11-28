/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Native browser chrome. All navigation uses the existing Servo command queue.
use egui::{Color32, Context, Id, Key, Modifiers, Rect, RichText, Vec2};
use crate::running_app_state::{RunningAppState, UserInterfaceCommand as Command};
use crate::window::{ServoShellWindow, TopLevelWebViewCreationRequest};

const SHORTCUTS: &[(&str, &str, &str)] = &[
    ("▶", "YouTube", "https://www.youtube.com"),
    ("T", "Twitch", "https://www.twitch.tv"),
    ("M", "Minecraft", "https://www.minecraft.net"),
    ("●", "GitHub", "https://github.com"),
    ("F", "Foxes", "https://foxes.my"),
    ("F", "Foxes.Yarila", "https://foxes.my"),
    ("M", "Gmail", "https://mail.google.com"),
    ("◎", "Maps", "https://maps.google.com"),
    ("W", "Craft Wiki", "https://craft.wiki"),
    ("S", "SVG Viewer", "https://www.svgviewer.dev"),
];

pub(super) struct BrowserChrome {
    pub viewport: Rect,
    sidebar: Option<usize>,
    settings: bool,
    bookmarks: Vec<(String, String)>,
    history: Vec<(String, String)>,
    search: String,
    bookmark_bar: bool,
    last_visit: Option<(servo::WebViewId, String)>,
    overlay: Vec<Rect>,
    start: bool,
}

impl Default for BrowserChrome {
    fn default() -> Self {
        let saved = std::fs::read(Self::storage_path()).ok()
            .and_then(|bytes| serde_json::from_slice::<serde_json::Value>(&bytes).ok());
        let entries = |key: &str| saved.as_ref().and_then(|v| v[key].as_array()).map(|rows| {
            rows.iter().filter_map(|r| Some((r[0].as_str()?.into(), r[1].as_str()?.into()))).collect()
        }).unwrap_or_default();
        Self { viewport: Rect::NOTHING, sidebar: None, settings: false,
            bookmarks: entries("bookmarks"), history: entries("history"), search: String::new(),
            bookmark_bar: saved.as_ref().and_then(|v| v["bookmark_bar"].as_bool()).unwrap_or(true),
            last_visit: None, overlay: vec![], start: true }
    }
}

impl BrowserChrome {
    fn storage_path() -> std::path::PathBuf {
        // Keep the profile alongside the application, without touching other browsers.
        std::env::current_exe().unwrap_or_default().with_file_name("firecraft-profile.json")
    }

    fn save(&self) {
        let value = serde_json::json!({"bookmarks": self.bookmarks,
            "history": self.history, "bookmark_bar": self.bookmark_bar});
        if let Ok(bytes) = serde_json::to_vec_pretty(&value) {
            if let Err(error) = std::fs::write(Self::storage_path(), bytes) {
                log::warn!("Could not save FireCraft profile: {error}");
            }
        }
    }

    pub fn captures(&self, x: f32, y: f32) -> bool {
        self.start || !self.viewport.contains(egui::pos2(x, y)) ||
            self.overlay.iter().any(|r| r.contains(egui::pos2(x, y)))
    }

    pub fn is_start(&self, window: &ServoShellWindow) -> bool {
        window.active_webview().and_then(|w| w.url())
            .is_some_and(|url| url.as_str() == "servo:newtab" || url.as_str() == "about:blank")
    }

    fn go(window: &ServoShellWindow, dirty: &mut bool, target: String) {
        *dirty = false;
        window.queue_user_interface_command(Command::Go(target));
    }

    pub fn draw(&mut self, root: &mut egui::Ui, state: &RunningAppState,
        window: &ServoShellWindow, location: &mut String, dirty: &mut bool,
        back: bool, forward: bool, fullscreen: bool,
        favicons: &std::collections::HashMap<servo::WebViewId, (egui::TextureHandle, egui::load::SizedTexture)>) {
        let ctx = root.ctx().clone();
        self.overlay.clear();
        self.start = self.is_start(window);
        ctx.set_visuals(egui::Visuals::dark());
        ctx.global_style_mut(|style| {
            style.visuals.panel_fill = Color32::from_rgb(42, 36, 57);
            style.visuals.window_fill = Color32::from_rgb(25, 23, 29);
            style.visuals.selection.bg_fill = Color32::from_rgb(87, 62, 119);
            style.visuals.widgets.active.bg_stroke.color = Color32::from_rgb(186, 153, 255);
            style.spacing.item_spacing = Vec2::new(5.0, 5.0);
            style.visuals.widgets.inactive.corner_radius = 12.into();
            style.visuals.widgets.hovered.corner_radius = 12.into();
            style.visuals.widgets.active.corner_radius = 12.into();
            style.visuals.text_edit_bg_color = Some(Color32::from_rgb(25, 23, 31));
        });
        if let Some(webview) = window.active_webview() {
            if let Some(url) = webview.url() {
                let visit = (webview.id(), url.to_string());
                if self.last_visit.as_ref() != Some(&visit) {
                    *dirty = false;
                    *location = if self.start { String::new() } else { url.to_string() };
                    if !self.start {
                        self.history.retain(|(_, u)| u != url.as_str());
                        self.history.insert(0, (webview.page_title().unwrap_or_else(|| url.to_string()), url.to_string()));
                        self.history.truncate(200);
                        self.save();
                    }
                    self.last_visit = Some(visit);
                }
            }
        }
        if fullscreen { return; }
        if ctx.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::T)) {
            window.queue_user_interface_command(Command::NewWebView);
        }
        if ctx.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::W)) {
            if let Some(w) = window.active_webview() { window.queue_user_interface_command(Command::CloseWebView(w.id())); }
        }
        egui::Panel::top("firecraft-tabs").frame(egui::Frame::new()
            .fill(Color32::from_rgb(48, 40, 63)).inner_margin(5.0)).show_inside(root, |ui| {
            egui::ScrollArea::horizontal().show(ui, |ui| { ui.horizontal(|ui| {
                ui.label(RichText::new("◈").color(Color32::from_rgb(255, 166, 59)));
                for (_, webview) in window.webviews() {
                    let active = window.active_webview().as_ref() == Some(&webview);
                    let title = if webview.url().is_some_and(|u| u.as_str() == "servo:newtab") {
                        "Новая вкладка".into()
                    } else { webview.page_title().unwrap_or_else(|| "Загрузка…".into()) };
                    egui::Frame::new().fill(if active { Color32::from_rgb(25, 23, 31) } else { Color32::TRANSPARENT })
                        .stroke(egui::Stroke::new(1.0_f32, if active { Color32::from_rgb(199, 128, 88) } else { Color32::TRANSPARENT }))
                        .corner_radius(14).inner_margin(3.0).show(ui, |ui| { ui.horizontal(|ui| {
                            if let Some((_, favicon)) = favicons.get(&webview.id()) {
                                ui.add(egui::Image::from_texture(*favicon).fit_to_exact_size(Vec2::splat(16.0)));
                            }
                            let short: String = title.chars().take(25).collect();
                            if ui.add_sized([138.0, 20.0], egui::Button::new(short).frame(false)).on_hover_text(&title).clicked() {
                                *dirty = false; window.activate_webview(webview.id());
                            }
                            if ui.small_button("×").on_hover_text("Закрыть вкладку").clicked() {
                                window.queue_user_interface_command(Command::CloseWebView(webview.id()));
                            }
                        }); });
                }
                if ui.button("＋").on_hover_text("Новая вкладка · Ctrl+T").clicked() { window.queue_user_interface_command(Command::NewWebView); }
            }); });
        });
        egui::Panel::top("firecraft-navigation").frame(egui::Frame::new().fill(Color32::from_rgb(42, 36, 57)).inner_margin(egui::vec2(6.0, 4.0))).show_inside(root, |ui| { ui.horizontal(|ui| {
            if ui.button("◧").on_hover_text("Боковая панель").clicked() { self.sidebar = if self.sidebar.is_some() { None } else { Some(0) }; }
            if ui.add_enabled(back, egui::Button::new("←")).on_hover_text("Назад").clicked() { *dirty = false; window.queue_user_interface_command(Command::Back); }
            if ui.add_enabled(forward, egui::Button::new("→")).on_hover_text("Вперёд").clicked() { *dirty = false; window.queue_user_interface_command(Command::Forward); }
            if ui.button("⟳").on_hover_text("Обновить").clicked() { *dirty = false; window.queue_user_interface_command(Command::Reload); }
            let width = (ui.available_width() - 90.0).max(80.0);
            let edit = ui.add_sized([width, 27.0], egui::TextEdit::singleline(location)
                .id(Id::new("location_input")).hint_text("Найдите в Google или введите адрес"));
            if edit.changed() { *dirty = true; }
            if ctx.input_mut(|i| i.consume_key(Modifiers::COMMAND, Key::L) || i.consume_key(Modifiers::ALT, Key::D)) { edit.request_focus(); }
            if edit.gained_focus() {
                if let Some(mut s) = egui::text_edit::TextEditState::load(&ctx, edit.id) {
                    s.cursor.set_char_range(Some(egui::text::CCursorRange::two(egui::text::CCursor::new(0), egui::text::CCursor::new(location.chars().count()))));
                    s.store(&ctx, edit.id);
                }
            }
            if edit.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)) { Self::go(window, dirty, location.clone()); }
            if edit.has_focus() && *dirty && !location.is_empty() {
                let text = location.clone();
                let response = egui::Area::new(Id::new("address-suggestions")).order(egui::Order::Foreground)
                    .fixed_pos(edit.rect.left_bottom()).show(&ctx, |ui| {
                        egui::Frame::popup(ui.style()).show(ui, |ui| {
                            ui.set_width(width - 15.0);
                            if ui.selectable_label(false, format!("⌕   {text} — Поиск в Google")).clicked() { Self::go(window, dirty, text.clone()); }
                            for (title, url) in self.history.iter().filter(|(t,u)| t.to_lowercase().contains(&text.to_lowercase()) || u.contains(&text)).take(6) {
                                if ui.selectable_label(false, format!("◷   {title}   {url}")).clicked() { Self::go(window, dirty, url.clone()); }
                            }
                        });
                    });
                self.overlay.push(response.response.rect);
            }
            if ui.button("☆").on_hover_text("Добавить закладку").clicked() {
                if let Some(w) = window.active_webview() { if let Some(url) = w.url() {
                    if !self.start && !self.bookmarks.iter().any(|(_, u)| u == url.as_str()) {
                        self.bookmarks.push((w.page_title().unwrap_or_else(|| url.to_string()), url.to_string())); self.save();
                    }
                } }
            }
            let menu = ui.menu_button("☰", |ui| {
                ui.set_min_width(235.0); ui.strong("FireCraft"); ui.separator();
                if ui.button("Новая вкладка                     Ctrl+T").clicked() { window.queue_user_interface_command(Command::NewWebView); ui.close(); }
                if ui.button("Новое окно                         Ctrl+N").clicked() { window.queue_user_interface_command(Command::NewWindow(TopLevelWebViewCreationRequest::WithUrl(url::Url::parse("servo:newtab").unwrap()))); ui.close(); }
                ui.separator();
                for (i, name) in ["Закладки", "Журнал", "Быстрый доступ"].iter().enumerate() {
                    if ui.button(*name).clicked() { self.sidebar = Some(i); ui.close(); }
                }
                ui.separator();
                if ui.button("Настройки").clicked() { self.settings = true; ui.close(); }
                if ui.button("Выход").clicked() { state.schedule_exit(); }
                ui.min_rect()
            });
            if let Some(inner) = menu.inner { self.overlay.push(inner); }
        }); });
        if self.bookmark_bar && self.start && !self.bookmarks.is_empty() {
            egui::Panel::top("bookmark-bar").show_inside(root, |ui| { ui.horizontal(|ui| {
                if self.bookmarks.is_empty() { ui.small("☆ Закладки"); }
                for (title, url) in &self.bookmarks {
                    if ui.small_button(title.chars().take(20).collect::<String>()).on_hover_text(url).clicked() { Self::go(window, dirty, url.clone()); }
                }
            }); });
        }
        egui::Panel::left("sidebar-rail").exact_size(32.0).show_inside(root, |ui| {
            for (i, (icon, name)) in [("☆", "Закладки"), ("◷", "Журнал"), ("▦", "Быстрый доступ")].iter().enumerate() {
                if ui.add_sized([24.0, 28.0], egui::Button::new(*icon).frame(false)).on_hover_text(*name).clicked() { self.sidebar = if self.sidebar == Some(i) { None } else { Some(i) }; }
            }
            ui.with_layout(egui::Layout::bottom_up(egui::Align::Center), |ui| {
                if ui.button("⚙").on_hover_text("Настройки").clicked() { self.settings = true; }
            });
        });
        if let Some(kind) = self.sidebar {
            egui::Panel::left("sidebar-content").exact_size(245.0).show_inside(root, |ui| {
                ui.horizontal(|ui| { ui.strong(["Закладки", "Журнал", "Быстрый доступ"][kind]); if ui.small_button("×").clicked() { self.sidebar = None; } });
                ui.separator();
                egui::ScrollArea::vertical().show(ui, |ui| {
                    let entries = if kind == 0 { self.bookmarks.clone() } else if kind == 1 { self.history.clone() } else { SHORTCUTS.iter().map(|(_,n,u)| (n.to_string(),u.to_string())).collect() };
                    if entries.is_empty() { ui.label(if kind == 0 { "Нажмите ☆ рядом с адресом, чтобы сохранить страницу." } else { "Посещённые страницы появятся здесь." }); }
                    for (title, url) in entries {
                        ui.horizontal(|ui| {
                            if ui.add_sized([195.0, 28.0], egui::Button::new(title.chars().take(27).collect::<String>()).frame(false)).on_hover_text(&url).clicked() { Self::go(window, dirty, url.clone()); }
                            if kind == 0 && ui.small_button("×").on_hover_text("Удалить закладку").clicked() { self.bookmarks.retain(|(_,u)| u != &url); self.save(); }
                        });
                    }
                });
            });
        }
        if self.settings {
            let mut open = true;
            let shown = egui::Window::new("Настройки FireCraft").open(&mut open).default_width(370.0).show(&ctx, |ui| {
                ui.heading("Интерфейс");
                if ui.checkbox(&mut self.bookmark_bar, "Показывать панель закладок").changed() { self.save(); }
                ui.separator(); ui.label("Поиск: Google"); ui.label("Стартовая страница: FireCraft");
                ui.label("Движок веб-страниц: Servo");
                ui.small("Закладки и история сохраняются в локальном профиле FireCraft.");
            });
            if let Some(shown) = shown { self.overlay.push(shown.response.rect); }
            self.settings = open;
        }
    }

    pub fn draw_start(&mut self, ctx: &Context, window: &ServoShellWindow, dirty: &mut bool) {
        if !self.start { return; }
        let rect = self.viewport;
        let painter = ctx.layer_painter(egui::LayerId::background());
        painter.rect_filled(rect, 0, Color32::from_rgb(30, 6, 59));
        let width = (rect.width() - 32.0).clamp(120.0, 680.0);
        egui::Area::new(Id::new("firecraft-start")).order(egui::Order::Middle)
            .fixed_pos(egui::pos2(rect.center().x - width/2.0, rect.top() + rect.height()*0.14))
            .show(&ctx, |ui| {
                ui.set_width(width);
                ui.vertical_centered(|ui| {
                    ui.horizontal(|ui| {
                        ui.add_space((width - 110.0) / 2.0);
                        ui.label(RichText::new("FireCraft").size(27.0).strong().color(Color32::WHITE));
                    });
                    ui.add_space(48.0);
                    let edit = egui::Frame::new().fill(Color32::from_rgb(36, 36, 40)).corner_radius(24).inner_margin(egui::vec2(14.0, 10.0)).show(ui, |ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("G").size(20.0).strong().color(Color32::WHITE));
                            ui.add_sized([width - 65.0, 22.0], egui::TextEdit::singleline(&mut self.search).frame(egui::Frame::NONE).hint_text("Найдите в Google или введите адрес"))
                        }).inner
                    }).inner;
                    if edit.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)) && !self.search.trim().is_empty() { Self::go(window, dirty, std::mem::take(&mut self.search)); }
                    ui.add_space(50.0);
                    ui.horizontal(|ui| {
                        let tile = (width - 9.0*5.0)/10.0;
                        for (icon, name, url) in SHORTCUTS {
                            ui.vertical(|ui| {
                                ui.set_width(tile);
                                let response = ui.add_sized([tile, 52.0], egui::Button::new(RichText::new(*icon).size(20.0)).fill(Color32::from_rgb(43, 31, 56)).corner_radius(10)).on_hover_text(*url);
                                if response.clicked() { Self::go(window, dirty, url.to_string()); }
                                ui.label(RichText::new(*name).size(10.0).color(Color32::WHITE));
                            });
                        }
                    });
                });
            });
    }
}
