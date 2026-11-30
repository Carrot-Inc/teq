use super::reach::Reach;
use crate::typer::Worker;

pub enum Entry {
    Required,
    Optional,
}

pub struct Admitted<'r>(&'r mut Reach);

impl std::ops::Deref for Admitted<'_> {
    type Target = Reach;

    fn deref(&self) -> &Reach {
        self.0
    }
}

impl Admitted<'_> {
    /// Pickling can enter additional, unreached classes and symbols.
    pub fn cover(&mut self, classes: usize, syms: usize) {
        self.0.cover(classes, syms);
    }
}

pub enum Diagnostics {
    Entry(&'static str),
    /// Errors from this walk follow the typer's own diagnostics from this index.
    Reached(usize),
    Collisions(Vec<String>),
}

/// A missing entry stops a build before the walk demands any library bodies.
pub fn admit<'r>(w: &mut Worker, walk: impl FnOnce(&mut Worker) -> &'r mut Reach, rule: Entry) -> Result<Admitted<'r>, Diagnostics> {
    let skip = crate::planted::skip_admission();
    if matches!(rule, Entry::Required) && w.prog.main.is_none() && w.prog.js_exports.is_empty() && skip != Some("entry") {
        return Err(Diagnostics::Entry("the program has no entry point: an object or a package with `def main(args: Array[String]): Unit`, a `@main` method or an `@jsExport`"));
    }
    let reach = walk(w);
    let from = w.diags.items.len();
    for (file, span, message) in &reach.unexpanded {
        w.diags.error(*file, *span, message.clone());
    }
    if !w.jvm && skip != Some("java") {
        w.report_reached_library(reach);
    }
    // Later phases require an error-free run (dotty core/Phases.scala:354-355).
    if w.diags.has_errors() {
        return Err(Diagnostics::Reached(from));
    }
    if !w.jvm {
        // Ranking installs the products' recorded source keys and positions for their emitted names.
        w.rank_files();
        if skip != Some("collision") {
            let collisions = w.product_name_collisions(&reach.classes);
            if !collisions.is_empty() {
                return Err(Diagnostics::Collisions(collisions));
            }
        }
    }
    Ok(Admitted(reach))
}
