"""A recorded stream keeps every byte its process wrote but the lines an engine writes in forms of its own, each
recognised by the whole line's form: what differs from one run to another, or from one engine's version to another.
A line of the same look that a program wrote itself is kept: the binder sees it.

The limit: a program's own copy of such a line, byte for byte but for its varying part, is normalised as the
engine's is, since one stream holds both and nothing out of band tells them apart: a frame of a JDK module with
another line number, a frame of node's internal modules, node's closing version line at the stream's end after a
frame and an empty line. The descriptor table's self-test holds each copy by name (its cell stays green), and the
census below counts the streams that hold such a line outside an engine's trace.

A rule exists only for a form measured in the tables' streams: `python3 tests/support/normaliser_census.py <table>
<directory>` counts every line of an engine's look they hold and what this module does with it, and is run under
each JDK and node the tables run on. A form found there is added as a rule of its own, never by widening another's
pattern."""
import re

# The escape sequences that colour a terminal's text: a recorded stream's readers take it without them.
COLOUR = re.compile(r"\x1b\[[0-9;]*m")

# A frame of a module of the JDK: its number and line numbers move with the JDK's version. The modules are those
# `java --list-modules` names on JDK 21 and on JDK 24 (versions cut); an application's own named module is not one.
JDK_MODULES = frozenset((
    "java.base", "java.compiler", "java.datatransfer", "java.desktop", "java.instrument", "java.logging",
    "java.management", "java.management.rmi", "java.naming", "java.net.http", "java.prefs", "java.rmi",
    "java.scripting", "java.se", "java.security.jgss", "java.security.sasl", "java.smartcardio", "java.sql",
    "java.sql.rowset", "java.transaction.xa", "java.xml", "java.xml.crypto", "jdk.accessibility", "jdk.attach",
    "jdk.charsets", "jdk.compiler", "jdk.crypto.cryptoki", "jdk.crypto.ec", "jdk.dynalink", "jdk.editpad",
    "jdk.graal.compiler", "jdk.graal.compiler.management", "jdk.hotspot.agent", "jdk.httpserver",
    "jdk.incubator.vector", "jdk.internal.ed", "jdk.internal.jvmstat", "jdk.internal.le", "jdk.internal.md",
    "jdk.internal.opt", "jdk.internal.vm.ci", "jdk.internal.vm.compiler", "jdk.internal.vm.compiler.management",
    "jdk.jartool", "jdk.javadoc", "jdk.jcmd", "jdk.jconsole", "jdk.jdeps", "jdk.jdi", "jdk.jdwp.agent", "jdk.jfr",
    "jdk.jlink", "jdk.jpackage", "jdk.jshell", "jdk.jsobject", "jdk.jstatd", "jdk.localedata", "jdk.management",
    "jdk.management.agent", "jdk.management.jfr", "jdk.naming.dns", "jdk.naming.rmi", "jdk.net", "jdk.nio.mapmode",
    "jdk.random", "jdk.sctp", "jdk.security.auth", "jdk.security.jgss", "jdk.unsupported", "jdk.unsupported.desktop",
    "jdk.xml.dom", "jdk.zipfs"))
JDK_FRAME = re.compile(r"(?m)^\tat ([\w.]+)(?:@[\w.]+)?/[\w$.]+\.[\w$<>]+\((?:[\w$.-]+(?::\d+)?|Native Method|"
                       r"Unknown Source)\)$\n?")

# A frame of node's own modules: `internal/...`, or one that `require('module').builtinModules` names on node 22 and
# on node 25. Which of them a trace shows, and their positions, move with node's version.
NODE_BUILTINS = frozenset((
    "_http_agent", "_http_client", "_http_common", "_http_incoming", "_http_outgoing", "_http_server",
    "_stream_duplex", "_stream_passthrough", "_stream_readable", "_stream_transform", "_stream_wrap",
    "_stream_writable", "_tls_common", "_tls_wrap", "assert", "assert/strict", "async_hooks", "buffer",
    "child_process", "cluster", "console", "constants", "crypto", "dgram", "diagnostics_channel", "dns",
    "dns/promises", "domain", "events", "fs", "fs/promises", "http", "http2", "https", "inspector",
    "inspector/promises", "module", "net", "os", "path", "path/posix", "path/win32", "perf_hooks", "process",
    "punycode", "querystring", "readline", "readline/promises", "repl", "sea", "sqlite", "stream",
    "stream/consumers", "stream/promises", "stream/web", "string_decoder", "sys", "test", "test/reporters", "timers",
    "timers/promises", "tls", "trace_events", "tty", "url", "util", "util/types", "v8", "vm", "wasi",
    "worker_threads", "zlib"))
NODE_FRAME = re.compile(r"(?m)^    at [^\n]* \(node:([\w/.-]+):\d+:\d+\)$\n?")
# node's closing line, where node ends a trace it wrote: a frame, an empty line, and the version, last.
NODE_VERSION = re.compile(r"(?m)(^    at [^\n]*\n\n)Node\.js v\d+\.\d+\.\d+\n\Z")

# The compiler's own report of a panic: the thread's number is the process's, and the site is a line of the
# compiler's source, which every change above it moves: the message is the panic.
THREAD = re.compile(r"(?m)^(thread '[^'\n]+') \(\d+\)( panicked at | has overflowed its stack)")
PANIC_SITE = re.compile(r"(?m)^(thread '[^'\n]+'(?: \(<thread>\))? panicked at )[^\n]*?:\d+:\d+(:?)$")


def jdk_frame(match):
    return "" if match[1] in JDK_MODULES else match[0]


def node_frame(match):
    module = match[1]
    return "" if module.startswith("internal/") or module in NODE_BUILTINS else match[0]


def recorded_stderr(text, roots, program):
    """`roots` gives each directory its token, as in `{"$WORK": work}`. `program`: the stream is a program's (its
    stderr run on the JVM or node), not the compiler's or a tool's, so it holds no report of the compiler's panic.
    The frames of an engine and node's closing line are recognised in every stream: scalac is a program of the JVM."""
    for token, root in roots.items():
        text = text.replace(str(root) + "/", token + "/")
    if not program:
        text = PANIC_SITE.sub(r"\1<site>\2", THREAD.sub(r"\1 (<thread>)\2", text))
    text = NODE_VERSION.sub(r"\1", text)
    return NODE_FRAME.sub(node_frame, JDK_FRAME.sub(jdk_frame, text))
