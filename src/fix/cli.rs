//! The command lines of `teq compiler fix` and `teq fix` (docs/CLI.md).

use super::config::{self, Conf};
use super::engine::{self, Job, Part, Setup};
use std::path::{Path, PathBuf};

/// `teq fix`'s own flags out of `args`.
pub struct Flags {
    pub check: bool,
    pub rules: Option<Vec<String>>,
    pub config: Option<String>,
    /// `--threads n`, compile's option, which both verbs hand to every job they type: its typing's workers, and the
    /// rules' (docs/FIX.md, "Patches, suppressions and rounds").
    pub threads: Option<usize>,
    /// `--jobs n`, `teq fix`'s: the jobs whose rounds run at once at most (docs/FIX.md, "Jobs side by side").
    pub jobs: Option<usize>,
    /// The rest, in order.
    pub rest: Vec<String>,
}

impl Flags {
    /// `--threads n` as a job's compiler options take it, last, so that it wins over a project's own.
    pub fn threads_args(&self) -> Vec<String> {
        self.threads.map(|n| vec!["--threads".to_string(), n.to_string()]).unwrap_or_default()
    }
}

/// `teq fix`'s own flags out of `args`: `--check`, `--rules A,B`, `--config <file>`, `--threads n` and, for the verb
/// (`teq compiler fix`'s program is one job), `--jobs n`.
pub fn flags(args: &[String], verb: bool) -> Result<Flags, String> {
    let (mut check, mut rules, mut config, mut threads, mut jobs) = (false, None, None, None, None);
    let mut rest = Vec::new();
    let count = |v: &str| v.parse::<usize>().ok().filter(|&n| n >= 1).ok_or_else(|| format!("--threads takes a number of workers from 1, not {}", v));
    let at_once = |v: &str| v.parse::<usize>().ok().filter(|&n| n >= 1).ok_or_else(|| format!("--jobs takes a number of jobs from 1, not {}", v));
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--check" => check = true,
            "--threads" => {
                let Some(v) = args.get(i + 1) else { return Err("--threads needs a value".to_string()) };
                threads = Some(count(v)?);
                i += 1;
            }
            a if a.starts_with("--threads=") => threads = Some(count(&a["--threads=".len()..])?),
            "--jobs" if verb => {
                let Some(v) = args.get(i + 1) else { return Err("--jobs needs a value".to_string()) };
                jobs = Some(at_once(v)?);
                i += 1;
            }
            a if verb && a.starts_with("--jobs=") => jobs = Some(at_once(&a["--jobs=".len()..])?),
            "--rules" | "--config" => {
                let Some(v) = args.get(i + 1) else { return Err(format!("{} needs a value", args[i])) };
                if args[i] == "--rules" {
                    rules = Some(v.split(',').map(|r| r.trim().to_string()).filter(|r| !r.is_empty()).collect());
                } else {
                    config = Some(v.clone());
                }
                i += 1;
            }
            a if a.starts_with("--rules=") => rules = Some(a["--rules=".len()..].split(',').map(|r| r.trim().to_string()).filter(|r| !r.is_empty()).collect()),
            a if a.starts_with("--config=") => config = Some(a["--config=".len()..].to_string()),
            _ => rest.push(args[i].clone()),
        }
        i += 1;
    }
    Ok(Flags { check, rules, config, threads, jobs, rest })
}

/// The configuration `--config` names, or `.scalafix.conf` in `dir` where there is one, or none; with the directory
/// its relative `file:` entries start from.
pub fn configuration(named: Option<&str>, dir: &Path) -> Result<(Conf, PathBuf), String> {
    let path = match named {
        Some(p) => PathBuf::from(p),
        None => {
            let p = dir.join(".scalafix.conf");
            if !p.exists() {
                return Ok((Conf::empty(".scalafix.conf"), dir.to_path_buf()));
            }
            p
        }
    };
    let conf = config::load(&path)?;
    let base = path.parent().map(Path::to_path_buf).filter(|p| !p.as_os_str().is_empty()).unwrap_or_else(|| PathBuf::from("."));
    // Absolute, so that a `file:` entry resolves beside the configuration after `teq fix` works from the build's root.
    let base = std::path::absolute(&base).unwrap_or(base);
    Ok((conf, base))
}

/// `teq compiler fix <inputs> [compiler options] [--check] [--rules A,B] [--config <file>]`: the rules over the
/// program the compiler's own options name, every file of it editable.
pub fn compiler_fix(args: &[String]) -> ! {
    if matches!(args.first().map(String::as_str), Some("--help" | "-h")) {
        println!("{}", USAGE);
        std::process::exit(0);
    }
    let flags = match flags(args, false) {
        Ok(f) => f,
        Err(e) => {
            eprintln!("teq compiler fix: {}\n{}", e, USAGE);
            std::process::exit(2);
        }
    };
    let mut rest = flags.rest.clone();
    if rest.is_empty() {
        eprintln!("teq compiler fix: no input\n{}", USAGE);
        std::process::exit(2);
    }
    let (conf, config_dir) = match configuration(flags.config.as_deref(), Path::new(".")) {
        Ok(c) => c,
        Err(e) => {
            eprintln!("teq compiler fix: {}", e);
            std::process::exit(2);
        }
    };
    // The rules' typings never reach the build's dump of the typed tree (`compile`): its options are none of theirs.
    if let Some(refusal) = rest.iter().find_map(|a| crate::typer::dump::refusal(a)) {
        eprintln!("teq compiler fix: {}\n{}", refusal, USAGE);
        std::process::exit(2);
    }
    rest.extend(flags.threads_args());
    let job = Job { key: "compiler".to_string(), args: rest, roots: None, files: None, generated: Vec::new() };
    let code = engine::run(Setup { rules: flags.rules, check: flags.check, display: None, told: None, jobs: None }, vec![Part { conf, config_dir, jobs: vec![job] }]);
    std::process::exit(code)
}

pub const USAGE: &str = "usage: teq compiler fix <inputs> [compiler options] [--check] [--rules A,B] [--config <file>] [--threads n]";
