/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

enum ReadyState { "closed", "open", "ended" };
[Exposed=Window, Pref="media_source_enabled"]
interface MediaSource : EventTarget {
  [Throws] constructor();
  readonly attribute ReadyState readyState;
  [SameObject] readonly attribute SourceBufferList sourceBuffers;
  [SameObject] readonly attribute SourceBufferList activeSourceBuffers;
  [Throws] SourceBuffer addSourceBuffer(DOMString type);
  [Throws] undefined removeSourceBuffer(SourceBuffer sourceBuffer);
  [Throws] undefined endOfStream();
  static boolean isTypeSupported(DOMString type);
  attribute EventHandler onsourceopen;
  attribute EventHandler onsourceended;
  attribute EventHandler onsourceclose;
};
