//! Each mode a command types a program in, entered through the functions the command itself calls: its inputs,
//! the typer's preparation and configuration, the run, how the attempt ended and what an accepted one is finished
//! with. A row reads the program only after its attempt was accepted and finished; an attempt that gave way is
//! typed again by one worker, as the command does, and the row says so. Every row runs at one worker and at eight.

use super::*;
use crate::Attempt;
use std::sync::atomic::{AtomicUsize, Ordering};

/// A row's files in a directory of their own under the system's temporary directory, removed when the row ends.
struct Scratch(PathBuf);

impl Scratch {
    fn new(name: &str, files: &[(&str, &str)]) -> Scratch {
        let dir = std::env::temp_dir().join(format!("teq-modes-{}-{}", std::process::id(), name));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).expect("the row's directory");
        for (file, text) in files {
            std::fs::write(dir.join(file), text).expect("the row's source");
        }
        Scratch(dir)
    }

    fn path(&self, file: &str) -> String {
        self.0.join(file).to_string_lossy().into_owned()
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Whether the program a row reads was published by the workers it asked for, or by one after they gave way.
#[derive(Debug, Clone, Copy, PartialEq)]
enum Published {
    AsAsked,
    GaveWayOneWorker,
}

const WORKERS: [usize; 2] = [1, 8];

fn words(line: &str, threads: usize) -> Vec<String> {
    line.split_whitespace().map(str::to_string).chain(["--threads".to_string(), threads.to_string()]).collect()
}

/// What a batch row reads of its accepted program.
struct Batch<'t, 'a> {
    typer: &'t mut Typer<'a>,
    opts: &'t Options,
    blocks_of: &'t [Vec<usize>],
    parse_errors: usize,
    published: Published,
}

/// The batch command's typing of `line` (`compiler check ...`, `compiler build ...`) with `threads` workers, through
/// to its publication, the environment's forced capture read by `forced` where given: `f` reads the accepted
/// program. An attempt that gave way is typed again by one worker.
fn batch<R>(line: &str, threads: usize, forced: Option<&dyn Fn() -> bool>, f: impl FnOnce(Batch) -> R) -> R {
    let (mut f, mut out) = (Some(f), None);
    if batch_attempt(line, threads, forced, Published::AsAsked, &mut |b| out = Some((f.take().expect("read once"))(b))) {
        return out.expect("the accepted program was read");
    }
    assert!(threads > 1, "{}: the attempt at one worker gave way", line);
    eprintln!("{} at {} workers: gave way: one worker", line, threads);
    assert!(batch_attempt(line, 1, forced, Published::GaveWayOneWorker, &mut |b| out = Some((f.take().expect("read once"))(b))), "{}: the attempt at one worker gave way", line);
    out.expect("the accepted program was read")
}

/// One attempt of `batch`: whether it was accepted, and `f` read it.
fn batch_attempt(line: &str, threads: usize, forced: Option<&dyn Fn() -> bool>, published: Published, f: &mut dyn FnMut(Batch)) -> bool {
    let opts = crate::parse_options_from(words(line, threads).into_iter());
    let (paths, roots, _) = crate::collect_program_paths_with_roots(&opts);
    let program = crate::read_program(&opts, paths, &roots).expect("the row's program");
    let mut interner = Interner::new();
    let mut diags = Diagnostics::default();
    let cp = crate::open_jars(&opts);
    let program_bytes: usize = program.iter().map(|f| f.text.len()).sum();
    let (mut files, mut asts, blocks_of, std, selected, scalajs_unlocked) = crate::parse_build(&opts, cp.as_ref(), program, &mut interner, &mut diags);
    let largest_unit = frontend::largest_unit_bytes(&files, &asts, &blocks_of);
    let (jar_files, jdk_file) = crate::jar_pseudo_files(&opts, &mut files, &mut asts);
    let asts = Asts::new(asts);
    let files = Sources::new(files);
    let (syntax_warnings, parse_errors) = crate::split_syntax_diagnostics(&mut diags);
    let mut typer = Typer::new(&asts, &files, &mut interner);
    crate::prepare_typer(&mut typer, &opts, syntax_warnings, parse_errors, program_bytes, largest_unit, std, &selected, &blocks_of, scalajs_unlocked, cp, jar_files, jdk_file);
    match forced {
        Some(forced) => crate::configure_typer_with(&mut typer, &opts, &asts, &files, forced),
        None => crate::configure_typer(&mut typer, &opts, &asts, &files),
    }
    typer.run();
    match crate::attempt_of(&typer, crate::types::take_worker_refused(), || None) {
        Attempt::Accepted => {}
        Attempt::GaveWay(_) => return false,
        other => panic!("{}: the attempt at {} workers ended {:?}", line, threads, other),
    }
    crate::finish_accepted(&mut typer, &opts);
    f(Batch { typer: &mut typer, opts: &opts, blocks_of: &blocks_of, parse_errors, published });
    true
}

/// What a session row reads of its accepted program and of its first answer.
struct Session<'t, 'a> {
    t: &'t mut Typer<'a>,
    report: Report,
    query_files: &'t crate::typer::index::Files,
    sources: &'t Sources,
    n_std: usize,
    published: Published,
}

/// A session of `compiler watch <line>` with `threads` workers: its first full build through to its answer, the
/// environment's forced capture read by `forced`. `f` reads the accepted program and the answer. An attempt that
/// gave way is typed again at once by one worker, as the session does.
fn session<R>(line: &str, threads: usize, forced: &dyn Fn() -> bool, f: impl FnOnce(Session) -> R) -> R {
    let (mut f, mut out) = (Some(f), None);
    let again = match session_attempt(line, threads, forced, None, Published::AsAsked, &mut |s| out = Some((f.take().expect("read once"))(s))) {
        Ok(()) => return out.expect("the accepted program was read"),
        Err(again) => again,
    };
    eprintln!("compiler watch {} at {} workers: gave way: one worker", line, threads);
    assert!(session_attempt(line, threads, forced, Some(&again), Published::GaveWayOneWorker, &mut |s| out = Some((f.take().expect("read once"))(s))).is_ok(), "{}: the attempt at one worker gave way", line);
    out.expect("the accepted program was read")
}

/// One full build of `session`: accepted and read by `f`, or the retry it gave way to.
fn session_attempt(line: &str, threads: usize, forced: &dyn Fn() -> bool, retry: Option<&Retry>, published: Published, f: &mut dyn FnMut(Session)) -> Result<(), Retry> {
    let requested = Instant::now();
    let opts = crate::parse_options_from(["compiler", "watch"].into_iter().map(str::to_string).chain(words(line, threads)));
    let target = session_target(&opts).expect("the row's target");
    let mut entries = Vec::new();
    let (_, unreadable, canon) = read_session_entries(&opts, &mut entries, &Overlays::default());
    let (cp, unreadable) = open_session_classpath(&opts, unreadable);
    assert_eq!(unreadable, None, "{}: the row's inputs", line);
    let (mut std_asts, mut syntax, mut interner, mut diags) = (Vec::new(), FxMap::default(), Interner::new(), Diagnostics::default());
    let (asts, sources, n_std, blocks_of, std, selected, scalajs_unlocked, program_bytes, largest_unit, jar_files, jdk_file) =
        parse_session_inputs(&opts, cp.as_ref(), &mut entries, &mut std_asts, &mut syntax, &canon, &mut interner, &mut diags);
    let query_files = session_query_files(&opts, &sources, &entries, n_std, &blocks_of);
    let unit_file = session_unit_files(&sources, &blocks_of);
    let mut t = Typer::new(&asts, &sources, &mut interner);
    prepare_session_typer(&mut t, &opts, &syntax, None, retry, 0, false, program_bytes, largest_unit, std, &selected, &blocks_of, scalajs_unlocked, cp, jar_files, jdk_file);
    configure_session_typer(&mut t, &opts, &target, &asts, &sources, forced);
    let start = attempt_start();
    t.run();
    let attempt = crate::attempt_of(&t, crate::types::take_worker_refused(), || products_changed_within(&t, 0));
    match &attempt {
        Attempt::Accepted => {}
        Attempt::GaveWay(_) if retry.is_none() => return Err(start.retry(&attempt, requested, requested.elapsed(), t.threads, Vec::new())),
        other => panic!("{}: the attempt at {} workers ended {:?}", line, threads, other),
    }
    finish_session_attempt(&mut t);
    let mut report = Report::default();
    let (mut written, mut cache, mut jvm_state, mut kept) = (FxMap::default(), emit::Cache::default(), JvmState::default(), None);
    answer_full_build(&mut t, &syntax, &canon, n_std, &sources, &asts, &target, &opts, &mut report, &mut written, &mut cache, &mut jvm_state, &unit_file, &mut kept);
    f(Session { t: &mut t, report, query_files: &query_files, sources: &sources, n_std, published });
    Ok(())
}

fn the_error_count(diagnostics: Option<&[String]>) -> usize {
    diagnostics.into_iter().flatten().filter(|d| d.contains("\"severity\":\"error\"")).count()
}

const TWO_MAINS: &str = "@main def first(): Unit = println(\"first\")\n@main def second(): Unit = println(\"second\")\nobject Use:\n  val n: Int = \"not a number\"\n";

const HELLO: &str = "object Main:\n  def main(args: Array[String]): Unit = println(\"hello \" + args.length)\n";

/// A batch check reports the type error and chooses an entry point among two `@main`s; a session's check
/// chooses none. A recovered syntax error leaves the other file typed and its error reported.
#[test]
fn a_batch_check_reports_what_a_session_check_does_not() {
    let dir = Scratch::new("batch-check", &[("Main.scala", TWO_MAINS), ("Broken.scala", "object Broken:\n  def f = )\n"), ("Typed.scala", "object Typed:\n  val k: Int = \"s\"\n")]);
    for threads in WORKERS {
        let batch_errors = on_deep_stack(|| {
            batch(&format!("compiler check {}", dir.path("Main.scala")), threads, None, |b| {
                let (shown, errors, _) = b.typer.report_diags();
                assert!(shown.contains("Required: Int"), "{}", shown);
                assert!(shown.contains("several entry points: "), "{}", shown);
                assert!(!b.typer.emits_bodies, "a check emits nothing");
                (errors, b.published)
            })
        });
        let session_errors = on_deep_stack(|| {
            session(&format!("--check {}", dir.path("Main.scala")), threads, &crate::typer::capture::forced, |s| {
                assert!(!s.report.ok());
                assert!(s.report.diagnostics().into_iter().flatten().any(|d| d.contains("Required: Int")), "{:?}", s.report.diagnostics());
                assert!(!s.report.diagnostics().into_iter().flatten().any(|d| d.contains("several entry points")), "{:?}", s.report.diagnostics());
                (the_error_count(s.report.diagnostics()), s.published)
            })
        });
        assert!(batch_errors.0 > session_errors.0, "at {} workers: the batch check's errors {:?}, the session's {:?}", threads, batch_errors, session_errors);
        on_deep_stack(|| {
            batch(&format!("compiler check {} {}", dir.path("Broken.scala"), dir.path("Typed.scala")), threads, None, |b| {
                assert!(b.parse_errors > 0, "the syntax error is reported");
                assert!(b.typer.recovered, "the recovered trees are typed");
                let (shown, errors, _) = b.typer.report_diags();
                assert!(errors >= 1 && shown.contains("Typed.scala"), "{}", shown);
            })
        });
    }
}

/// A batch JavaScript build and a JVM build type a program with an entry point and no error. WIRING CHECK beside
/// it: what the configuration sets for each.
#[test]
fn batch_builds_type_their_program() {
    let dir = Scratch::new("batch-builds", &[("Main.scala", HELLO)]);
    for threads in WORKERS {
        on_deep_stack(|| {
            batch(&format!("compiler build {} -o {}", dir.path("Main.scala"), dir.path("out.js")), threads, None, |b| {
                let (shown, errors, _) = b.typer.report_diags();
                assert_eq!(errors, 0, "{}", shown);
                assert!(b.typer.inline.outlines && b.typer.emits_bodies && b.typer.choose_entry, "wiring: a JavaScript build");
            })
        });
        on_deep_stack(|| {
            batch(&format!("compiler build --target jvm {} -o {}", dir.path("Main.scala"), dir.path("classes")), threads, None, |b| {
                let (shown, errors, _) = b.typer.report_diags();
                assert_eq!(errors, 0, "{}", shown);
                assert!(!b.typer.inline.outlines && b.typer.emits_bodies, "wiring: a JVM build");
            })
        });
    }
}

const LIBRARY: &str = "package lib\nobject Lib:\n  inline def twice(x: Int): Int = x + x\n  def plain(x: Int): Int = twice(x) + 1\n";

/// A product build's pickles hold the library's object, and the environment's forced capture is never read
/// where the products enable the capture.
#[test]
fn a_products_build_pickles_its_library_without_reading_the_environment() {
    let dir = Scratch::new("batch-products", &[("Lib.scala", LIBRARY)]);
    for threads in WORKERS {
        on_deep_stack(|| {
            let reads = AtomicUsize::new(0);
            let forced = || {
                reads.fetch_add(1, Ordering::Relaxed);
                false
            };
            batch(&format!("compiler check --products {} {}", dir.path("products"), dir.path("Lib.scala")), threads, Some(&forced), |b| {
                assert!(b.typer.prog.capture.is_some(), "the products capture the bodies");
                let written = crate::pickle_products(b.opts, b.typer);
                let names: Vec<String> = written.products.iter().map(|p| format!("{}.{}", p.package, p.name)).collect();
                assert!(names.iter().any(|n| n == "lib.Lib"), "{:?}", names);
            });
            assert_eq!(reads.load(Ordering::Relaxed), 0, "wiring: with products the environment's read is not made");
        });
    }
}

/// An analysis answers the program's API.
#[test]
fn an_analysis_answers_the_programs_api() {
    let dir = Scratch::new("batch-analysis", &[("Main.scala", HELLO)]);
    for threads in WORKERS {
        on_deep_stack(|| {
            batch(&format!("compiler check --analysis-version 2 {}", dir.path("Main.scala")), threads, None, |b| {
                let unit_file = crate::unit_files(b.typer.w.files.len(), b.blocks_of);
                let answer = crate::answer_check_analysis(b.opts, b.typer, None, &unit_file, None);
                assert!(answer.contains("Main"), "{}", answer);
            })
        });
    }
}

/// A capture the environment forces: the batch build and the session capture the bodies, the read made once, and
/// the finished capture holds no record outside the program.
#[test]
fn a_forced_capture_is_finished_with_no_orphan() {
    let dir = Scratch::new("forced", &[("Lib.scala", LIBRARY), ("Main.scala", "object Main:\n  def main(args: Array[String]): Unit = println(lib.Lib.twice(args.length))\n")]);
    for threads in WORKERS {
        on_deep_stack(|| {
            let reads = AtomicUsize::new(0);
            let forced = || {
                reads.fetch_add(1, Ordering::Relaxed);
                true
            };
            batch(&format!("compiler check {} {}", dir.path("Lib.scala"), dir.path("Main.scala")), threads, Some(&forced), |b| {
                let records = b.typer.prog.capture.as_deref().map(|c| c.records()).unwrap_or(0);
                assert!(records > 0, "the capture holds the bodies' records");
                assert_eq!(b.typer.capture_census_of().map(|c| c.orphans), Some(0));
            });
            assert_eq!(reads.load(Ordering::Relaxed), 1);
        });
        on_deep_stack(|| {
            let reads = AtomicUsize::new(0);
            let forced = || {
                reads.fetch_add(1, Ordering::Relaxed);
                true
            };
            session(&format!("--check {} {}", dir.path("Lib.scala"), dir.path("Main.scala")), threads, &forced, |s| {
                assert!(s.report.ok(), "{:?}", s.report.diagnostics());
                let records = s.t.prog.capture.as_deref().map(|c| c.records()).unwrap_or(0);
                assert!(records > 0, "the capture holds the bodies' records");
                assert_eq!(s.t.capture_census_of().map(|c| c.orphans), Some(0));
            });
            assert_eq!(reads.load(Ordering::Relaxed), 1);
        });
    }
}

/// A session's split JavaScript build writes its modules, a one-file build its script, and a JVM session the
/// entry point's classes.
#[test]
fn session_builds_write_their_outputs() {
    let dir = Scratch::new("session-builds", &[("Main.scala", HELLO)]);
    for threads in WORKERS {
        let split = dir.path(&format!("split-{}", threads));
        on_deep_stack(|| {
            session(&format!("--split {} {}", split, dir.path("Main.scala")), threads, &crate::typer::capture::forced, |s| {
                assert!(s.report.ok(), "{:?}", s.report.errors());
                assert!(!s.report.changed().is_empty(), "the modules written are named");
                assert!(std::fs::read_dir(&split).map_or(0, |d| d.count()) > 0, "the modules are in the directory");
            })
        });
        let file = dir.path(&format!("one-{}.js", threads));
        on_deep_stack(|| {
            session(&format!("-o {} {}", file, dir.path("Main.scala")), threads, &crate::typer::capture::forced, |s| {
                assert!(s.report.ok(), "{:?}", s.report.errors());
                assert_eq!(s.report.es_module(), Some(false), "a program that imports nothing is a script");
                assert!(std::fs::read_to_string(&file).is_ok_and(|text| text.contains("hello ")));
            })
        });
        let classes = dir.path(&format!("classes-{}", threads));
        on_deep_stack(|| {
            session(&format!("--target jvm -o {} {}", classes, dir.path("Main.scala")), threads, &crate::typer::capture::forced, |s| {
                assert!(s.report.ok(), "{:?} {:?}", s.report.errors(), s.report.diagnostics());
                assert!(std::path::Path::new(&classes).join("Main.class").exists(), "the entry point's class is written");
            })
        });
    }
}

const INDEXED: &str = "import scala.collection.mutable.ListBuffer\nobject Main:\n  def main(args: Array[String]): Unit = println(args.length)\n";

const QUOTED: &str = "import scala.quoted.*\nimport scala.collection.mutable.ListBuffer\nobject Main:\n  def lift(x: Expr[Int])(using Quotes): Expr[Int] = '{ $x + 1 }\n  def main(args: Array[String]): Unit = println(args.length)\n";

/// The language server's session: the references of a std method the program calls name its declaration at the
/// name in the std's document, hover answers in the program and at a selection in a std body, and the unused
/// import is a hint. Its types are kept for completion alone where nothing else records
/// them (WIRING CHECK beside it).
#[test]
fn an_index_session_answers_into_the_std() {
    let dir = Scratch::new("index", &[("Main.scala", INDEXED), ("Quoted.scala", QUOTED)]);
    for (file, types_only) in [("Main.scala", true), ("Quoted.scala", false)] {
        let path = dir.path(file);
        let text = std::fs::read_to_string(&path).expect("the row's source");
        let at = text.find("println").expect("the call") as u32;
        for threads in WORKERS {
            on_deep_stack(|| {
                session(&format!("--check --index {}", path), threads, &crate::typer::capture::forced, |s| {
                    assert_eq!(s.t.prog.types_only, types_only, "wiring: {}", file);
                    assert!(s.report.diagnostics().into_iter().flatten().any(|d| d.contains("ListBuffer") && d.contains("\"severity\":\"hint\"")), "{:?}", s.report.diagnostics());
                    let query = |line: String| crate::index::Query::parse(&line).expect("the query");
                    let files = s.query_files;
                    let program = files.paths[s.n_std].as_ref().expect("the program file's path");
                    let hover = s.t.on_thread(|w| w.index_query(&query(format!("hover {} {}", program.display(), at)), files));
                    assert!(format!("{:?}", hover.result).contains("println"), "{:?}", hover.result);
                    let references = s.t.on_thread(|w| w.index_query(&query(format!("references {} {} 1", program.display(), at)), files));
                    let (document, offset) = references.declared.expect("the references name their target's declaration");
                    let slot = files.paths[..s.n_std].iter().position(|p| p.as_ref() == Some(&document)).unwrap_or_else(|| panic!("{} is no std document", document.display()));
                    let there = &s.sources[slot].text[offset as usize..];
                    assert!(there.starts_with("println"), "the declaration is at the name: {}", there.lines().next().unwrap_or(""));
                    // A selection in a std body is known by its name's span, which the std's parse keeps for the
                    // index alone.
                    let prelude = (0..s.n_std).find(|&i| s.sources[i].path == "<std>/prelude.scala").expect("the prelude's slot");
                    let selected = s.sources[prelude].text.find("Iterator.tabulate").expect("a selection in a std body") + "Iterator.".len();
                    let document = files.paths[prelude].as_ref().expect("the prelude's document");
                    let in_std = s.t.on_thread(|w| w.index_query(&query(format!("hover {} {}", document.display(), selected)), files));
                    assert!(format!("{:?}", in_std.result).contains("tabulate"), "{:?}", in_std.result);
                    let _ = s.published;
                })
            });
        }
    }
}

/// An index session with a capture the environment forces: the capture is enabled before the index decides
/// whether the types are kept for completion alone, so the program's expressions keep their sources, which the
/// capture's records take their places from. WIRING CHECK after it.
#[test]
fn a_forced_capture_in_an_index_session_keeps_the_sources() {
    let dir = Scratch::new("index-forced", &[("Main.scala", INDEXED)]);
    for threads in WORKERS {
        on_deep_stack(|| {
            session(&format!("--check --index {}", dir.path("Main.scala")), threads, &|| true, |s| {
                let program = &s.t.prog;
                let placed = (0..program.exprs.len() as u32).filter(|&e| program.span_of(crate::tir::TExprId(e)).is_some_and(|(f, _)| f.0 as usize >= s.n_std)).count();
                assert!(placed > 0, "the program's expressions keep their sources");
                assert!(program.capture.is_some() && !program.types_only, "wiring: the capture's types are the index's");
                let _ = s.published;
            })
        });
    }
}

/// A full build whose eight workers' attempt gives way (a cycle of inferred signatures across files) is typed again
/// at once by one worker, from the record the session makes of the attempt, and answers as a session of one
/// worker does.
#[test]
fn a_full_build_that_gives_way_is_typed_again_by_one_worker() {
    let line = format!("--check {}", std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/workers/inferred_pairs").display());
    fn answer(s: &Session<'_, '_>) -> (bool, Option<Vec<String>>) {
        (s.report.ok(), s.report.diagnostics().map(<[String]>::to_vec))
    }
    let one = on_deep_stack(|| {
        session(&line, 1, &crate::typer::capture::forced, |s| {
            assert_eq!(s.published, Published::AsAsked);
            answer(&s)
        })
    });
    let retried = on_deep_stack(|| {
        session(&line, 8, &crate::typer::capture::forced, |s| {
            assert_eq!(s.published, Published::GaveWayOneWorker);
            assert_eq!(s.t.threads, 1, "the retry is one worker's");
            answer(&s)
        })
    });
    assert_eq!(retried, one, "the retried build answers as one worker's");
}

/// The two refusals of a session's target, in the words the command prints.
#[test]
fn a_session_without_a_target_is_refused() {
    let opts = |line: &str| crate::parse_options_from(line.split_whitespace().map(str::to_string));
    assert_eq!(session_target(&opts("compiler watch Main.scala")).err().as_deref(), Some("teq compiler watch needs --split dir, -o file, -o dir with --target jvm, or --check"));
    assert_eq!(session_target(&opts("compiler watch Main.scala --target jvm")).err().as_deref(), Some("teq compiler watch --target jvm needs -o dir, a directory of class files"));
    assert_eq!(session_target(&opts("compiler watch Main.scala --target jvm -o never.jar")).err().as_deref(), Some("teq compiler watch --target jvm needs -o dir, a directory of class files"));
    assert!(matches!(session_target(&opts("compiler watch Main.scala --check")), Ok(Target::Check)));
}

/// An attempt is published only where it went to its end: one whose merge was refused, or whose workers gave
/// way, is not.
#[test]
fn only_an_attempt_that_went_to_its_end_is_accepted() {
    let dir = Scratch::new("attempts", &[("Main.scala", HELLO)]);
    on_deep_stack(|| {
        batch(&format!("compiler check {}", dir.path("Main.scala")), 1, None, |b| {
            let w: &mut Worker = &mut b.typer.w;
            assert_eq!(crate::attempt_of(w, None, || None), Attempt::Accepted);
            assert_eq!(crate::attempt_of(w, Some("refused".to_string()), || None), Attempt::GaveWay("refused".to_string()));
            assert_eq!(crate::attempt_of(w, None, || Some("p".to_string())), Attempt::ProductsChanged("p".to_string()));
            w.merge_failed = true;
            assert_eq!(crate::attempt_of(w, None, || None), Attempt::MergeFailed);
            w.merge_failed = false;
        })
    });
}
