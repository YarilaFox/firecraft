/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::refcounted::Trusted;
use crate::dom::bindings::reflector::DomGlobal;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::eventtarget::EventTarget;
use dom_struct::dom_struct;
use js::context::JSContext;

use crate::dom::bindings::codegen::Bindings::MediaSourceBinding::{MediaSourceMethods, ReadyState};
use crate::dom::bindings::error::{Error, ErrorResult, Fallible};
use crate::dom::bindings::str::DOMString;
use crate::dom::html::htmlmediaelement::HTMLMediaElement;
use crate::dom::media::sourcebuffer::SourceBuffer;
use crate::dom::media::sourcebufferlist::SourceBufferList;
use crate::dom::window::Window;
use js::rust::HandleObject;
use script_bindings::reflector::reflect_dom_object_with_proto;
use crate::dom::bindings::root::MutNullableDom;
use servo_media::{ServoMedia, SupportsMediaType};
use std::cell::Cell;
#[dom_struct]
pub(crate) struct MediaSource {
    eventtarget: EventTarget,
    state: Cell<ReadyState>,
    buffers: Dom<SourceBufferList>,
    element: MutNullableDom<HTMLMediaElement>,
}
impl MediaSource {
    pub(crate) fn element(&self) -> Option<DomRoot<HTMLMediaElement>> { self.element.get() }
    pub(crate) fn open(&self) -> bool {
        self.state.get() == ReadyState::Open
    }
    pub(crate) fn attach(&self, element: &HTMLMediaElement) -> ErrorResult {
        if self.state.get() != ReadyState::Closed {
            return Err(Error::InvalidState(None));
        }
        self.element.set(Some(element));
        self.state.set(ReadyState::Open);
        self.queue_event("sourceopen");
        Ok(())
    }
    pub(crate) fn detach(&self) {
        self.element.set(None);
        self.state.set(ReadyState::Closed);
        for buffer in self.buffers.buffers().borrow().iter() { buffer.detached(); }
        self.buffers.buffers().borrow_mut().clear();
        self.queue_event("sourceclose");
    }
    fn queue_event(&self, name: &'static str) {
        let this = Trusted::new(self);
        self.global()
            .task_manager()
            .media_element_task_source()
            .queue(task!(media_source_event: move |cx| {
                this.root().upcast::<EventTarget>().fire_event(cx, name.into());
            }));
    }
    pub(crate) fn contains(&self, buffer: &SourceBuffer) -> bool {
        self.buffers
            .buffers()
            .borrow()
            .iter()
            .any(|item| &**item == buffer)
    }
}
impl MediaSourceMethods<crate::DomTypeHolder> for MediaSource {
    fn Constructor(
        cx: &mut JSContext,
        window: &Window,
        proto: Option<HandleObject>,
    ) -> Fallible<DomRoot<Self>> {
        let buffers = SourceBufferList::new(cx, &window.global());
        Ok(reflect_dom_object_with_proto(
            cx,
            Box::new(Self {
                eventtarget: EventTarget::new_inherited(),
                state: Cell::new(ReadyState::Closed),
                buffers: Dom::from_ref(&buffers),
                element: Default::default(),
            }),
            window,
            proto,
        ))
    }
    fn ReadyState(&self) -> ReadyState {
        self.state.get()
    }
    fn SourceBuffers(&self) -> DomRoot<SourceBufferList> {
        self.buffers.as_rooted()
    }
    fn ActiveSourceBuffers(&self) -> DomRoot<SourceBufferList> {
        self.buffers.as_rooted()
    }
    fn IsTypeSupported(_global: &Window, mime: DOMString) -> bool {
        // Initial implementation accepts one multiplexed WebM byte stream only.
        let text = mime.str();
        let base = text.split(';').next().unwrap_or("").trim();
        matches!(base, "video/webm" | "audio/webm")
            && ServoMedia::get().can_play_type(&text) != SupportsMediaType::No
    }
    fn AddSourceBuffer(
        &self,
        cx: &mut JSContext,
        mime: DOMString,
    ) -> Fallible<DomRoot<SourceBuffer>> {
        if mime.is_empty() {
            return Err(Error::Type(c"Empty media type".into()));
        }
        if !Self::IsTypeSupported(self.global().as_window(), mime) {
            return Err(Error::NotSupported(None));
        }
        if !self.open() {
            return Err(Error::InvalidState(None));
        }
        if !self.buffers.buffers().borrow().is_empty() {
            return Err(Error::QuotaExceeded {
                quota: None,
                requested: None,
            });
        }
        let buffer = SourceBuffer::new(cx, &self.global(), self);
        self.buffers
            .buffers()
            .borrow_mut()
            .push(buffer.as_traced());
        self.buffers.changed(true);
        Ok(buffer)
    }
    fn RemoveSourceBuffer(&self, buffer: &SourceBuffer) -> ErrorResult {
        if !self.contains(buffer) {
            return Err(Error::NotFound(None));
        }
        // Replacing demuxer tracks is not implemented. Keep state intact on failure.
        Err(Error::NotSupported(None))
    }
    fn EndOfStream(&self) -> ErrorResult {
        if !self.open() || self.buffers.buffers().borrow().iter().any(|b| b.updating()) {
            return Err(Error::InvalidState(None));
        }
        self.element
            .get()
            .ok_or(Error::InvalidState(None))?
            .media_source_end()?;
        self.state.set(ReadyState::Ended);
        self.queue_event("sourceended");
        Ok(())
    }
    event_handler!(sourceopen, GetOnsourceopen, SetOnsourceopen);
    event_handler!(sourceended, GetOnsourceended, SetOnsourceended);
    event_handler!(sourceclose, GetOnsourceclose, SetOnsourceclose);
}
