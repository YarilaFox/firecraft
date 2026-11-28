//! Passive engine analysis. No page source, URLs, DOM or script values are retained.
use std::collections::HashMap;
use std::hash::Hash;
use std::time::{Duration, Instant};

/// Included by the shell so diagnostics identify the linked module precisely.
pub const ENGINE_INFO: &str = "FireCraft Engine: linked; source=Servo WebViewDelegate; metrics=load,head_parsed; phase_profiler=not_connected; mode=analysis_only";

#[derive(Clone, Copy, Debug)]
pub enum LoadEvent {
    Started,
    HeadParsed,
    Complete,
    Stopped,
}

#[derive(Debug)]
pub struct LoadReport {
    pub elapsed: Duration,
    pub head_elapsed: Option<Duration>,
    pub slow_load: bool,
}

/// Bounded, per-WebView measurement; timing is a symptom, not proof of a JS bottleneck.
pub struct Engine<K> {
    loads: HashMap<K, (Instant, Option<Duration>)>,
}
impl<K: Eq + Hash> Default for Engine<K> {
    fn default() -> Self {
        Self {
            loads: HashMap::new(),
        }
    }
}
impl<K: Eq + Hash> Engine<K> {
    pub fn observe(&mut self, key: K, event: LoadEvent, now: Instant) -> Option<LoadReport> {
        match event {
            LoadEvent::Started => {
                // Fail open if monitoring capacity is exhausted; never block navigation.
                if self.loads.contains_key(&key) || self.loads.len() < 256 {
                    self.loads.insert(key, (now, None));
                }
                None
            },
            LoadEvent::HeadParsed => {
                if let Some((start, head)) = self.loads.get_mut(&key) {
                    *head = Some(now.saturating_duration_since(*start));
                }
                None
            },
            LoadEvent::Stopped => {
                self.loads.remove(&key);
                None
            },
            LoadEvent::Complete => self.loads.remove(&key).map(|(start, head)| {
                let elapsed = now.saturating_duration_since(start);
                LoadReport {
                    elapsed,
                    head_elapsed: head,
                    slow_load: elapsed >= Duration::from_secs(3),
                }
            }),
        }
    }
    pub fn forget(&mut self, key: &K) {
        self.loads.remove(key);
    }
}

/// Only analysis is enabled until a concrete optimization has an equivalence
/// contract, regression coverage, a guarded Servo hook and rollback support.
#[derive(Clone, Copy)]
pub enum Optimization {
    RewriteJavaScript,
    ChangeScheduling,
    AnalysisOnly,
}
pub fn permitted(operation: Optimization) -> bool {
    matches!(operation, Optimization::AnalysisOnly)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn independent_navigation_restart_stop_and_close() {
        let mut engine = Engine::default();
        let t = Instant::now();
        engine.observe(1, LoadEvent::Started, t);
        engine.observe(2, LoadEvent::Started, t);
        engine.observe(1, LoadEvent::Started, t + Duration::from_secs(2));
        engine.observe(1, LoadEvent::HeadParsed, t + Duration::from_secs(3));
        let r = engine
            .observe(1, LoadEvent::Complete, t + Duration::from_secs(4))
            .unwrap();
        assert_eq!(r.elapsed, Duration::from_secs(2));
        assert_eq!(r.head_elapsed, Some(Duration::from_secs(1)));
        assert!(!r.slow_load);
        engine.observe(2, LoadEvent::Stopped, t);
        assert!(engine.observe(2, LoadEvent::Complete, t).is_none());
        engine.observe(3, LoadEvent::Started, t);
        engine.forget(&3);
        assert!(engine.observe(3, LoadEvent::Complete, t).is_none());
        assert!(!permitted(Optimization::RewriteJavaScript));
        assert!(!permitted(Optimization::ChangeScheduling));
    }
    #[test]
    fn bounded_and_slow() {
        let mut engine = Engine::default();
        let t = Instant::now();
        for k in 0..300 {
            engine.observe(k, LoadEvent::Started, t);
        }
        assert_eq!(engine.loads.len(), 256);
        assert!(
            engine
                .observe(0, LoadEvent::Complete, t + Duration::from_secs(3))
                .unwrap()
                .slow_load
        );
        assert!(engine.observe(299, LoadEvent::Complete, t).is_none());
    }
}
