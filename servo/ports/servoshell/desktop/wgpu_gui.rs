use egui::{ViewportId, ViewportOutput};
use winit::{event_loop::ActiveEventLoop, window::Window};

/// wgpu presents the shell; Servo remains on its offscreen OpenGL context.
/// The temporary CPU image bridge intentionally makes no zero-copy claim.
pub(super) struct WgpuGui {
    pub egui_ctx: egui::Context,
    pub egui_winit: egui_winit::State,
    instance: wgpu::Instance,
    window: std::sync::Arc<Window>,
    surface: wgpu::Surface<'static>,
    device: wgpu::Device,
    queue: wgpu::Queue,
    renderer: egui_wgpu::Renderer,
    config: wgpu::SurfaceConfiguration,
    viewport_info: egui::ViewportInfo,
    shapes: Vec<egui::epaint::ClippedShape>,
    delta: egui::TexturesDelta,
    scale: f32,
}
impl WgpuGui {
    pub fn new(event_loop: &ActiveEventLoop, window: &std::sync::Arc<Window>) -> Self {
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
        // Surface owns an Arc, keeping native handles alive until the GPU surface is dropped.
        let surface = instance
            .create_surface(window.clone())
            .expect("wgpu surface");
        let adapter = pollster::block_on(instance.request_adapter(&wgpu::RequestAdapterOptions {
            compatible_surface: Some(&surface),
            ..Default::default()
        }))
        .expect("wgpu adapter");
        let (device, queue) =
            pollster::block_on(adapter.request_device(&wgpu::DeviceDescriptor::default()))
                .expect("wgpu device");
        let size = window.inner_size();
        let mut config = surface
            .get_default_config(&adapter, size.width.max(1), size.height.max(1))
            .expect("surface configuration");
        // egui expects gamma-space output for its color blending.
        config.format = surface
            .get_capabilities(&adapter)
            .formats
            .into_iter()
            .find(|f| !f.is_srgb())
            .unwrap_or(config.format);
        surface.configure(&device, &config);
        let renderer = egui_wgpu::Renderer::new(&device, config.format, Default::default());
        let egui_ctx = egui::Context::default();
        let egui_winit = egui_winit::State::new(
            egui_ctx.clone(),
            ViewportId::ROOT,
            event_loop,
            None,
            event_loop.system_theme(),
            Some(device.limits().max_texture_dimension_2d as usize),
        );
        log::info!(
            "FireCraft UI: egui-wgpu; Servo: WebRender/OpenGL; composition: CPU RGBA bridge"
        );
        Self {
            egui_ctx,
            egui_winit,
            instance,
            window: window.clone(),
            surface,
            device,
            queue,
            renderer,
            config,
            viewport_info: Default::default(),
            shapes: vec![],
            delta: Default::default(),
            scale: 1.0,
        }
    }
    pub fn on_window_event(
        &mut self,
        window: &Window,
        event: &winit::event::WindowEvent,
    ) -> egui_winit::EventResponse {
        self.egui_winit.on_window_event(window, event)
    }
    pub fn run(&mut self, window: &Window, ui: impl FnMut(&mut egui::Ui)) {
        let input = self.egui_winit.take_egui_input(window);
        let output = self.egui_ctx.run_ui(input, ui);
        self.egui_winit
            .handle_platform_output(window, output.platform_output);
        for (_, ViewportOutput { commands, .. }) in output.viewport_output {
            let mut actions = Default::default();
            egui_winit::process_viewport_commands(
                &self.egui_ctx,
                &mut self.viewport_info,
                commands,
                window,
                &mut actions,
            );
        }
        self.shapes = output.shapes;
        self.delta.append(output.textures_delta);
        self.scale = output.pixels_per_point;
    }
    pub fn paint(&mut self, window: &Window) {
        let size = window.inner_size();
        if size.width == 0 || size.height == 0 {
            return;
        }
        if (self.config.width, self.config.height) != (size.width, size.height) {
            self.config.width = size.width;
            self.config.height = size.height;
            self.surface.configure(&self.device, &self.config);
        }
        let frame = match self.surface.get_current_texture() {
            wgpu::CurrentSurfaceTexture::Success(frame) => frame,
            wgpu::CurrentSurfaceTexture::Suboptimal(frame) => {
                window.request_redraw();
                frame
            },
            wgpu::CurrentSurfaceTexture::Occluded => return,
            wgpu::CurrentSurfaceTexture::Timeout => {
                window.request_redraw();
                return;
            },
            wgpu::CurrentSurfaceTexture::Lost => {
                self.surface = self
                    .instance
                    .create_surface(self.window.clone())
                    .expect("recreate surface");
                self.surface.configure(&self.device, &self.config);
                window.request_redraw();
                return;
            },
            error => {
                log::warn!("wgpu surface: {error:?}");
                self.surface.configure(&self.device, &self.config);
                window.request_redraw();
                return;
            },
        };
        let started = std::time::Instant::now();
        for (id, delta) in &self.delta.set {
            self.renderer
                .update_texture(&self.device, &self.queue, *id, delta);
        }
        self.delta.set.clear();
        let jobs = self
            .egui_ctx
            .tessellate(self.shapes.clone(), self.scale);
        let screen = egui_wgpu::ScreenDescriptor {
            size_in_pixels: [size.width, size.height],
            pixels_per_point: self.scale,
        };
        let mut encoder = self.device.create_command_encoder(&Default::default());
        let buffers =
            self.renderer
                .update_buffers(&self.device, &self.queue, &mut encoder, &jobs, &screen);
        let view = frame.texture.create_view(&Default::default());
        {
            let pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: &view,
                    resolve_target: None,
                    depth_slice: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Clear(wgpu::Color::BLACK),
                        store: wgpu::StoreOp::Store,
                    },
                })],
                ..Default::default()
            });
            self.renderer
                .render(&mut pass.forget_lifetime(), &jobs, &screen);
        }
        self.queue
            .submit(buffers.into_iter().chain([encoder.finish()]));
        frame.present();
        log::debug!(
            "FireCraft wgpu upload, encode, submit and present CPU time: {:.3} ms",
            started.elapsed().as_secs_f64() * 1000.0
        );
        for id in self.delta.free.drain(..) {
            self.renderer.free_texture(&id);
        }
    }
}
