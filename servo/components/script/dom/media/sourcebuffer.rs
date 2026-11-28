/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::refcounted::Trusted;
use crate::dom::bindings::reflector::DomGlobal;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::eventtarget::EventTarget;
use crate::dom::globalscope::GlobalScope;
use dom_struct::dom_struct;
use js::context::JSContext;
use script_bindings::reflector::reflect_dom_object;

use crate::dom::bindings::codegen::Bindings::HTMLMediaElementBinding::HTMLMediaElementMethods;
use crate::dom::bindings::codegen::Bindings::SourceBufferBinding::SourceBufferMethods;
use crate::dom::bindings::codegen::UnionTypes::ArrayBufferViewOrArrayBuffer;
use crate::dom::bindings::error::{Error, ErrorResult};
use crate::dom::bindings::num::Finite;
use crate::dom::media::mediasource::MediaSource;
use crate::dom::timeranges::{TimeRanges, TimeRangesContainer};
use script_bindings::buffer_source::get_buffer_source_copy;
use std::cell::Cell;
#[dom_struct]
pub(crate) struct SourceBuffer {
    eventtarget: EventTarget,
    source: Dom<MediaSource>,
    updating: Cell<bool>,
    generation: Cell<u64>,
}
impl SourceBuffer {
    pub(crate) fn detached(&self) { self.generation.set(self.generation.get().wrapping_add(1)); self.updating.set(false); }
    pub(crate) fn new(
        cx: &mut JSContext,
        global: &GlobalScope,
        source: &MediaSource,
    ) -> DomRoot<Self> {
        reflect_dom_object(
            cx,
            Box::new(Self {
                eventtarget: EventTarget::new_inherited(),
                source: Dom::from_ref(source),
                updating: Cell::new(false),
                generation: Cell::new(0),
            }),
            global,
        )
    }
    pub(crate) fn updating(&self) -> bool {
        self.updating.get()
    }
    fn check(&self) -> ErrorResult {
        if !self.source.open() || !self.source.contains(self) || self.updating.get() {
            return Err(Error::InvalidState(None));
        }
        Ok(())
    }
}
impl SourceBufferMethods<crate::DomTypeHolder> for SourceBuffer {
    fn Updating(&self) -> bool {
        self.updating.get()
    }
    fn Buffered(&self, cx: &mut JSContext) -> DomRoot<TimeRanges> {
        if let Some(element) = self.source.element() {
            return element.Buffered(cx);
        }
        TimeRanges::new(
            cx,
            self.global().as_window(),
            TimeRangesContainer::default(),
        )
    }
    fn AppendBuffer(&self, data: ArrayBufferViewOrArrayBuffer) -> ErrorResult {
        self.check()?;
        let bytes = get_buffer_source_copy((&data).into());
        if bytes.len() > 16 * 1024 * 1024 {
            return Err(Error::QuotaExceeded {
                quota: None,
                requested: None,
            });
        }
        self.updating.set(true);
        let generation = self.generation.get();
        let this = Trusted::new(self);
        self.global().task_manager().media_element_task_source().queue(task!(append_media_source: move |cx| {
            let this = this.root();
            if generation != this.generation.get() || !this.source.contains(&this) { return; }
            this.upcast::<EventTarget>().fire_event(cx, "updatestart".into());
            if generation != this.generation.get() { return; }
            let result = this.source.element().ok_or(Error::InvalidState(None)).and_then(|e| e.media_source_append(bytes));
            this.updating.set(false);
            this.upcast::<EventTarget>().fire_event(cx, if result.is_ok() { "update".into() } else { atom!("error") });
            this.upcast::<EventTarget>().fire_event(cx, "updateend".into());
        }));
        Ok(())
    }
    fn Abort(&self) -> ErrorResult {
        if !self.source.open() || !self.source.contains(self) {
            return Err(Error::InvalidState(None));
        }
        // Parser reset cannot be implemented by cancelling a queued Rust closure.
        Err(Error::NotSupported(None))
    }
    fn Remove(&self, _start: Finite<f64>, _end: f64) -> ErrorResult {
        self.check()?;
        Err(Error::NotSupported(None))
    }
    event_handler!(updatestart, GetOnupdatestart, SetOnupdatestart);
    event_handler!(update, GetOnupdate, SetOnupdate);
    event_handler!(updateend, GetOnupdateend, SetOnupdateend);
    event_handler!(error, GetOnerror, SetOnerror);
    event_handler!(abort, GetOnabort, SetOnabort);
}
