# The jars a test names on its `// jars:` line, sourced by the runners from the repository root:
# scala-library, scalajs-library (1.22.0, what the std's `scala.scalajs` stands for), cats-kernel, cats-core, cats-free, cats-kernel-sjs, cats-core-sjs (the application's
# Scala.js builds), circe-numbers, circe-core, circe-generic (circe 0.14.16's `_3` jars), alleycats-core, kittens, shapeless3-deriving, zio-json, magnolia, zio, sourcecode,
# scala-java-time, scala-java-time-tzdb, monocle-core, monocle-macro, refined, atto-core,
# case-insensitive, case-insensitive-jvm and http4s-core (0.23.36: tests/fix's TypelevelHttp4sLiteralsSyntax cases), sourcecode-0.4.4 (the application's version), magnolia123 (Magnolia 1.3.23,
# tapir's), tapir-core, tapir-json-zio, tapir-client, tapir-sttp-client4, tapir-refined,
# tapir-cats, sttp-client4-core, sttp-client4-zio, sttp-model, sttp-shared-core, sttp-shared-ws,
# sttp-shared-zio, zio-streams, zio-test and zio-test-sbt, chimney 1.11.0 with chimney-macro-commons 2.2.0 and
# scala-collection-compat 2.14.0 (its dependencies), scalajs-dom 2.8.1, and the ZIO runtime's
# set (izumi-reflect with its boopickle jar, zio-stacktracer, zio-internal-macros, zio-managed,
# zio-interop-cats, zio-interop-tracer, cats-effect-kernel, cats-effect-std, cats-effect, cats-mtl, fs2-core,
# macrotask-executor), scalajs-react 4.0.0's thirteen jars (sjr-<artifact>) with microlibs'
# compile-time and types 4.2.1 from the coursier cache; scalatest 3.2.20's core, matchers-core,
# shouldmatchers, mustmatchers and compatible jars with scalactic (scalatest-<artifact>, scalactic), its Scala.js core
# with scalactic and scala-xml 2.1.0 (scalatest-core-sjs, scalactic-sjs, scala-xml-sjs); junit 4.13.2; the JVM `_3` artifacts of the ZIO runtime's
# set (zio-jvm, zio-stacktracer-jvm, zio-internal-macros-jvm, izumi-reflect-jvm,
# izumi-reflect-boopickle-jvm, scala-collection-compat-jvm, zio-test-jvm, zio-interop-cats-jvm, zio-interop-tracer-jvm), chimney-jvm and chimney-macro-commons-jvm, tapir-core-jvm (1.13.29) with magnolia123-jvm,
# sttp-model-core-jvm, sttp-shared-core-jvm and sttp-shared-ws-jvm; the interp-script fixture's lock jars its script reaches, named so that the actions cache holds them (decline-jvm, geny-jvm, os-lib-jvm, os-zip-jvm, magnolia1318-jvm, sttp-client4-core-jvm, sttp-client4-zio-jvm, sttp-shared-zio-jvm, sttp-model-core-1717-jvm, zio-interop-reactivestreams-jvm, zio-managed-jvm, jline-jdk8-jvm, reactive-streams-jvm, scodec-bits-jvm, algebra-jvm, cats-collections-core-jvm, idna4s-core-jvm); abi-callbacks-lib,
# tests/support/abi_callbacks_lib.scala compiled by scalac (scala-cli) into a jar; object-init-lib,
# tests/support/object_init_lib.scala compiled the same way; typetest-lib,
# tests/support/typetest_lib.scala compiled the same way; jdkparent-lib, tests/support/jdkparent_lib.scala compiled the same way; callable-lib, tests/support/callable_lib.scala compiled the
# same way; package-overloads-lib, tests/support/package_overloads_lib.scala compiled the same way; ctor-lib, tests/support/ctor_lib.scala compiled the same way; predef-lib,
# tests/support/predef_lib.scala compiled the same way; depfun-lib, tests/support/depfun_lib.scala
# compiled the same way; inlinebodies-lib, tests/support/inline_bodies_lib.scala compiled the same way; rounddemand-lib, the directory
# tests/support/round_demand_lib compiled the same way; view-lib, tests/support/view_lib.scala compiled the same way; nestedcompanion-lib,
# tests/support/nestedcompanion_lib.scala compiled the same way; javareview-lib,
# tests/support/javareview_lib.scala compiled the same way; hiddenowner-lib, tests/support/hidden_owner/hidden's
# Java sources compiled by the javac at hand under --release 17 (JAVAC, else JAVA_HOME's, else PATH's), and
# bridgetrait-lib, tests/support/hidden_owner/bridge's Scala trait compiled by scalac with its Java class compiled
# against it by that javac; inlineabi-v1 and inlineabi-v2, tests/support/hidden_owner/inlineabi's two versions
# compiled by that javac; throwsclone-lib, tests/support/hidden_owner/throwsclone compiled by scalac;
# javadefault-lib, tests/support/hidden_owner/javadefault's Java sources compiled by that javac; nesting-lib,
# tests/support/hidden_owner/nesting's compiled the same way; stubparent-lib, tests/support/hidden_owner/stubparent's
# compiled the same way and Gone.class deleted; javactors-lib, tests/support/java_ctors's compiled the same way;
# lonesurrogate-lib, tests/support/lone_surrogate's compiled the same way;
# bodylessjava-lib, tests/support/bodyless_java's Scala class and object compiled by scalac with its Java classes
# compiled against them by that javac;
# ctorbodies-lib, tests/support/ctor_bodies compiled by scalac; pstraits-lib, tests/support/printstream_traits
# compiled by scalac; reportercontract-lib, tests/reporter-contract/library compiled by scalac 3.8.4;
# inlinecopy-p2 and inlinecopy-b, tests/support/inline_copy's version 2 of a class and an inline method built
# against its version 1, compiled by scalac 3.8.4; and
# genericclone-lib, polyclone-lib, mixedclone-lib and privateclone-lib, tests/support/hidden_owner's
# genericclone, polyclone, mixedclone and privateclone traits compiled by scalac, and parammeta-lib, its trait
# and Java annotation compiled by scalac, each but mixedclone's with
# <name>-scalac, the directory's Use.scala compiled by scalac against it; companionmethod-lib,
# tests/support/companion_method_lib.scala compiled the same way; universal-equality-lib,
# tests/support/universal_equality_lib.scala compiled the same way; joined-function-lib,
# tests/support/joined_function_lib.scala compiled the same way; regroup-a1, regroup-a2 and regroup-b,
# tests/support/regroup/ compiled the same way, b against a1; lazyval-lib, tests/support/lazyval_lib.scala
# compiled the same way; lazy-inline-lib, tests/support/lazy_inline_lib.scala compiled the same way; bodycasts-lib, tests/support/body_casts_lib.scala compiled the same way; extend-lib,
# tests/support/extend_lib.scala compiled the same way; bound-argument-lib,
# tests/support/bound_argument_lib.scala compiled the same way; library-object-vals-lib,
# tests/support/library_object_vals_lib.scala compiled the same way; bundle-lib,
# tests/support/bundle's properties file as a jar (a resource bundle); reflect-lib,
# tests/support/reflect_lib.scala compiled the same way for Scala.js; erasure-lib,
# tests/support/erasure_lib.scala compiled the same way for the JVM; vctraits-lib,
# tests/support/vctraits_lib.scala compiled the same way for the JVM; traitfields-lib,
# tests/support/traitfields_lib.scala compiled the same way for the JVM; deferred-lib,
# tests/support/deferred_lib.scala compiled the same way for the JVM; outer-lib,
# tests/support/outer_lib.scala compiled the same way; unicode-lib, tests/support/unicode_lib.scala compiled
# the same way; defaults-lib, tests/support/defaults_lib.scala compiled the same way; stddefaults-lib,
# tests/support/std_defaults_lib.scala compiled the same way; erasedoverloads-lib, tests/support/erased_overloads_lib.scala
# compiled the same way; quotenest-lib, tests/support/quote_nest_lib.scala compiled the same way; aliasval-lib,
# tests/support/alias_val_lib.scala compiled the same way; aliastop-lib, tests/support/alias_top_lib.scala compiled
# the same way; aliasimp-lib, tests/support/alias_imported_lib.scala compiled the same way; aliasgiven-lib,
# tests/support/alias_given_lib.scala compiled the same way; toplevel-lib, tests/support/toplevel_members_lib.scala
# compiled the same way; givenfold-lib, tests/support/given_fold_lib.scala compiled the same way; missingdep-lib,
# tests/support/missing_dep/A.scala compiled against dep/B.scala into a jar without it; missingclass-mixed,
# tests/support/missing_class_mixed's Scala and Java classes compiled against its Gone2 into a jar without it; lazyorder-lib,
# tests/support/lazyorder_lib.scala compiled the same way; ctorinit-lib, tests/support/ctorinit_lib.scala
# compiled the same way; state-lib,
# tests/support/state_lib.scala compiled the same way under a directory named like scala-library's; scala2-lib,
# tests/support/scala2_lib compiled by Scala 2.13; scala2-traits, tests/support/scala2_traits compiled so, traits alone,
# and scala2-traits-padded, that jar with Java classes stored first, scala2-traits-mixed with a Scala 3 class too; universal-lib, tests/support/universal_lib.scala
# compiled by scalac;
# fixtures, the TASTy files of tests/tasty as a jar but those of fix.rdecl and fix.rjava, and fixtures-jvm the
# class files of their sources for the JVM (`fixtures_jvm_jar`); fixtures-rdecl, those
# (tests/tasty/src/reader_decl.scala and reader_java.scala), which the bodies of fix.reader reach in another jar; fixtures-shadow, those of
# tests/tasty/fixtures-shadow, which define again what fixtures defines in fix.shadow; javafix, the Java class files of
# tests/classfile/fixtures as a jar, and javafixdir, the same as a directory; tasty-inspector, scala3-tasty-inspector
# 3.8.4 from the coursier cache; reactivemongo-bson-api 1.1.0-noshaded.RC21, play-json and play-functional 3.0.6
# and macwire-macros 2.6.7 (macwire's `macros` artifact) with macwire-util (its `util`, the Java `@Module`),
# scala-parser-combinators 2.4.0, lichess' (lila's) JVM `_3` jars. maven_extras lists the other Maven files the suites
# read (sources jars, the example's test class path, the jars of Scala Native 0.5.12 that tests/nir/digests.txt
# names), which bench/actions/jars.sh fetch fetches with these.
M2=${COURSIER_CACHE:-$HOME/Library/Caches/Coursier/v1}/https/repo1.maven.org/maven2
# The jars built here live in a directory named for the checkout, so that the suites of two worktrees running
# at once do not rewrite each other's, under names that are the same in every checkout: the compiler names what
# it makes of a library's bodies by the jar's file name, so a jar named otherwise gives other output.
scratch=${TMPDIR:-/tmp}/teq-$(printf %s "$PWD" | cksum | cut -d' ' -f1)
mkdir -p "$scratch"
# Each jar is written beside its path and renamed into it in one step, and each build runs in a
# directory of its own process, so that a suite of a parallel job reads the whole jar or the
# earlier one, never a jar being written. Two more things make one jar one file whatever asks for it at once:
# - jar_publish: a built jar is the same bytes for the same contents (its entries in name order, META-INF/ and its
#   MANIFEST.MF first, each dated 1980-01-01 00:00 with fixed modes, deflated alike), so that two builds of it, in one
#   run or two, cannot differ by a time or an order: a cache or a record keyed on a jar's bytes finds its own entry;
# - jar_of: each name has a lock (flock, where the system has it) and a stamp of its last build with a fingerprint of
#   the inputs it was made from (jar_inputs), and a process that finds the stamp changed while it waited for the lock
#   takes that build where those inputs are the ones it sees: eight workers asking one missing jar at once build it
#   once, and a worker that asks after a source changed is never handed the jar of the source before.
# jar_publish <the build> <the jar>: the build made the same bytes for the same contents, then renamed over the jar.
jar_publish() {
  python3 - "$1" <<'PY' && mv -f "$1" "$2"
import os, sys, zipfile
src = sys.argv[1]
with zipfile.ZipFile(src) as z:
    entries = [(i.filename, i.is_dir(), z.read(i)) for i in z.infolist()]
head = ("META-INF/", "META-INF/MANIFEST.MF")
ordered = sorted((e for e in entries if e[0] in head), key=lambda e: head.index(e[0])) + \
    sorted((e for e in entries if e[0] not in head), key=lambda e: e[0])
tmp = src + ".same"
with zipfile.ZipFile(tmp, "w") as z:
    for name, is_dir, data in ordered:
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.create_system = 3
        info.external_attr = ((0o40755 << 16) | 0x10) if is_dir else (0o100644 << 16)
        info.compress_type = zipfile.ZIP_STORED if is_dir else zipfile.ZIP_DEFLATED
        z.writestr(info, data, compresslevel=6)
os.replace(tmp, src)
PY
}
# jar_stamp <file>: its identity (inode, modification time, size), which a rename over it changes; nothing, and no
# failure, for a file that is not there (the cold case, under a caller's `set -e` too).
jar_stamp() { stat -c '%i %.9Y %s' "$1" 2> /dev/null || stat -f '%i %m %z' "$1" 2> /dev/null || true; }
# jar_input_paths: the files and directories the builders below read, every path under tests/ or src/ their code
# names lying in one of them (tests/gate-scripts.sh holds the two together).
jar_input_paths='tests/support tests/tasty/fixtures tests/tasty/fixtures-shadow tests/tasty/src tests/classfile/fixtures
  tests/modules/enum_mixed tests/modules/java_enum_mixed tests/modules/java_enum_product tests/reporter-contract/library
  src/scala_release.rs'
# jar_inputs: a fingerprint of what the builders read: the files of jar_input_paths, read from where the builders
# read them (the directory jar_of is called in), each by its path and a checksum of its bytes, but for the
# directories the tree's .gitignore names by their name alone (the outputs tools write beside their sources:
# scala-cli's .scala-build and .bsp, which some builders leave in tests/support, python's __pycache__); and the environment
# they read: the Maven layout's root (M2, of COURSIER_CACHE and HOME), the Scala version, the javac and JDK asked for,
# and the scala-cli, javac, java and python3 the PATH finds. A build is handed to a waiter only where the inputs it
# was made from are the waiter's own, an edit that keeps a file's size and its time included. Where none of the files
# is found it prints nothing, which matches no build; a file that cannot be read, or goes while it is read, changes
# the fingerprint and fails nothing (no failure under a caller's `set -e` or `pipefail`).
jar_inputs() {
  local listed outputs=() d
  while IFS= read -r d; do outputs+=(-o -name "$d"); done < <(sed -n 's|^\([A-Za-z0-9._-][A-Za-z0-9._-]*\)/$|\1|p' .gitignore 2> /dev/null)
  # shellcheck disable=SC2086 # the paths, split
  listed=$({ find $jar_input_paths \( -false "${outputs[@]}" \) -prune -o -type f -print0 2> /dev/null || true; } |
    LC_ALL=C sort -z | { xargs -0 -r cksum 2> /dev/null || true; })
  [ -z "$listed" ] || {
    printf '%s\n' "$listed" "$M2" "${SCALA_VERSION-}" "${JAVAC-}" "${JAVA_HOME-}" "${COURSIER_CACHE-(unset)}" "${HOME-}"
    command -v scala-cli javac java python3 || true
  } | cksum | cut -d' ' -f1
}
# The fixtures of tests/tasty as a jar, in the packages their sources declare.
fixtures_jar() {
  local jar=$scratch/fixtures.jar
  python3 - "$jar.$$" <<'PY' && jar_publish "$jar.$$" "$jar"
import os, sys, zipfile
members = {'Container', 'Holder', 'Registry', 'UsesRegistry'}
bodies = {'Bodies', 'Base', 'Point', 'Pretty'}
cake = {'Defs', 'DefsPlatform', 'Cake', 'Outer', 'Module', 'ModuleImpl', 'ModulePlatform', 'ModulePlatformImpl', 'SelfDefs', 'SelfUses', 'SelfOther', 'SelfImpl', 'PromiseDefs', 'PromiseDefsPlatform', 'Promises', 'PromisesPlatform', 'PromisesImpl',
        'ExTypes', 'ExExs', 'ExUses', 'ExImpl', 'PatFlags', 'NameDefs', 'NameDefsPlatform', 'PatImpl', 'SupP', 'CacheTypes', 'CacheTypesPlatform', 'CacheUses', 'SupImpl',
        'FoTypes', 'FoExs', 'FoDefs', 'FoDeriv', 'FoMod', 'FoOuters', 'FoMod2', 'FoImpl',
        'FoHier', 'FoHierUse', 'FoPaths', 'FoInto',
        'FoCap', 'FoEff', 'FoReq', 'FoBackend', 'FoPlain', 'FoCapBackend', 'FoAbstract', 'FoConcrete',
        'FoGR', 'FoMapped', 'FoBoth', 'FoIgnore', 'FoLeaf', 'FoRunner', 'FoMaps'}
facades = {'JsCasts', 'JsStack', 'JsMap', 'Date', 'JsMath', 'JsGlobals', 'JsArr', 'JsPath', 'JsPathDefault', 'JsEmitter', 'JsBindings', 'JsOptions', 'JsPoint', 'JsMathOps', 'facades$package'}
runtime = {'Folds', 'Wilds', 'Atomics', 'Refs', 'Inspectors', 'Apps', 'Clocks', 'Cell', 'Metric', 'Promise', 'Ref', 'PatchRef', 'Cause', 'Bag', 'Slot', 'Slots', 'Token', 'Tokens', 'Keeper', 'Effects', 'Concurrents', 'Pairs'}
pext = {'pext_inlined$package': 'fix/pext/inlined', 'pext_dsl$package': 'fix/pext/dsl', 'PonApi': 'fix/ponapi', 'Token$package': 'fix/ponforeign'}
tname = {'Variance', 'Counter'}
shadow = {'Shadowed', 'shadow$package', 'Eff', 'EffApi', 'EffLib', 'EffRunner', 'EffScope', 'EffSlot', 'EffCell', 'EffAliases', 'EffCells', 'EffLens', 'EffState', 'EffLenses', 'EffStates'}
guard = {'Steps', 'guard$package'}
retain = {'Fmt', 'Loud', 'Sizes', 'Sized', 'Grids', 'Grid'}
overloads = {'InfoOps', 'MetaOps', 'Ep', 'Eps', 'OvSized', 'OvBox'}
wave6 = {'W6Ctx', 'W6Use', 'W6Tags', 'W6Box', 'W6Thunk', 'wave6$package'}
clash = {'ClashOverloaded', 'ClashSingle', 'ClashMaker'}
hkb = {'HkStrm', 'HkLow', 'HkTarget', 'hkbounds$package', 'HkCompiler'}
reader = {'RdCalls', 'RdLocal', 'RdEv', 'RdNow', 'RdMemo', 'RdFn', 'RdFM', 'RdEvs', 'RdCursor', 'RdPick', 'RdStart'}
rdecl = {'RdBox', 'RdFoo', 'RdF1', 'RdFooBox', 'RdNamed', 'RdTraces', 'RdShape', 'RdSquare', 'RdTokA', 'RdTokB', 'RdWrap', 'RdTok', 'RdMarker', 'RdApi', 'RdIn', 'RdInBox', 'RdArr', 'RdCustom', 'RdJava', 'RdSub'}
depparams = {'DpCtx', 'DpFn', 'DpTypes', 'DpBase', 'DpDerived', 'DpInherited', 'DpClauses', 'DpModes', 'DpParent', 'DpMembers', 'DpPoly', 'DpApprox'}
depbounds = {'DbCtx', 'DbParent', 'DbBounds', 'DbPolyNames'}
polybounds = {'PbCtx', 'PbParent', 'PbLower'}
casts = {'CastA', 'CastB', 'CastLib'}
jargetter = {'JgLog', 'JgSocket', 'JgSocketImpl'}
icdef = {'IcDefaults'}
exist = {'ExbTypes', 'ExbExistentials', 'ExbImpl', 'ExbMac'}
indirect = {'IndP', 'IndC', 'IndLib'}
unmod = {'UmBodies', 'UmSyntax', 'UmReuse', 'UmDefine', 'UmMethod', 'UmNested', 'UmSetter33', 'UmArg', 'UmStep', 'UmSub', 'UmScope', 'UmAliases', 'UmPt', 'UmEq', 'UmSetterOnly', 'UmSetterUse'}
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir('tests/tasty/fixtures')):
        stem = f[:-len('.tasty')]
        if stem in rdecl:
            continue
        pkg = 'fix/overacc' if stem == 'AccAssertions' else 'fix/exist' if stem in exist else 'fix/indirect' if stem in indirect else 'fix/reader' if stem in reader else 'fix/icdef' if stem in icdef else 'fix/jargetter' if stem in jargetter else 'fix/casts' if stem in casts else pext[stem] if stem in pext else 'fix/q38' if stem == 'Quotes38' else 'fix/rstats' if stem == 'StatementKinds' else 'fix/clash' if stem in clash else 'fix/hkb' if stem in hkb else 'fix/unmod' if stem in unmod else 'fix/depparams' if stem in depparams else 'fix/depbounds' if stem in depbounds else 'fix/polybounds' if stem in polybounds else 'fix/wave6' if stem in wave6 else 'fix/retain' if stem in retain else 'fix/shadow' if stem in shadow else 'fix/guard' if stem in guard else 'fix/overloads' if stem in overloads else 'fix/tname' if stem in tname else 'fix/facades' if stem in facades else 'fix/members' if stem in members else 'fix/runtime' if stem in runtime else 'fix/rassoc' if stem in ('RightAssoc', 'Vec') else 'fix/bodies' if stem in bodies else 'fix/cake' if stem in cake else 'fix/qpat' if stem in ('LayerBox', 'LayerMacros', 'QpFns', 'QpProbe') else 'fix/qp38' if stem == 'Qp38' else 'fix/shapes'
        z.write(os.path.join('tests/tasty/fixtures', f), pkg + '/' + f)
PY
  echo "$jar"
}
# The declarations of tests/tasty/src/reader_decl.scala and reader_java.scala, which the fixtures
# jar leaves out: the bodies of fix.reader reach them in a jar of their own.
fixtures_rdecl_jar() {
  local jar=$scratch/fixtures-rdecl.jar
  python3 - "$jar.$$" <<'PY' && jar_publish "$jar.$$" "$jar"
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir('tests/tasty/fixtures')):
        stem = f[:-len('.tasty')]
        if stem in {'RdBox', 'RdFoo', 'RdF1', 'RdFooBox', 'RdNamed', 'RdTraces', 'RdShape', 'RdSquare', 'RdTokA', 'RdTokB', 'RdWrap', 'RdTok', 'RdMarker', 'RdApi', 'RdIn', 'RdInBox', 'RdArr', 'RdCustom'}:
            z.write(os.path.join('tests/tasty/fixtures', f), 'fix/rdecl/' + f)
        elif stem in {'RdJava', 'RdSub'}:
            z.write(os.path.join('tests/tasty/fixtures', f), 'fix/rjava/' + f)
PY
  echo "$jar"
}
# The second copies of tests/tasty/fixtures-shadow, in fix.shadow as in the fixtures jar.
fixtures_shadow_jar() {
  local jar=$scratch/fixtures-shadow.jar
  python3 - "$jar.$$" <<'PY' && jar_publish "$jar.$$" "$jar"
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir('tests/tasty/fixtures-shadow')):
        z.write(os.path.join('tests/tasty/fixtures-shadow', f), 'fix/shadow/' + f)
PY
  echo "$jar"
}
# The class files of the fixtures of tests/tasty that programs run on the JVM, which runs a jar's
# bytecode where the fixtures jar holds TASTy alone: tests/tasty/src compiled by scalac 3.8.4 as the
# TASTy fixtures were (fix.cake, fix.guard, fix.retain, fix.runtime, fix.tname, fix.wave6, fix.shadow, fix.casts,
# fix.rdecl and fix.rjava; fix.reader against reader_decl_v1.scala and reader_java_v1.scala), with
# tests/classfile/fixtures' Java classes they reach. Built when missing or older than a source.
fixtures_jvm_jar() {
  local jar=$scratch/fixtures-jvm.jar dir=$scratch/fixtures-jvm.$$ src=tests/tasty/src f stale=0
  local main="cake.scala cake3.scala cake4.scala guard.scala retain.scala runtime.scala targetname.scala wave6.scala shadow.scala reader_decl.scala reader_java.scala casts.scala icdefaults.scala overacc.scala paramqual.scala"
  [ -f "$jar" ] || stale=1
  for f in $main reader.scala reader_decl_v1.scala reader_java_v1.scala; do [ "$src/$f" -nt "$jar" ] && stale=1; done
  if [ $stale = 1 ]; then
    rm -rf "$dir" "$jar" && mkdir -p "$dir/main" "$dir/v1" "$dir/reader" "$dir/out/fix"
    for f in $main; do cp "$src/$f" "$dir/main/"; done
    cp "$src/reader_decl_v1.scala" "$src/reader_java_v1.scala" "$dir/v1/" && cp "$src/reader.scala" "$dir/reader/"
    local javafix=$PWD/tests/classfile/fixtures
    (cd "$dir/main" && timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q . --classpath "$javafix" -d ../out > ../main.log 2>&1) \
      && (cd "$dir/v1" && timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q . --classpath "$javafix" -d ../v1-out > ../v1.log 2>&1) \
      && (cd "$dir/reader" && timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q . --classpath "../v1-out:$javafix" -d ../out > ../reader.log 2>&1) \
      && cp tests/classfile/fixtures/fix/*.class "$dir/out/fix/" \
      && python3 - "$jar.$$" "$dir/out" <<'PY' && jar_publish "$jar.$$" "$jar"
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for top, _, files in sorted(os.walk(sys.argv[2])):
        for f in sorted(files):
            if f.endswith('.class'):
                path = os.path.join(top, f)
                z.write(path, os.path.relpath(path, sys.argv[2]))
PY
    rm -rf "$dir"
  fi
  echo "$jar"
}
# The class files of tests/classfile/fixtures (javac's, see tests/classfile/README) as a jar.
javafix_jar() {
  local jar=$scratch/javafix.jar
  python3 - "$jar.$$" <<'PY' && jar_publish "$jar.$$" "$jar"
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir('tests/classfile/fixtures/fix')):
        z.write(os.path.join('tests/classfile/fixtures/fix', f), 'fix/' + f)
PY
  echo "$jar"
}
# The javac the Java fixtures are compiled by under --release 17, as tests/runner-classes.sh takes it.
fixture_javac=${JAVAC:-${JAVA_HOME:+$JAVA_HOME/bin/}javac}
# The class files and TASTy files under a directory as a jar, in a stable order.
dir_jar() {
  python3 - "$1" "$2" <<'PY'
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[2], 'w', zipfile.ZIP_DEFLATED) as z:
    for top, dirs, files in os.walk(sys.argv[1]):
        dirs.sort()
        for f in sorted(files):
            if f.endswith('.class') or f.endswith('.tasty'):
                path = os.path.join(top, f)
                z.write(path, os.path.relpath(path, sys.argv[1]))
PY
}
# tests/support/hidden_owner/hidden compiled by javac into a jar: a package-private class whose public members
# a public subclass inherits, reached from another package through the subclass alone.
hidden_owner_jar() {
  local src=tests/support/hidden_owner/hidden
  local jar=$scratch/hiddenowner-lib.jar
  local work=$scratch/hiddenowner-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/*.java > /dev/null 2>&1 \
      && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/bridge as a jar: a Scala trait compiled by scalac, its class file and TASTy, and a
# Java class implementing it compiled by javac against them.
bridge_trait_jar() {
  local src=tests/support/hidden_owner/bridge
  local jar=$scratch/bridgetrait-lib.jar
  local work=$scratch/bridgetrait-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java' -o -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/Trait.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/Trait.scala" > /dev/null 2>&1 \
      && timeout 120 "$fixture_javac" --release 17 -nowarn -cp "$work/classes:$(scala_library_jar)" -d "$work/classes" "$src/JavaReceiver.java" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/inlineabi/<version> compiled by javac into a jar: a package-private class under a
# public one that inherits a member (v1) or declares it (v2), for a client built against v1 and run on v2.
inline_abi_jar() {
  local src=tests/support/hidden_owner/inlineabi/$1
  local jar=$scratch/inlineabi-$1.jar
  local work=$scratch/inlineabi-$1.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/inlineabi/*.java > /dev/null 2>&1 \
      && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/throwsclone's Scala trait compiled by scalac into a jar, its class file and TASTy.
throws_clone_jar() {
  local src=tests/support/hidden_owner/throwsclone
  local jar=$scratch/throwsclone-lib.jar
  local work=$scratch/throwsclone-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/ThrowsClone.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/ThrowsClone.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/javadefault's Java interface and annotation compiled by javac into a jar.
java_default_jar() {
  local src=tests/support/hidden_owner/javadefault
  local jar=$scratch/javadefault-lib.jar
  local work=$scratch/javadefault-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/jann/*.java > /dev/null 2>&1 \
      && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/java_ctors's Java classes compiled by javac into a jar: public classes with a protected, a
# package-private and overloaded constructors, called from their package and from another.
java_ctors_jar() {
  local src=tests/support/java_ctors
  local jar=$scratch/javactors-lib.jar
  local work=$scratch/javactors-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/jlib/*.java > /dev/null 2>&1 \
      && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/lone_surrogate's Java class compiled by javac into a jar: string constants whose class file entries
# hold a lone UTF-16 surrogate (the JVM's modified UTF-8).
lone_surrogate_jar() {
  local src=tests/support/lone_surrogate
  local jar=$scratch/lonesurrogate-lib.jar
  local work=$scratch/lonesurrogate-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/*.java > /dev/null 2>&1 \
      && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/bodyless_java as a jar: a Scala class and object compiled by scalac, their class files and TASTy, and
# Java classes and interfaces compiled by javac against them, whose constructors and initializers the interpreter's
# proof of a creation accepts and refuses (src/interp/bodyless.rs).
bodyless_java_jar() {
  local src=tests/support/bodyless_java
  local jar=$scratch/bodylessjava-lib.jar
  local work=$scratch/bodylessjava-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java' -o -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/Tally.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/Tally.scala" > /dev/null 2>&1 \
      && timeout 120 "$fixture_javac" --release 17 -nowarn -cp "$work/classes:$(scala_library_jar)" -d "$work/classes" "$src"/*.java > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/ctor_bodies's library compiled by scalac into a jar, its class files and TASTy: bodies that create
# classes with hidden constructors from inside their boundary.
ctor_bodies_jar() {
  local src=tests/support/ctor_bodies
  local jar=$scratch/ctorbodies-lib.jar
  local work=$scratch/ctorbodies-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/Paper.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/Paper.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/printstream_traits's library compiled by scalac into a jar, its class files and TASTy: traits over
# java.io.PrintStream that reach its printf and format through super.
printstream_traits_jar() {
  local src=tests/support/printstream_traits
  local jar=$scratch/pstraits-lib.jar
  local work=$scratch/pstraits-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/Traits.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/Traits.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/reporter-contract/library compiled by scalac 3.8.4 into a jar, its class files and TASTy: the reporter
# contract's separate library (macros that report and abort, a deprecated definition, an inline error), which its
# clients read; at 3.8.4 whatever SCALA_VERSION says, the version the contract's records of scalac bind.
reporter_contract_jar() {
  local src=tests/reporter-contract/library
  local jar=$scratch/reportercontract-lib.jar
  local work=$scratch/reportercontract-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/M.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S 3.8.4 --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/M.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/inline_copy/p2's class compiled by scalac 3.8.4 into a jar: version 2 of the library's `pa.P`, an
# abstract `b` added, the version a client of inlinecopy-b runs with.
inline_copy_p2_jar() {
  local src=tests/support/inline_copy
  local jar=$scratch/inlinecopy-p2.jar
  local work=$scratch/inlinecopy-p2.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/classes"
    timeout 200 scala-cli --power compile -S 3.8.4 --server=false -q --workspace "$work/ws" -d "$work/classes" "$src/p2/P.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/inline_copy/b compiled by scalac 3.8.4 against version 1 of `pa.P` (tests/support/inline_copy/p1,
# compiled first and left out of the jar): an inline method whose body makes an anonymous P with `a` alone, complete
# against version 1 and not against version 2 (inlinecopy-p2).
inline_copy_b_jar() {
  local src=tests/support/inline_copy
  local jar=$scratch/inlinecopy-b.jar
  local work=$scratch/inlinecopy-b.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "$work" && mkdir -p "$work/p1" "$work/classes"
    timeout 200 scala-cli --power compile -S 3.8.4 --server=false -q --workspace "$work/ws1" -d "$work/p1" "$src/p1/P.scala" > /dev/null 2>&1 \
      && timeout 200 scala-cli --power compile -S 3.8.4 --server=false -q --workspace "$work/ws" --jar "$work/p1" -d "$work/classes" "$src/b/B.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/nesting's Java classes compiled by javac into a jar.
java_nesting_jar() {
  local src=tests/support/hidden_owner/nesting
  local jar=$scratch/nesting-lib.jar
  local work=$scratch/nesting-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/nest/*.java > /dev/null 2>&1 \
      && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/stubparent's Java classes compiled by javac into a jar, Present's parent Gone left out.
java_stub_parent_jar() {
  local src=tests/support/hidden_owner/stubparent
  local jar=$scratch/stubparent-lib.jar
  local work=$scratch/stubparent-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java')" ]; then
    rm -rf "$work" && mkdir -p "$work"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work" "$src"/stubp/*.java > /dev/null 2>&1 \
      && rm -f "$work/stubp/Gone.class" && dir_jar "$work" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/<name>'s trait G.scala compiled by scalac into a jar, its class file and TASTy.
scalac_trait_jar() {
  local src=tests/support/hidden_owner/$1
  local jar=$scratch/$1-lib.jar
  local work=$scratch/$1-lib.$$
  if [ ! -f "$jar" ] || [ "$src/G.scala" -nt "$jar" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/G.scala" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$work/src/G.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/hidden_owner/parammeta's Java annotation compiled by javac and its trait by scalac against it, into
# one jar.
param_meta_jar() {
  local src=tests/support/hidden_owner/parammeta
  local jar=$scratch/parammeta-lib.jar
  local work=$scratch/parammeta-lib.$$
  if [ ! -f "$jar" ] || [ "$src/G.scala" -nt "$jar" ] || [ "$src/pm/Tag.java" -nt "$jar" ]; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src/G.scala" "$work/src/"
    timeout 120 "$fixture_javac" --release 17 -nowarn -d "$work/classes" "$src/pm/Tag.java" > /dev/null 2>&1 \
      && timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" --classpath "$work/classes" -d "$work/classes" "$work/src/G.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# The Use.scala of tests/support/hidden_owner/<name> compiled by scalac against the jar <lib> names, into a
# jar: scalac's products of the class a teq build is compared with.
scalac_use_jar() {
  local name=$1 lib
  lib=$(jar_of "$2")
  local src=tests/support/hidden_owner/$name/Use.scala
  local jar=$scratch/$name-scalac.jar
  local work=$scratch/$name-scalac.$$
  if [ -f "$lib" ] && { [ ! -f "$jar" ] || [ "$src" -nt "$jar" ] || [ "$lib" -nt "$jar" ]; }; then
    rm -rf "$work" && mkdir -p "$work/src" "$work/classes"
    cp "$src" "$work/src/"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" --jar "$lib" -d "$work/classes" "$work/src/Use.scala" > /dev/null 2>&1 \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# The scalac side of the ABI probes, compiled by scala-cli when missing or older than its source.
# The properties file of tests/support/bundle as a jar, a resource bundle on the class path.
bundle_jar() {
  local jar=$scratch/bundle-lib.jar
  python3 - "$jar.$$" tests/support/bundle <<'PY' && jar_publish "$jar.$$" "$jar"
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for name in sorted(os.listdir(sys.argv[2])):
        z.write(os.path.join(sys.argv[2], name), name)
PY
  echo "$jar"
}

# A build's summary of the warnings its flags left unreported, a whole line. tests/run.sh holds it in a case's
# expectation with the build's other lines; a suite that compares a program's output apart from its build's lines
# reads the expectation without that line and keeps every other. The line is taken out byte for byte: no locale
# reads the file, so a line of any bytes stays as it is, and a last line without its newline stays without one. A
# program that prints such a line itself is read without it too.
SUMMARY='^warning: there (was|were) [0-9]+ [a-z]+ warnings?; re-run with --[a-z]+ for details$'
expectation_without_summary() { SUMMARY="$SUMMARY" perl -ne 'print unless /$ENV{SUMMARY}/' "$1"; }
# The text one process printed that builds a program and runs it, without that line: the program's own output and
# every other line of the build's.
output_without_summary() { printf '%s\n' "$1" | SUMMARY="$SUMMARY" perl -ne 'print unless /$ENV{SUMMARY}/'; }


abi_callbacks_jar() {
  local src=tests/support/abi_callbacks_lib.scala
  local jar=$scratch/abi-callbacks-lib.jar
  local dir=$scratch/abi-callbacks-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/abi_callbacks_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
callable_lib_jar() {
  local src=tests/support/callable_lib.scala
  local jar=$scratch/callable-lib.jar
  local dir=$scratch/callable-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/callable_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
package_overloads_lib_jar() {
  local src=tests/support/package_overloads_lib.scala
  local jar=$scratch/package-overloads-lib.jar
  local dir=$scratch/package-overloads-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/package_overloads_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
ctor_lib_jar() {
  local src=tests/support/ctor_lib.scala
  local jar=$scratch/ctor-lib.jar
  local dir=$scratch/ctor-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/ctor_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# The legacy quote-pattern encoding must come from Scala 3.3.7 (TASTy 28.3).
quote_patterns33_lib_jar() {
  local src=tests/support/quote_patterns33_lib.scala
  local jar=$scratch/quote-patterns33-lib.jar dir=$scratch/quote-patterns33-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S 3.3.7 "$dir/quote_patterns33_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
typetest_lib_jar() {
  local src=tests/support/typetest_lib.scala
  local jar=$scratch/typetest-lib.jar
  local dir=$scratch/typetest-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/typetest_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/jdkparent_lib.scala compiled by scalac (scala-cli) into a jar: a class whose parent is a JDK class
# the std does not declare (tests/workers.sh's member_reread_placeholder).
jdkparent_lib_jar() {
  local src=tests/support/jdkparent_lib.scala
  local jar=$scratch/jdkparent-lib.jar
  local dir=$scratch/jdkparent-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/jdkparent_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/state_lib.scala compiled by scalac (scala-cli) into a jar under a directory and a
# file named like the standard library's, which they are not.
state_lib_jar() {
  local src=tests/support/state_lib.scala
  local dir=$scratch/state-lib
  local jar=$dir/scala-library-tools/scala-library-tools-1.0.jar
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    local work=$dir.$$
    mkdir -p "$dir/scala-library-tools" "$work" && cp "$src" "$work/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$work/state_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/universal_lib.scala compiled by scalac, as universal-lib.
universal_lib_jar() {
  local src=tests/support/universal_lib.scala
  local jar=$scratch/universal-lib.jar
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    local work=$jar.$$.d
    mkdir -p "$work" && cp "$src" "$work/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$work/universal_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$work"
  fi
  echo "$jar"
}
reflect_lib_jar() {
  local src=tests/support/reflect_lib.scala
  local jar=$scratch/reflect-lib.jar
  local dir=$scratch/reflect-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    # Scala.js's IR records each source by its URI: the working directory's mapped away, so that the jar's bytes are the
    # same wherever it is built (scratch follows TMPDIR)
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/reflect_lib.scala" --server=false -q -o "$jar.$$" -f \
      -O "-scalajs-mapSourceURI:file:$(cd "$dir" && pwd)/->" > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
erasure_lib_jar() {
  local src=tests/support/erasure_lib.scala
  local jar=$scratch/erasure-lib.jar
  local dir=$scratch/erasure-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/erasure_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
vctraits_lib_jar() {
  local src=tests/support/vctraits_lib.scala
  local jar=$scratch/vctraits-lib.jar
  local dir=$scratch/vctraits-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/vctraits_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/traitfields_lib.scala compiled by scalac into a jar: traits with fields of every
# kind, which a class of another build implements.
traitfields_lib_jar() {
  local src=tests/support/traitfields_lib.scala
  local jar=$scratch/traitfields-lib.jar
  local dir=$scratch/traitfields-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/traitfields_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/deferred_lib.scala compiled by scalac into a jar: traits with deferred and abstract
# givens, which a class of another build implements.
deferred_lib_jar() {
  local src=tests/support/deferred_lib.scala
  local jar=$scratch/deferred-lib.jar
  local dir=$scratch/deferred-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/deferred_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/outer_lib.scala compiled by scalac into a jar: a trait nested in a trait, with
# scalac's name for its outer accessor.
outer_lib_jar() {
  local src=tests/support/outer_lib.scala
  local jar=$scratch/outer-lib.jar
  local dir=$scratch/outer-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/outer_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/unicode_lib.scala compiled by scalac into a jar: a class whose name holds a combining
# mark, which its class file's name keeps.
unicode_lib_jar() {
  local src=tests/support/unicode_lib.scala
  local jar=$scratch/unicode-lib.jar
  local dir=$scratch/unicode-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    # The class file's name holds the mark: scalac writes it only under a UTF-8 locale.
    LC_ALL=C.UTF-8 timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/unicode_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/defaults_lib.scala compiled by scalac into a jar: constructors with defaults, their
# getters scalac's.
defaults_lib_jar() {
  local src=tests/support/defaults_lib.scala
  local jar=$scratch/defaults-lib.jar
  local dir=$scratch/defaults-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/defaults_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/given_fold_lib.scala compiled by scalac into a jar: givens and values a client reads through an inline call.
given_fold_lib_jar() {
  local src=tests/support/given_fold_lib.scala
  local jar=$scratch/givenfold-lib.jar
  local dir=$scratch/givenfold-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/given_fold_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/quote_nest_lib.scala compiled by scalac into a jar: a macro's nested quote pattern naming an outer one's type.
quote_nest_lib_jar() {
  local src=tests/support/quote_nest_lib.scala
  local jar=$scratch/quotenest-lib.jar
  local dir=$scratch/quotenest-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/quote_nest_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/alias_val_lib.scala compiled by scalac into a jar: a given class typed through the library's alias of a
# val's singleton type, the val an object's that a program over the jar defines again.
alias_val_lib_jar() {
  local src=tests/support/alias_val_lib.scala
  local jar=$scratch/aliasval-lib.jar
  local dir=$scratch/aliasval-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/alias_val_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/alias_top_lib.scala compiled by scalac into a jar: as alias_val_lib.scala, the alias at the top level of
# the library's package.
alias_top_lib_jar() {
  local src=tests/support/alias_top_lib.scala
  local jar=$scratch/aliastop-lib.jar
  local dir=$scratch/aliastop-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/alias_top_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/alias_imported_lib.scala compiled by scalac into a jar: as alias_val_lib.scala, the alias a member of
# another object, imported and written as an identifier.
alias_imported_lib_jar() {
  local src=tests/support/alias_imported_lib.scala
  local jar=$scratch/aliasimp-lib.jar
  local dir=$scratch/aliasimp-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/alias_imported_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/alias_given_lib.scala compiled by scalac into a jar: three givens whose signature names the library's
# alias of a val's singleton type (a using clause of a given class, of an alias given, a refined result).
alias_given_lib_jar() {
  local src=tests/support/alias_given_lib.scala
  local jar=$scratch/aliasgiven-lib.jar
  local dir=$scratch/aliasgiven-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/alias_given_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/toplevel_members_lib.scala compiled by scalac into a jar: an extension and two givens a package
# declares at its top level, members of the file's package object.
toplevel_members_lib_jar() {
  local src=tests/support/toplevel_members_lib.scala
  local jar=$scratch/toplevel-lib.jar
  local dir=$scratch/toplevel-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/toplevel_members_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/erased_overloads_lib.scala compiled by scalac into a jar: overloads scala-library's erasure tells apart.
erased_overloads_lib_jar() {
  local src=tests/support/erased_overloads_lib.scala
  local jar=$scratch/erasedoverloads-lib.jar
  local dir=$scratch/erasedoverloads-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/erased_overloads_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/std_defaults_lib.scala compiled by scalac into a jar: bodies that pass the getters of the
# standard library's defaults.
std_defaults_lib_jar() {
  local src=tests/support/std_defaults_lib.scala
  local jar=$scratch/stddefaults-lib.jar
  local dir=$scratch/stddefaults-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/std_defaults_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/missing_dep/A.scala compiled by scalac against the classes of tests/support/missing_dep/dep/B.scala,
# into a jar without them: inline bodies naming a class their user's class path does not hold.
missingdep_lib_jar() {
  local src=tests/support/missing_dep
  local jar=$scratch/missingdep-lib.jar
  local work=$scratch/missingdep-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    rm -rf "${work:?}" && mkdir -p "$work/dep" "$work/lib"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws-dep" -d "$work/dep" "$src/dep/B.scala" > /dev/null 2>&1 \
      && timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws-lib" --classpath "$work/dep" -d "$work/lib" "$src/A.scala" > /dev/null 2>&1 \
      && dir_jar "$work/lib" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "${work:?}"
  fi
  echo "$jar"
}
# tests/support/missing_class_mixed's Scala object and Java class, compiled by scalac and javac against its Gone2, into
# a jar without Gone2: a class missing from the class path that a TASTy file and a Java signature both name.
missingclass_mixed_jar() {
  local src=tests/support/missing_class_mixed
  local jar=$scratch/missingclass-mixed.jar
  local work=$scratch/missingclass-mixed.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.java' -o -newer "$jar" -name '*.scala')" ]; then
    rm -rf "${work:?}" && mkdir -p "$work/classes"
    timeout 200 scala-cli --power compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q --workspace "$work/ws" -d "$work/classes" "$src/Gone2.scala" "$src/Uses.scala" > /dev/null 2>&1 \
      && timeout 120 "$fixture_javac" --release 17 -nowarn -cp "$work/classes:$(scala_library_jar)" -d "$work/classes" "$src/JRef.java" > /dev/null 2>&1 \
      && rm -f "${work:?}/classes/lib2/Gone2.class" "${work:?}/classes/lib2/Gone2.tasty" \
      && dir_jar "$work/classes" "$jar.$$" && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "${work:?}"
  fi
  echo "$jar"
}
# tests/support/object_init_lib.scala compiled by scalac into a jar: objects that run code when first loaded.
object_init_lib_jar() {
  local src=tests/support/object_init_lib.scala
  local jar=$scratch/object-init-lib.jar
  local dir=$scratch/object-init-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/object_init_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/lazyorder_lib.scala compiled by scalac into a jar: an object's lazy vals.
lazyorder_lib_jar() {
  local src=tests/support/lazyorder_lib.scala
  local jar=$scratch/lazyorder-lib.jar
  local dir=$scratch/lazyorder-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/lazyorder_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/ctorinit_lib.scala compiled by scalac into a jar: constructors whose statements read a val
# the template defines before them.
ctorinit_lib_jar() {
  local src=tests/support/ctorinit_lib.scala
  local jar=$scratch/ctorinit-lib.jar
  local dir=$scratch/ctorinit-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/ctorinit_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/depfun_lib.scala compiled by scalac into a jar: dependent function types in TASTy.
depfun_lib_jar() {
  local src=tests/support/depfun_lib.scala
  local jar=$scratch/depfun-lib.jar
  local dir=$scratch/depfun-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/depfun_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/lazyval_lib.scala compiled by scalac into a jar: vals of a class a subclass overrides.
lazyval_lib_jar() {
  local src=tests/support/lazyval_lib.scala
  local jar=$scratch/lazyval-lib.jar
  local dir=$scratch/lazyval-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/lazyval_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/lazy_inline_lib.scala compiled by scalac into a jar: inline methods declaring a local lazy val.
lazy_inline_lib_jar() {
  local src=tests/support/lazy_inline_lib.scala
  local jar=$scratch/lazy-inline-lib.jar
  local dir=$scratch/lazy-inline-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/lazy_inline_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/body_casts_lib.scala compiled by scalac into a jar: a GADT cast and a local case class's
# defaults in bodies.
bodycasts_lib_jar() {
  local src=tests/support/body_casts_lib.scala
  local jar=$scratch/bodycasts-lib.jar
  local dir=$scratch/bodycasts-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/body_casts_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/regroup/<name>.scala compiled by scalac into a jar, with the jars it names after it on
# its class path: a_v1 and a_v2, two versions of a library, and b, compiled against a_v1 (a library run
# with a later version of its dependency than it was compiled against, munit-cats-effect's over munit).
regroup_jar() {
  local name=$1 src=tests/support/regroup/$1.scala
  shift
  local jar=$scratch/regroup-$name.jar
  local dir=$scratch/regroup-$name.$$
  local deps=()
  for d in "$@"; do deps+=(--jar "$(regroup_jar "$d")"); done
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/$name.scala" "${deps[@]}" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/companion_method_lib.scala compiled by scalac into a jar: an object and a method of
# one name in an object (scalacheck's `Seed`).
companion_method_lib_jar() {
  local src=tests/support/companion_method_lib.scala
  local jar=$scratch/companionmethod-lib.jar
  local dir=$scratch/companionmethod-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/companion_method_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# The Java-style enum of the separate-compilation case, compiled by scalac.
java_enum_lib_jar() {
  local src=tests/modules/java_enum_product/a/Color.scala
  local jar=$scratch/java-enum-lib.jar dir=$scratch/java-enum-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/" &&
      timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/Color.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "${dir:?}"
  fi
  echo "$jar"
}
# Enum value cases whose parent calls are read from scalac's TASTy.
enum_parent_jar() {
  local src=$2 jar=$scratch/$1.jar dir=$scratch/$1.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/E.scala" &&
      timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/E.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "${dir:?}"
  fi
  echo "$jar"
}
# tests/support/universal_equality_lib.scala compiled by scalac into a jar: universal traits that
# override `equals` and `hashCode`.
universal_equality_lib_jar() {
  local src=tests/support/universal_equality_lib.scala
  local jar=$scratch/universal-equality-lib.jar
  local dir=$scratch/universal-equality-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/universal_equality_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/joined_function_lib.scala compiled by scalac into a jar: a class that is a function
# and has a trait's `apply` of another parameter.
joined_function_lib_jar() {
  local src=tests/support/joined_function_lib.scala
  local jar=$scratch/joined-function-lib.jar
  local dir=$scratch/joined-function-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/joined_function_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/nestedcompanion_lib.scala compiled by scalac into a jar: case classes nested in
# traits whose companions the traits' bodies apply, run by a macro (chimney's shape).
nestedcompanion_lib_jar() {
  local src=tests/support/nestedcompanion_lib.scala
  local jar=$scratch/nestedcompanion-lib.jar
  local dir=$scratch/nestedcompanion-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/nestedcompanion_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/javareview_lib.scala compiled by scalac into a jar: a Scala 3 class of a `java.*`
# package that is no JDK class's.
javareview_lib_jar() {
  local src=tests/support/javareview_lib.scala
  local jar=$scratch/javareview-lib.jar
  local dir=$scratch/javareview-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/javareview_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/inline_bodies_lib.scala compiled by scalac into a jar: inline bodies expanded from the
# definition's typing read from scalac's pickles.
inline_bodies_lib_jar() {
  local src=tests/support/inline_bodies_lib.scala
  local jar=$scratch/inline-bodies-lib.jar
  local dir=$scratch/inline-bodies-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/inline_bodies_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/round_demand_lib (two files: a macro of the library's and a body that calls it) compiled by scalac
# into a jar: bodies, a class, a default argument and a macro's call that a macro's run reaches first inside a
# file's round of the inlining phase.
round_demand_lib_jar() {
  local src=tests/support/round_demand_lib
  local jar=$scratch/round-demand-lib.jar
  local dir=$scratch/round-demand-lib.$$
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -name '*.scala' -newer "$jar")" ]; then
    mkdir -p "$dir" && cp "$src"/*.scala "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/view_lib.scala compiled by scalac into a jar: what the loader's lock holder types while
# a worker holds its own equivalent (the parallel typer's views).
view_lib_jar() {
  local src=tests/support/view_lib.scala
  local jar=$scratch/view-lib.jar
  local dir=$scratch/view-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/view_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/extend_lib.scala compiled by scalac into a jar: a library's classes extending
# PartialFunction and ClassTag, and its view results.
extend_lib_jar() {
  local src=tests/support/extend_lib.scala
  local jar=$scratch/extend-lib.jar
  local dir=$scratch/extend-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/extend_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/bound_argument_lib.scala compiled by scalac into a jar: objects whose loading shows, called
# with arguments bound before them.
bound_argument_lib_jar() {
  local src=tests/support/bound_argument_lib.scala
  local jar=$scratch/bound-argument-lib.jar
  local dir=$scratch/bound-argument-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/bound_argument_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/library_object_vals_lib.scala compiled by scalac into a jar: objects whose load runs an
# initialiser or a statement.
library_object_vals_lib_jar() {
  local src=tests/support/library_object_vals_lib.scala
  local jar=$scratch/library-object-vals-lib.jar
  local dir=$scratch/library-object-vals-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/library_object_vals_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/predef_lib.scala compiled by scalac into a jar: bodies through scala-library's Predef.
predef_lib_jar() {
  local src=tests/support/predef_lib.scala
  local jar=$scratch/predef-lib.jar
  local dir=$scratch/predef-lib.$$
  if [ ! -f "$jar" ] || [ "$src" -nt "$jar" ]; then
    mkdir -p "$dir" && cp "$src" "$dir/"
    timeout 200 scala-cli --power package --library -S "${SCALA_VERSION:-3.8.4}" "$dir/predef_lib.scala" --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
    rm -rf "$dir"
  fi
  echo "$jar"
}
# tests/support/scala2_lib/, a library compiled by Scala 2.13 (its class files carry pickles and
# no TASTy), as a jar.
scala2_lib_jar() {
  local src=tests/support/scala2_lib
  local jar=$scratch/scala2-lib.jar
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    timeout 200 scala-cli --power package --library -S 2.13.16 "$src"/*.scala --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
  fi
  echo "$jar"
}
# tests/support/scala2_traits/, a Scala 2.13 library of traits alone (no module class), as a jar.
scala2_traits_jar() {
  local src=tests/support/scala2_traits
  local jar=$scratch/scala2-traits.jar
  if [ ! -f "$jar" ] || [ -n "$(find "$src" -newer "$jar" -name '*.scala')" ]; then
    timeout 200 scala-cli --power package --library -S 2.13.16 "$src"/*.scala --server=false -q -o "$jar.$$" -f > /dev/null 2>&1 \
      && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
  fi
  echo "$jar"
}
# scala2-traits with tests/support/scala2_traits_pad's Java classes stored first: a jar whose first class files are
# Java's, each class of it Scala 2's or not by its own class file.
scala2_traits_padded_jar() {
  local traits pad=tests/support/scala2_traits_pad
  traits=$(scala2_traits_jar)
  local jar=$scratch/scala2-traits-padded.jar
  [ -f "$traits" ] || { echo "$jar"; return; }
  if [ ! -f "$jar" ] || [ "$traits" -nt "$jar" ] || [ -n "$(find "$pad" -newer "$jar" -name '*.java')" ]; then
    local work=$jar.$$.d
    rm -rf "$work" && mkdir -p "$work"
    if timeout 60 javac --release 8 -nowarn -d "$work" "$pad"/*.java > /dev/null 2>&1; then
      python3 - "$work" "$traits" "$jar.$$" <<'PY' && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
import os, sys, zipfile
work, traits, out = sys.argv[1:4]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, _, files in sorted(os.walk(work)):
        for f in sorted(files):
            path = os.path.join(root, f)
            z.write(path, os.path.relpath(path, work))
    with zipfile.ZipFile(traits) as t:
        for info in t.infolist():
            z.writestr(info, t.read(info.filename))
PY
    fi
    rm -rf "$work"
  fi
  echo "$jar"
}
# scala2-traits-padded with tests/support/scala2_traits_pad/Other.scala compiled by scalac 3 added, its class file
# and TASTy: a jar of Scala 2 traits, Java classes and a Scala 3 class.
scala2_traits_mixed_jar() {
  local padded src=tests/support/scala2_traits_pad/Other.scala
  padded=$(scala2_traits_padded_jar)
  local jar=$scratch/scala2-traits-mixed.jar
  [ -f "$padded" ] || { echo "$jar"; return; }
  if [ ! -f "$jar" ] || [ "$padded" -nt "$jar" ] || [ "$src" -nt "$jar" ]; then
    local work=$jar.$$.d
    rm -rf "$work" && mkdir -p "$work"
    cp "$src" "$work/"
    if timeout 200 scala-cli compile -S "${SCALA_VERSION:-3.8.4}" --server=false -q "$work/Other.scala" -d "$work/out" > /dev/null 2>&1; then
      python3 - "$padded" "$work/out" "$jar.$$" <<'PY' && jar_publish "$jar.$$" "$jar" || rm -f "$jar.$$" "$jar"
import os, sys, zipfile
padded, out, dest = sys.argv[1:4]
with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
    with zipfile.ZipFile(padded) as p:
        for info in p.infolist():
            z.writestr(info, p.read(info.filename))
    for root, _, files in sorted(os.walk(out)):
        for f in sorted(files):
            if f.endswith(".class") or f.endswith(".tasty"):
                path = os.path.join(root, f)
                z.write(path, os.path.relpath(path, out))
PY
    fi
    rm -rf "$work"
  fi
  echo "$jar"
}
# tests/support/places_lib (its README): the library compiled by scalac against decl_v1/, as
# places-lib-1.0.jar with places-lib-1.0-sources.jar beside it (lib/'s files under pl/), the same jar
# alone in another directory (places-lib-nosrc), and decl/ as places-decl-1.0.jar, which the tests
# read the library against.
places_lib_build() {
  local src=tests/support/places_lib
  local dir=$scratch/places
  local stamp=$dir/built
  # A jar of the three gone (jar_of_unlocked clears one another build left) is built again, as any builder's is.
  if [ ! -f "$stamp" ] || [ ! -f "$dir/with-sources/places-lib-1.0.jar" ] || [ ! -f "$dir/without-sources/places-lib-1.0.jar" ] ||
    [ ! -f "$dir/places-decl-1.0.jar" ] || [ -n "$(find "$src" -newer "$stamp" -name '*.scala')" ]; then
    local work=$dir.$$
    rm -rf "$work" && mkdir -p "$work/with-sources" "$work/without-sources" "$work/ws"
    local s=${SCALA_VERSION:-3.8.4}
    cp -R "$src" "$work/src"
    (cd "$work/src" \
      && timeout 200 scala-cli --power compile -S "$s" --server=false -q decl_v1 -d "$work/decl-v1" > /dev/null 2>&1 \
      && timeout 200 scala-cli --power compile -S "$s" --server=false -q --classpath "$work/decl-v1" lib -d "$work/lib" > /dev/null 2>&1 \
      && timeout 200 scala-cli --power compile -S "$s" --server=false -q decl -d "$work/decl" > /dev/null 2>&1) || { rm -rf "$work"; return; }
    python3 - "$work" <<'PY' || { rm -rf "$work"; return; }
import os, sys, zipfile
d = sys.argv[1]
def jar(path, root, keep):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for base, _, files in sorted(os.walk(root)):
            for f in sorted(files):
                rel = os.path.relpath(os.path.join(base, f), root)
                if keep(rel):
                    z.write(os.path.join(base, f), rel)
jar(f'{d}/with-sources/places-lib-1.0.jar', f'{d}/lib', lambda r: r.startswith('pl/') and not r.startswith('pl/PlBox'))
jar(f'{d}/with-sources/places-lib-1.0-sources.jar', f'{d}/src/lib', lambda r: r.endswith('.scala'))
jar(f'{d}/without-sources/places-lib-1.0.jar', f'{d}/lib', lambda r: r.startswith('pl/') and not r.startswith('pl/PlBox'))
jar(f'{d}/places-decl-1.0.jar', f'{d}/decl', lambda r: r.startswith('pl/'))
PY
    touch "$work/built"
    rm -rf "$dir.old"
    [ -d "$dir" ] && mv "$dir" "$dir.old"
    mv "$work" "$dir" && rm -rf "$dir.old"
  fi
}
places_lib_jar() {
  places_lib_build
  echo "$scratch/places/with-sources/places-lib-1.0.jar"
}
places_lib_nosrc_jar() {
  places_lib_build
  echo "$scratch/places/without-sources/places-lib-1.0.jar"
}
places_decl_jar() {
  places_lib_build
  echo "$scratch/places/places-decl-1.0.jar"
}
# jar_of <name>: the jar's path, built where this file builds it, once however many ask at once (above).
jar_of() {
  local name=$1 dir=$scratch/locks before now path code
  maven_jar "$name" && return 0
  # asked without the lock, so the stamp is jar_of_unlocked's to write, even inside a builder that a locked jar_of runs
  command -v flock > /dev/null 2>&1 && mkdir -p "$dir" 2> /dev/null || { JAR_STAMP_BY_LOCK= jar_of_unlocked "$name"; return; }
  # what this asker sees when it asks, before it waits: the jar's stamp and the inputs (the fingerprint taken outside
  # the lock, so that the askers of one jar do not wait for each other's)
  before=$(jar_stamp "$dir/$name.built")
  now=$(jar_inputs)
  path=$(
    exec 9>> "$dir/$name.lock" && flock 9 || exit 99
    after=$(jar_stamp "$dir/$name.built")
    # another process published this jar while this one waited, made from the inputs this one saw: that build
    if [ -n "$after" ] && [ "$after" != "$before" ] && IFS=$'\t' read -r built inputs < "$dir/$name.built" &&
      [ -n "$now" ] && [ "$inputs" = "$now" ] && [ -e "$built" ]; then
      echo "$built"
      exit 0
    fi
    built=$(JAR_INPUTS_NOW=$now JAR_STAMP_BY_LOCK=1 jar_of_unlocked "$name") || exit $?
    # the build's stamp, published under the lock: what the askers waiting on it read (`after` above)
    jar_record "$name" "$built" "$now"
    echo "$built"
  )
  code=$?
  [ $code != 99 ] || { JAR_STAMP_BY_LOCK= jar_of_unlocked "$name"; return; }
  [ -z "$path" ] || echo "$path"
  return $code
}
# A jar of the tree's own builders is the tree's to make, from the inputs of this asking (a coursier jar not in the
# cache is `maven_jar`'s path, which jars_of tells apart). jar_build is the dispatch. Its file stands where THIS call
# wrote it, or where the stamp of the last build of this name (`$scratch/locks/<name>.built`, the path and the inputs
# it was made from) names it with the inputs seen now: a builder that keeps its last jar and fails to make a new one
# never hands that jar on. A file of another build is removed and the builder runs again; a builder that then leaves
# no file prints nothing and fails, naming the jar on stderr. A source directory (`javafixdir`) is no build.
# JAR_INPUTS_NOW: the inputs jar_of read before it waited (computed here where unset). The stamp is written by whoever
# holds the asking: jar_of under its lock (JAR_STAMP_BY_LOCK), else this function, asked without one.
jar_of_unlocked() {
  maven_jar "$1" && return 0
  local built start inputs=${JAR_INPUTS_NOW:-}
  start=$(date +%s.%N)
  built=$(jar_build "$1") || return $?
  [ -d "$built" ] && { echo "$built"; return 0; }
  if [ -e "$built" ] && ! jar_written_since "$built" "$start"; then
    [ -n "$inputs" ] || inputs=$(jar_inputs)
    if ! jar_made_from "$1" "$built" "$inputs"; then
      rm -f -- "${built:?}"
      start=$(date +%s.%N)
      built=$(jar_build "$1") || return $?
    fi
  fi
  [ -e "$built" ] || { echo "jars: $1 not built: its builder left no $built" >&2; return 1; }
  [ -n "${JAR_STAMP_BY_LOCK:-}" ] || jar_record "$1" "$built" "${inputs:-$(jar_inputs)}"
  echo "$built"
}
# jar_written_since <file> <seconds since the epoch, with a fraction>: whether the file's modification is that time
# or later (a build of this call; a published jar is renamed into place, its time its writing's).
jar_written_since() {
  local m
  m=$(stat -c '%.9Y' "$1" 2> /dev/null || stat -f '%Fm' "$1" 2> /dev/null) || return 1
  awk -v m="$m" -v s="$2" 'BEGIN { exit !(m + 0 >= s + 0) }'
}
# jar_made_from <name> <path> <inputs>: whether the last build of the name recorded that path from those inputs.
jar_made_from() {
  local recorded built inputs
  recorded=$scratch/locks/$1.built
  [ -f "$recorded" ] && IFS=$'\t' read -r built inputs < "$recorded" && [ "$built" = "$2" ] && [ -n "$3" ] && [ "$inputs" = "$3" ]
}
# jar_record <name> <path> <inputs>: the build's stamp, renamed into place.
jar_record() {
  local dir=$scratch/locks
  mkdir -p "$dir" 2> /dev/null && printf '%s\t%s\n' "$2" "$3" > "$dir/$1.built.$BASHPID" && mv -f "$dir/$1.built.$BASHPID" "$dir/$1.built"
}
jar_build() {
  case $1 in
    fixtures) fixtures_jar ;;
    fixtures-shadow) fixtures_shadow_jar ;;
    fixtures-rdecl) fixtures_rdecl_jar ;;
    fixtures-jvm) fixtures_jvm_jar ;;
    javafix) javafix_jar ;;
    javafixdir) echo tests/classfile/fixtures ;;
    abi-callbacks-lib) abi_callbacks_jar ;;
    object-init-lib) object_init_lib_jar ;;
    typetest-lib) typetest_lib_jar ;;
    jdkparent-lib) jdkparent_lib_jar ;;
    quote-patterns33-lib) quote_patterns33_lib_jar ;;
    callable-lib) callable_lib_jar ;;
    package-overloads-lib) package_overloads_lib_jar ;;
    ctor-lib) ctor_lib_jar ;;
    bundle-lib) bundle_jar ;;
    reflect-lib) reflect_lib_jar ;;
    erasure-lib) erasure_lib_jar ;;
    vctraits-lib) vctraits_lib_jar ;;
    traitfields-lib) traitfields_lib_jar ;;
    deferred-lib) deferred_lib_jar ;;
    outer-lib) outer_lib_jar ;;
    unicode-lib) unicode_lib_jar ;;
    defaults-lib) defaults_lib_jar ;;
    givenfold-lib) given_fold_lib_jar ;;
    stddefaults-lib) std_defaults_lib_jar ;;
    erasedoverloads-lib) erased_overloads_lib_jar ;;
    quotenest-lib) quote_nest_lib_jar ;;
    aliasval-lib) alias_val_lib_jar ;;
    aliastop-lib) alias_top_lib_jar ;;
    aliasimp-lib) alias_imported_lib_jar ;;
    aliasgiven-lib) alias_given_lib_jar ;;
    toplevel-lib) toplevel_members_lib_jar ;;
    missingdep-lib) missingdep_lib_jar ;;
    missingclass-mixed) missingclass_mixed_jar ;;
    predef-lib) predef_lib_jar ;;
    depfun-lib) depfun_lib_jar ;;
    inlinebodies-lib) inline_bodies_lib_jar ;;
    rounddemand-lib) round_demand_lib_jar ;;
    lazyorder-lib) lazyorder_lib_jar ;;
    ctorinit-lib) ctorinit_lib_jar ;;
    view-lib) view_lib_jar ;;
    nestedcompanion-lib) nestedcompanion_lib_jar ;;
    javareview-lib) javareview_lib_jar ;;
    hiddenowner-lib) hidden_owner_jar ;;
    valuequalifier-lib) scalac_trait_jar valuequalifier ;;
    valuequalifier-scalac) scalac_use_jar valuequalifier valuequalifier-lib ;;
    bridgetrait-lib) bridge_trait_jar ;;
    inlineabi-v1) inline_abi_jar v1 ;;
    inlineabi-v2) inline_abi_jar v2 ;;
    throwsclone-lib) throws_clone_jar ;;
    javadefault-lib) java_default_jar ;;
    javadefault-scalac) scalac_use_jar javadefault javadefault-lib ;;
    nesting-lib) java_nesting_jar ;;
    javactors-lib) java_ctors_jar ;;
    lonesurrogate-lib) lone_surrogate_jar ;;
    bodylessjava-lib) bodyless_java_jar ;;
    ctorbodies-lib) ctor_bodies_jar ;;
    pstraits-lib) printstream_traits_jar ;;
    reportercontract-lib) reporter_contract_jar ;;
    inlinecopy-p2) inline_copy_p2_jar ;;
    inlinecopy-b) inline_copy_b_jar ;;
    stubparent-lib) java_stub_parent_jar ;;
    genericclone-lib) scalac_trait_jar genericclone ;;
    genericclone-scalac) scalac_use_jar genericclone genericclone-lib ;;
    polyclone-lib) scalac_trait_jar polyclone ;;
    polyclone-scalac) scalac_use_jar polyclone polyclone-lib ;;
    mixedclone-lib) scalac_trait_jar mixedclone ;;
    privateclone-lib) scalac_trait_jar privateclone ;;
    privateclone-scalac) scalac_use_jar privateclone privateclone-lib ;;
    parammeta-lib) param_meta_jar ;;
    parammeta-scalac) scalac_use_jar parammeta parammeta-lib ;;
    companionmethod-lib) companion_method_lib_jar ;;
    java-enum-lib) java_enum_lib_jar ;;
    java-enum-mixed) enum_parent_jar "$1" tests/modules/java_enum_mixed/a/E.scala ;;
    enum-mixed) enum_parent_jar "$1" tests/modules/enum_mixed/a/E.scala ;;
    java-enum-refused-parent) enum_parent_jar "$1" tests/support/java_enum_refused_parent.scala ;;
    universal-equality-lib) universal_equality_lib_jar ;;
    joined-function-lib) joined_function_lib_jar ;;
    lazyval-lib) lazyval_lib_jar ;;
    lazy-inline-lib) lazy_inline_lib_jar ;;
    bodycasts-lib) bodycasts_lib_jar ;;
    regroup-a1) regroup_jar a_v1 ;;
    regroup-a2) regroup_jar a_v2 ;;
    regroup-b) regroup_jar b a_v1 ;;
    extend-lib) extend_lib_jar ;;
    bound-argument-lib) bound_argument_lib_jar ;;
    library-object-vals-lib) library_object_vals_lib_jar ;;
    state-lib) state_lib_jar ;;
    scala2-lib) scala2_lib_jar ;;
    scala2-traits) scala2_traits_jar ;;
    scala2-traits-padded) scala2_traits_padded_jar ;;
    scala2-traits-mixed) scala2_traits_mixed_jar ;;
    universal-lib) universal_lib_jar ;;
    places-lib) places_lib_jar ;;
    places-lib-nosrc) places_lib_nosrc_jar ;;
    places-decl) places_decl_jar ;;
    *) echo "unknown jar $1" >&2; exit 2 ;;
  esac
}
# jar_builds <name>: whether the tree builds a jar of that name, that is, whether jar_build's dispatch has an arm for
# it. The arms are read from the dispatch itself (bash's own listing of the function, a pattern a line), so that the
# names are written once, where their builders are.
jar_builds() {
  [ -n "$1" ] || return 1
  [ -n "${JAR_BUILT_NAMES:-}" ] || JAR_BUILT_NAMES=" $(declare -f jar_build | sed -n 's/^ *\([^ (*][^)]*\))$/\1/p' | tr '|\n' '  ' | tr -s ' ') "
  case $JAR_BUILT_NAMES in
    *" $1 "*) return 0 ;;
    *) return 1 ;;
  esac
}
# jar_known <name>: whether the name names a jar: one of the Maven cache (maven_jar) or one the tree builds
# (jar_builds). Any other name names nothing to fetch or build.
jar_known() {
  maven_jar "$1" > /dev/null || jar_builds "$1"
}
# maven_jar <name>: the jar of a name that is a file of the Maven cache (its coordinates' path under M2), which this
# file never builds (bench/actions/jars.sh fetch fetches them); nothing, and a failure, for any other name. jar_of
# answers these as they are, without a lock or a fingerprint: a lookup builds nothing.
maven_jar() {
  case $1 in
    zio-jvm) echo "$M2/dev/zio/zio_3/2.1.26/zio_3-2.1.26.jar" ;;
    decline-jvm) echo "$M2/com/monovore/decline_3/2.6.2/decline_3-2.6.2.jar" ;;
    geny-jvm) echo "$M2/com/lihaoyi/geny_3/1.1.1/geny_3-1.1.1.jar" ;;
    os-lib-jvm) echo "$M2/com/lihaoyi/os-lib_3/0.11.8/os-lib_3-0.11.8.jar" ;;
    os-zip-jvm) echo "$M2/com/lihaoyi/os-zip/0.11.8/os-zip-0.11.8.jar" ;;
    magnolia1318-jvm) echo "$M2/com/softwaremill/magnolia1_3/magnolia_3/1.3.18/magnolia_3-1.3.18.jar" ;;
    sttp-client4-core-jvm) echo "$M2/com/softwaremill/sttp/client4/core_3/4.0.26/core_3-4.0.26.jar" ;;
    sttp-client4-zio-jvm) echo "$M2/com/softwaremill/sttp/client4/zio_3/4.0.26/zio_3-4.0.26.jar" ;;
    sttp-shared-zio-jvm) echo "$M2/com/softwaremill/sttp/shared/zio_3/1.5.2/zio_3-1.5.2.jar" ;;
    sttp-model-core-1717-jvm) echo "$M2/com/softwaremill/sttp/model/core_3/1.7.17/core_3-1.7.17.jar" ;;
    zio-interop-reactivestreams-jvm) echo "$M2/dev/zio/zio-interop-reactivestreams_3/2.0.2/zio-interop-reactivestreams_3-2.0.2.jar" ;;
    zio-managed-jvm) echo "$M2/dev/zio/zio-managed_3/2.1.23/zio-managed_3-2.1.23.jar" ;;
    jline-jdk8-jvm) echo "$M2/org/jline/jline/3.27.1/jline-3.27.1-jdk8.jar" ;;
    reactive-streams-jvm) echo "$M2/org/reactivestreams/reactive-streams/1.0.4/reactive-streams-1.0.4.jar" ;;
    scodec-bits-jvm) echo "$M2/org/scodec/scodec-bits_3/1.2.4/scodec-bits_3-1.2.4.jar" ;;
    algebra-jvm) echo "$M2/org/typelevel/algebra_3/2.13.0/algebra_3-2.13.0.jar" ;;
    cats-collections-core-jvm) echo "$M2/org/typelevel/cats-collections-core_3/0.9.10/cats-collections-core_3-0.9.10.jar" ;;
    idna4s-core-jvm) echo "$M2/org/typelevel/idna4s-core_3/0.1.0/idna4s-core_3-0.1.0.jar" ;;
    zio-stacktracer-jvm) echo "$M2/dev/zio/zio-stacktracer_3/2.1.26/zio-stacktracer_3-2.1.26.jar" ;;
    zio-internal-macros-jvm) echo "$M2/dev/zio/zio-internal-macros_3/2.1.26/zio-internal-macros_3-2.1.26.jar" ;;
    izumi-reflect-jvm) echo "$M2/dev/zio/izumi-reflect_3/3.0.9/izumi-reflect_3-3.0.9.jar" ;;
    izumi-reflect-boopickle-jvm) echo "$M2/dev/zio/izumi-reflect-thirdparty-boopickle-shaded_3/3.0.9/izumi-reflect-thirdparty-boopickle-shaded_3-3.0.9.jar" ;;
    chimney-jvm) echo "$M2/io/scalaland/chimney_3/1.11.0/chimney_3-1.11.0.jar" ;;
    chimney-macro-commons-jvm) echo "$M2/io/scalaland/chimney-macro-commons_3/2.2.0/chimney-macro-commons_3-2.2.0.jar" ;;
    tapir-core-jvm) echo "$M2/com/softwaremill/sttp/tapir/tapir-core_3/1.13.29/tapir-core_3-1.13.29.jar" ;;
    magnolia123-jvm) echo "$M2/com/softwaremill/magnolia1_3/magnolia_3/1.3.23/magnolia_3-1.3.23.jar" ;;
    sttp-model-core-jvm) echo "$M2/com/softwaremill/sttp/model/core_3/1.7.18/core_3-1.7.18.jar" ;;
    sttp-shared-core-jvm) echo "$M2/com/softwaremill/sttp/shared/core_3/1.5.2/core_3-1.5.2.jar" ;;
    sttp-shared-ws-jvm) echo "$M2/com/softwaremill/sttp/shared/ws_3/1.5.2/ws_3-1.5.2.jar" ;;
    scala-collection-compat-jvm) echo "$M2/org/scala-lang/modules/scala-collection-compat_3/2.14.0/scala-collection-compat_3-2.14.0.jar" ;;
    scala-library-213) echo "$M2/org/scala-lang/scala-library/2.13.18/scala-library-2.13.18.jar" ;;
    scala-library) echo "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" ;;
    tasty-inspector) echo "$M2/org/scala-lang/scala3-tasty-inspector_3/3.8.4/scala3-tasty-inspector_3-3.8.4.jar" ;;
    scalajs-library) echo "$M2/org/scala-js/scalajs-library_2.13/1.22.0/scalajs-library_2.13-1.22.0.jar" ;;
    scalatest-core) echo "$M2/org/scalatest/scalatest-core_3/3.2.20/scalatest-core_3-3.2.20.jar" ;;
    scalatest-matchers-core) echo "$M2/org/scalatest/scalatest-matchers-core_3/3.2.20/scalatest-matchers-core_3-3.2.20.jar" ;;
    scalatest-shouldmatchers) echo "$M2/org/scalatest/scalatest-shouldmatchers_3/3.2.20/scalatest-shouldmatchers_3-3.2.20.jar" ;;
    scalatest-mustmatchers) echo "$M2/org/scalatest/scalatest-mustmatchers_3/3.2.20/scalatest-mustmatchers_3-3.2.20.jar" ;;
    scalatest-compatible) echo "$M2/org/scalatest/scalatest-compatible/3.2.20/scalatest-compatible-3.2.20.jar" ;;
    scalactic) echo "$M2/org/scalactic/scalactic_3/3.2.20/scalactic_3-3.2.20.jar" ;;
    junit) echo "$M2/junit/junit/4.13.2/junit-4.13.2.jar" ;;
    cats-kernel) echo "$M2/org/typelevel/cats-kernel_3/2.13.0/cats-kernel_3-2.13.0.jar" ;;
    cats-core) echo "$M2/org/typelevel/cats-core_3/2.13.0/cats-core_3-2.13.0.jar" ;;
    circe-numbers) echo "$M2/io/circe/circe-numbers_3/0.14.16/circe-numbers_3-0.14.16.jar" ;;
    circe-core) echo "$M2/io/circe/circe-core_3/0.14.16/circe-core_3-0.14.16.jar" ;;
    circe-generic) echo "$M2/io/circe/circe-generic_3/0.14.16/circe-generic_3-0.14.16.jar" ;;
    zio-json) echo "$M2/dev/zio/zio-json_sjs1_3/0.9.2/zio-json_sjs1_3-0.9.2.jar" ;;
    zio-json-jvm) echo "$M2/dev/zio/zio-json_3/0.9.2/zio-json_3-0.9.2.jar" ;;
    zio-streams-jvm) echo "$M2/dev/zio/zio-streams_3/2.1.26/zio-streams_3-2.1.26.jar" ;;
    zio-interop-cats-jvm) echo "$M2/dev/zio/zio-interop-cats_3/23.1.0.13/zio-interop-cats_3-23.1.0.13.jar" ;;
    zio-interop-tracer-jvm) echo "$M2/dev/zio/zio-interop-tracer_3/23.1.0.13/zio-interop-tracer_3-23.1.0.13.jar" ;;
    zio-test-jvm) echo "$M2/dev/zio/zio-test_3/2.1.26/zio-test_3-2.1.26.jar" ;;
    magnolia-jvm) echo "$M2/com/softwaremill/magnolia1_3/magnolia_3/1.3.23/magnolia_3-1.3.23.jar" ;;
    pureconfig-core-jvm) echo "$M2/com/github/pureconfig/pureconfig-core_3/0.17.10/pureconfig-core_3-0.17.10.jar" ;;
    typesafe-config) echo "$M2/com/typesafe/config/1.4.9/config-1.4.9.jar" ;;
    reactivemongo-bson-api) echo "$M2/org/reactivemongo/reactivemongo-bson-api_3/1.1.0-noshaded.RC21/reactivemongo-bson-api_3-1.1.0-noshaded.RC21.jar" ;;
    play-json) echo "$M2/org/playframework/play-json_3/3.0.6/play-json_3-3.0.6.jar" ;;
    play-functional) echo "$M2/org/playframework/play-functional_3/3.0.6/play-functional_3-3.0.6.jar" ;;
    macwire-macros) echo "$M2/com/softwaremill/macwire/macros_3/2.6.7/macros_3-2.6.7.jar" ;;
    macwire-util) echo "$M2/com/softwaremill/macwire/util_3/2.6.7/util_3-2.6.7.jar" ;;
    scala-parser-combinators) echo "$M2/org/scala-lang/modules/scala-parser-combinators_3/2.4.0/scala-parser-combinators_3-2.4.0.jar" ;;
    kantan-csv) echo "$M2/com/nrinaudo/kantan.csv_2.13/0.8.0/kantan.csv_2.13-0.8.0.jar" ;;
    kantan-codecs) echo "$M2/com/nrinaudo/kantan.codecs_2.13/0.6.0/kantan.codecs_2.13-0.6.0.jar" ;;
    kantan-csv-java8) echo "$M2/com/nrinaudo/kantan.csv-java8_2.13/0.8.0/kantan.csv-java8_2.13-0.8.0.jar" ;;
    kantan-codecs-java8) echo "$M2/com/nrinaudo/kantan.codecs-java8_2.13/0.6.0/kantan.codecs-java8_2.13-0.6.0.jar" ;;
    magnolia) echo "$M2/com/softwaremill/magnolia1_3/magnolia_sjs1_3/1.3.18/magnolia_sjs1_3-1.3.18.jar" ;;
    zio) echo "$M2/dev/zio/zio_sjs1_3/2.1.26/zio_sjs1_3-2.1.26.jar" ;;
    sourcecode) echo "$M2/com/lihaoyi/sourcecode_3/0.4.2/sourcecode_3-0.4.2.jar" ;;
    sourcecode-0.4.4) echo "$M2/com/lihaoyi/sourcecode_3/0.4.4/sourcecode_3-0.4.4.jar" ;;
    scala-java-time) echo "$M2/io/github/cquiroz/scala-java-time_sjs1_3/2.7.0/scala-java-time_sjs1_3-2.7.0.jar" ;;
    scala-java-time-tzdb) echo "$M2/io/github/cquiroz/scala-java-time-tzdb_sjs1_3/2.7.0/scala-java-time-tzdb_sjs1_3-2.7.0.jar" ;;
    cats-free) echo "$M2/org/typelevel/cats-free_3/2.13.0/cats-free_3-2.13.0.jar" ;;
    cats-effect-kernel-jvm) echo "$M2/org/typelevel/cats-effect-kernel_3/3.7.0/cats-effect-kernel_3-3.7.0.jar" ;;
    cats-effect-std-jvm) echo "$M2/org/typelevel/cats-effect-std_3/3.7.0/cats-effect-std_3-3.7.0.jar" ;;
    cats-effect-jvm) echo "$M2/org/typelevel/cats-effect_3/3.7.0/cats-effect_3-3.7.0.jar" ;;
    cats-mtl-jvm) echo "$M2/org/typelevel/cats-mtl_3/1.6.0/cats-mtl_3-1.6.0.jar" ;;
    cats-parse) echo "$M2/org/typelevel/cats-parse_3/1.1.0/cats-parse_3-1.1.0.jar" ;;
    fs2-core-jvm) echo "$M2/co/fs2/fs2-core_3/3.13.0/fs2-core_3-3.13.0.jar" ;;
    fs2-io) echo "$M2/co/fs2/fs2-io_3/3.13.0/fs2-io_3-3.13.0.jar" ;;
    scodec-bits) echo "$M2/org/scodec/scodec-bits_3/1.2.5/scodec-bits_3-1.2.5.jar" ;;
    scodec-core) echo "$M2/org/scodec/scodec-core_3/2.2.2/scodec-core_3-2.2.2.jar" ;;
    scodec-cats) echo "$M2/org/scodec/scodec-cats_3/1.2.0/scodec-cats_3-1.2.0.jar" ;;
    ip4s-core) echo "$M2/com/comcast/ip4s-core_3/3.8.0/ip4s-core_3-3.8.0.jar" ;;
    http4s-core) echo "$M2/org/http4s/http4s-core_3/0.23.36/http4s-core_3-0.23.36.jar" ;;
    case-insensitive-jvm) echo "$M2/org/typelevel/case-insensitive_3/1.5.0/case-insensitive_3-1.5.0.jar" ;;
    literally) echo "$M2/org/typelevel/literally_3/1.2.0/literally_3-1.2.0.jar" ;;
    natchez-core) echo "$M2/org/tpolecat/natchez-core_3/0.3.8/natchez-core_3-0.3.8.jar" ;;
    sourcepos) echo "$M2/org/tpolecat/sourcepos_3/1.1.0/sourcepos_3-1.1.0.jar" ;;
    typename) echo "$M2/org/tpolecat/typename_3/1.1.0/typename_3-1.1.0.jar" ;;
    twiddles-core) echo "$M2/org/typelevel/twiddles-core_3/0.6.3/twiddles-core_3-0.6.3.jar" ;;
    skunk-core) echo "$M2/org/tpolecat/skunk-core_3/0.6.5/skunk-core_3-0.6.5.jar" ;;
    cats-kernel-sjs) echo "$M2/org/typelevel/cats-kernel_sjs1_3/2.13.0/cats-kernel_sjs1_3-2.13.0.jar" ;;
    cats-core-sjs) echo "$M2/org/typelevel/cats-core_sjs1_3/2.13.0/cats-core_sjs1_3-2.13.0.jar" ;;
    alleycats-core) echo "$M2/org/typelevel/alleycats-core_sjs1_3/2.13.0/alleycats-core_sjs1_3-2.13.0.jar" ;;
    kittens) echo "$M2/org/typelevel/kittens_sjs1_3/3.5.0/kittens_sjs1_3-3.5.0.jar" ;;
    shapeless3-deriving) echo "$M2/org/typelevel/shapeless3-deriving_sjs1_3/3.5.0/shapeless3-deriving_sjs1_3-3.5.0.jar" ;;
    munit) echo "$M2/org/scalameta/munit_sjs1_3/1.3.4/munit_sjs1_3-1.3.4.jar" ;;
    munit-diff) echo "$M2/org/scalameta/munit-diff_sjs1_3/1.3.4/munit-diff_sjs1_3-1.3.4.jar" ;;
    scalatest-core-sjs) echo "$M2/org/scalatest/scalatest-core_sjs1_3/3.2.20/scalatest-core_sjs1_3-3.2.20.jar" ;;
    scalactic-sjs) echo "$M2/org/scalactic/scalactic_sjs1_3/3.2.20/scalactic_sjs1_3-3.2.20.jar" ;;
    scala-xml-sjs) echo "$M2/org/scala-lang/modules/scala-xml_sjs1_3/2.1.0/scala-xml_sjs1_3-2.1.0.jar" ;;
    monocle-core) echo "$M2/dev/optics/monocle-core_sjs1_3/3.3.0/monocle-core_sjs1_3-3.3.0.jar" ;;
    monocle-macro) echo "$M2/dev/optics/monocle-macro_sjs1_3/3.3.0/monocle-macro_sjs1_3-3.3.0.jar" ;;
    refined) echo "$M2/eu/timepit/refined_sjs1_3/0.11.4/refined_sjs1_3-0.11.4.jar" ;;
    atto-core) echo "$M2/org/tpolecat/atto-core_sjs1_3/0.9.5/atto-core_sjs1_3-0.9.5.jar" ;;
    case-insensitive) echo "$M2/org/typelevel/case-insensitive_sjs1_3/1.5.0/case-insensitive_sjs1_3-1.5.0.jar" ;;
    magnolia123) echo "$M2/com/softwaremill/magnolia1_3/magnolia_sjs1_3/1.3.23/magnolia_sjs1_3-1.3.23.jar" ;;
    tapir-core) echo "$M2/com/softwaremill/sttp/tapir/tapir-core_sjs1_3/1.13.29/tapir-core_sjs1_3-1.13.29.jar" ;;
    tapir-json-zio) echo "$M2/com/softwaremill/sttp/tapir/tapir-json-zio_sjs1_3/1.13.29/tapir-json-zio_sjs1_3-1.13.29.jar" ;;
    tapir-client) echo "$M2/com/softwaremill/sttp/tapir/tapir-client_sjs1_3/1.13.29/tapir-client_sjs1_3-1.13.29.jar" ;;
    tapir-sttp-client4) echo "$M2/com/softwaremill/sttp/tapir/tapir-sttp-client4_sjs1_3/1.13.29/tapir-sttp-client4_sjs1_3-1.13.29.jar" ;;
    tapir-refined) echo "$M2/com/softwaremill/sttp/tapir/tapir-refined_sjs1_3/1.13.29/tapir-refined_sjs1_3-1.13.29.jar" ;;
    tapir-cats) echo "$M2/com/softwaremill/sttp/tapir/tapir-cats_sjs1_3/1.13.29/tapir-cats_sjs1_3-1.13.29.jar" ;;
    sttp-client4-core) echo "$M2/com/softwaremill/sttp/client4/core_sjs1_3/4.0.26/core_sjs1_3-4.0.26.jar" ;;
    sttp-client4-zio) echo "$M2/com/softwaremill/sttp/client4/zio_sjs1_3/4.0.26/zio_sjs1_3-4.0.26.jar" ;;
    sttp-model) echo "$M2/com/softwaremill/sttp/model/core_sjs1_3/1.7.18/core_sjs1_3-1.7.18.jar" ;;
    sttp-shared-core) echo "$M2/com/softwaremill/sttp/shared/core_sjs1_3/1.5.2/core_sjs1_3-1.5.2.jar" ;;
    sttp-shared-ws) echo "$M2/com/softwaremill/sttp/shared/ws_sjs1_3/1.5.2/ws_sjs1_3-1.5.2.jar" ;;
    sttp-shared-zio) echo "$M2/com/softwaremill/sttp/shared/zio_sjs1_3/1.5.2/zio_sjs1_3-1.5.2.jar" ;;
    zio-streams) echo "$M2/dev/zio/zio-streams_sjs1_3/2.1.26/zio-streams_sjs1_3-2.1.26.jar" ;;
    zio-test) echo "$M2/dev/zio/zio-test_sjs1_3/2.1.26/zio-test_sjs1_3-2.1.26.jar" ;;
    zio-test-sbt) echo "$M2/dev/zio/zio-test-sbt_sjs1_3/2.1.26/zio-test-sbt_sjs1_3-2.1.26.jar" ;;
    chimney) echo "$M2/io/scalaland/chimney_sjs1_3/1.11.0/chimney_sjs1_3-1.11.0.jar" ;;
    chimney-macro-commons) echo "$M2/io/scalaland/chimney-macro-commons_sjs1_3/2.2.0/chimney-macro-commons_sjs1_3-2.2.0.jar" ;;
    scala-collection-compat) echo "$M2/org/scala-lang/modules/scala-collection-compat_sjs1_3/2.14.0/scala-collection-compat_sjs1_3-2.14.0.jar" ;;
    scalajs-dom) echo "$M2/org/scala-js/scalajs-dom_sjs1_3/2.8.1/scalajs-dom_sjs1_3-2.8.1.jar" ;;
    izumi-reflect) echo "$M2/dev/zio/izumi-reflect_sjs1_3/3.0.9/izumi-reflect_sjs1_3-3.0.9.jar" ;;
    izumi-reflect-boopickle) echo "$M2/dev/zio/izumi-reflect-thirdparty-boopickle-shaded_sjs1_3/3.0.9/izumi-reflect-thirdparty-boopickle-shaded_sjs1_3-3.0.9.jar" ;;
    zio-stacktracer) echo "$M2/dev/zio/zio-stacktracer_sjs1_3/2.1.26/zio-stacktracer_sjs1_3-2.1.26.jar" ;;
    zio-internal-macros) echo "$M2/dev/zio/zio-internal-macros_sjs1_3/2.1.26/zio-internal-macros_sjs1_3-2.1.26.jar" ;;
    zio-managed) echo "$M2/dev/zio/zio-managed_sjs1_3/2.1.26/zio-managed_sjs1_3-2.1.26.jar" ;;
    zio-interop-cats) echo "$M2/dev/zio/zio-interop-cats_sjs1_3/23.1.0.13/zio-interop-cats_sjs1_3-23.1.0.13.jar" ;;
    zio-interop-tracer) echo "$M2/dev/zio/zio-interop-tracer_sjs1_3/23.1.0.13/zio-interop-tracer_sjs1_3-23.1.0.13.jar" ;;
    cats-effect-kernel) echo "$M2/org/typelevel/cats-effect-kernel_sjs1_3/3.6.3/cats-effect-kernel_sjs1_3-3.6.3.jar" ;;
    cats-effect-std) echo "$M2/org/typelevel/cats-effect-std_sjs1_3/3.6.3/cats-effect-std_sjs1_3-3.6.3.jar" ;;
    cats-effect) echo "$M2/org/typelevel/cats-effect_sjs1_3/3.6.3/cats-effect_sjs1_3-3.6.3.jar" ;;
    cats-mtl) echo "$M2/org/typelevel/cats-mtl_sjs1_3/1.6.0/cats-mtl_sjs1_3-1.6.0.jar" ;;
    fs2-core) echo "$M2/co/fs2/fs2-core_sjs1_3/3.12.2/fs2-core_sjs1_3-3.12.2.jar" ;;
    macrotask-executor) echo "$M2/org/scala-js/scala-js-macrotask-executor_sjs1_3/1.1.1/scala-js-macrotask-executor_sjs1_3-1.1.1.jar" ;;
    sjr-core) echo "$M2/com/github/japgolly/scalajs-react/core_sjs1_3/4.0.0/core_sjs1_3-4.0.0.jar" ;;
    sjr-core-generic) echo "$M2/com/github/japgolly/scalajs-react/core-generic_sjs1_3/4.0.0/core-generic_sjs1_3-4.0.0.jar" ;;
    sjr-core-ext-cats) echo "$M2/com/github/japgolly/scalajs-react/core-ext-cats_sjs1_3/4.0.0/core-ext-cats_sjs1_3-4.0.0.jar" ;;
    sjr-core-ext-cats_effect) echo "$M2/com/github/japgolly/scalajs-react/core-ext-cats_effect_sjs1_3/4.0.0/core-ext-cats_effect_sjs1_3-4.0.0.jar" ;;
    sjr-core-bundle-cats_effect) echo "$M2/com/github/japgolly/scalajs-react/core-bundle-cats_effect_sjs1_3/4.0.0/core-bundle-cats_effect_sjs1_3-4.0.0.jar" ;;
    sjr-facade) echo "$M2/com/github/japgolly/scalajs-react/facade_sjs1_3/4.0.0/facade_sjs1_3-4.0.0.jar" ;;
    sjr-util) echo "$M2/com/github/japgolly/scalajs-react/util_sjs1_3/4.0.0/util_sjs1_3-4.0.0.jar" ;;
    sjr-util-fallbacks) echo "$M2/com/github/japgolly/scalajs-react/util-fallbacks_sjs1_3/4.0.0/util-fallbacks_sjs1_3-4.0.0.jar" ;;
    sjr-util-cats_effect) echo "$M2/com/github/japgolly/scalajs-react/util-cats_effect_sjs1_3/4.0.0/util-cats_effect_sjs1_3-4.0.0.jar" ;;
    sjr-callback) echo "$M2/com/github/japgolly/scalajs-react/callback_sjs1_3/4.0.0/callback_sjs1_3-4.0.0.jar" ;;
    sjr-callback-ext-cats) echo "$M2/com/github/japgolly/scalajs-react/callback-ext-cats_sjs1_3/4.0.0/callback-ext-cats_sjs1_3-4.0.0.jar" ;;
    sjr-callback-ext-cats_effect) echo "$M2/com/github/japgolly/scalajs-react/callback-ext-cats_effect_sjs1_3/4.0.0/callback-ext-cats_effect_sjs1_3-4.0.0.jar" ;;
    sjr-extra) echo "$M2/com/github/japgolly/scalajs-react/extra_sjs1_3/4.0.0/extra_sjs1_3-4.0.0.jar" ;;
    microlibs-compile-time) echo "$M2/com/github/japgolly/microlibs/compile-time_sjs1_3/4.2.1/compile-time_sjs1_3-4.2.1.jar" ;;
    microlibs-types) echo "$M2/com/github/japgolly/microlibs/types_sjs1_3/4.2.1/types_sjs1_3-4.2.1.jar" ;;
    *) return 1 ;;
  esac
}
# A set name on a `// jars:` line stands for its jars: `scalajs-react` for the application's
# scalajs-react 4.0.0 (callback, callback-ext-cats, callback-ext-cats_effect, core-bundle-cats_effect,
# extra) with what their poms name, in the order sbt puts them: a jar's copy of a class shadows the
# copies after it (callback's `EffectFallbacks1` over util-fallbacks' dummy, core-bundle-cats_effect's
# `DefaultEffects`), and `sjr-core`, whose `DefaultEffects` is the Callback one, is not in the set.
set_of() {
  local name
  for name in "$@"; do
    case $name in
      scalajs-react) echo sjr-callback sjr-callback-ext-cats sjr-callback-ext-cats_effect sjr-core-bundle-cats_effect \
        sjr-extra sjr-core-ext-cats_effect sjr-util-cats_effect sjr-core-ext-cats sjr-core-generic sjr-facade sjr-util \
        sjr-util-fallbacks microlibs-compile-time microlibs-types sourcecode-0.4.4 scalajs-dom cats-kernel-sjs \
        cats-core-sjs cats-effect-kernel cats-effect-std cats-effect cats-mtl macrotask-executor ;;
      *) echo "$name" ;;
    esac
  done
}
# jars_of <source> [target]: the case's class path and missing jars. The JVM also takes its
# `// jvm-dep:` coordinates. JARS_COMMON_CP holds the class path shared with the other targets.
jars_of() {
  JARS_CP=""
  JARS_MISSING=""
  JARS_FAILED=""
  JARS_UNKNOWN=""
  local name path
  for name in $(set_of $(grep -h -o '^// jars: .*' "$1" "$1"/*.scala 2> /dev/null | head -1 | sed 's|^// jars: ||')); do
    # Three answers, each by its own name. A coursier jar not in the cache is the machine's want (JARS_MISSING). A
    # jar of the tree's own builders that is not there is the tree's failure (JARS_FAILED). A name that is neither
    # (jar_known) names no jar at all, which nothing builds or fetches (JARS_UNKNOWN).
    if ! jar_known "$name"; then
      JARS_UNKNOWN="$JARS_UNKNOWN $name"
      continue
    fi
    path=$(jar_of "$name")
    if [ -n "$path" ] && [ -e "$path" ]; then :
    elif maven_jar "$name" > /dev/null; then JARS_MISSING="$JARS_MISSING $name"
    else JARS_FAILED="$JARS_FAILED $name"
    fi
    JARS_CP="$JARS_CP:$path"
  done
  JARS_CP=${JARS_CP#:}
  JARS_COMMON_CP=$JARS_CP
  if [ "${2:-}" = jvm ]; then
    deps_jars_of "$1" jvm
    [ -z "$DEPS_CP" ] || JARS_CP="${JARS_CP:+$JARS_CP:}$DEPS_CP"
    JARS_MISSING="$JARS_MISSING$DEPS_MISSING"
  fi
}
# jars_require <test>: after jars_of, one rule for every suite. A jar of the tree's own builders that is not there is the
# tree's failure, which no list may hold: it prints `FAIL <test>: fixture not built: <names>` and exits the suite 1
# (the rest of the suite is not run; its line is red by the jar's name). A name that names no jar is the test's own
# error, held the same way by its own words: `FAIL <test>: unknown jar: <names>`. A coursier jar not in the cache is
# the machine's want: it returns 1 for the suite's own skip. Otherwise it returns 0. Call it in the suite's own shell,
# never inside $(...) or a background job, where its exit would end only that.
jars_require() {
  local why=""
  [ -z "${JARS_FAILED:-}" ] || why="fixture not built:$JARS_FAILED"
  [ -z "${JARS_UNKNOWN:-}" ] || why="${why:+$why; }unknown jar:$JARS_UNKNOWN"
  if [ -n "$why" ]; then
    echo "FAIL $1: $why"
    [ -z "${JARS_FATAL:-}" ] || echo "FAIL $1: $why" >> "$JARS_FATAL"
    exit 1
  fi
  [ -z "${JARS_MISSING:-}" ]
}
# A suite that asks jars_require in child processes (xargs -P, background jobs), where its exit ends the child alone,
# exports JARS_FATAL (an empty file of its run) before them and calls jars_fatal_check after them: each fixture not
# built is printed again and the suite exits 1.
jars_fatal_check() {
  [ -s "${JARS_FATAL:-/dev/null}" ] || return 0
  cat "$JARS_FATAL"
  exit 1
}
dependency_coordinates() {
  local directive='// jvm-dep:'
  [ "${2:-jvm}" = jvm ] || directive='//> using deps\{0,1\}'
  grep -h -o "^${directive} .*" "$1" "$1"/*.scala 2> /dev/null | sed "s|^${directive} ||"
}
# The JVM jars of a test's `//> using dep` coordinates in the coursier cache, which `teq interp` checks the
# directives against under --classpath (src/scriptdeps.rs): `org::name:version` (and `org::name::version`) the
# `_3` artifact, `org:name:version` the artifact as written. DEPS_CP their paths, DEPS_MISSING those not in the
# cache, DEPS_SCALA2 those of Scala 2 (`_2.13`, `_2.12`), whose classes the interpreter reads none of.
deps_jars_of() {
  DEPS_CP="" DEPS_MISSING="" DEPS_SCALA2=""
  local c org rest name version path
  for c in $(dependency_coordinates "$1" "${2:-script}"); do
    case $c in
      *::*) org=${c%%::*}; rest=${c#*::}; name=${rest%%:*}_3 ;;
      *) org=${c%%:*}; rest=${c#*:}; name=${rest%%:*} ;;
    esac
    version=${rest##*:}
    path="$M2/${org//.//}/$name/$version/$name-$version.jar"
    [ -e "$path" ] || DEPS_MISSING="$DEPS_MISSING $c"
    case $name in *_2.1[0-9]) DEPS_SCALA2="$DEPS_SCALA2 $c" ;; esac
    DEPS_CP="$DEPS_CP:$path"
  done
  DEPS_CP=${DEPS_CP#:}
}
# The Maven files the suites read beside the jars jar_of names, which bench/actions/jars.sh fetch fetches as it fetches
# those (every quoted `$M2/...` path of this file): the sources jars tests/lsp.sh's libraries scenario reads beside
# sourcecode's two versions and scala-library's; scala3-library, which tests/task.sh's export pins; and the class
# path of the example's jvmapp tests (integrations/sbt/example/teq.lock's), over which tests/task.sh runs munit's
# suites; and the Scala.js test frameworks' jars of tests/task.sh's export of tests/scalajs-test (munit 1.3.4 and
# 1.2.1, scalatest 3.2.20's modules, utest, the zio runtime's), which it reads from the coursier cache; and sbt
# 2.0.8's forked test worker with the gson it shades, which tests/task.sh holds teq's test runner to; and the JVM jar
# of scala-java-locales 1.5.4, which tests/run_interp.sh gives the Scala.js cases that name it (deps_jars_of), and
# zio 2.1.25's, over which tests/interp-script.sh's queue-version is refused; and the Scala.js class path of
# tests/library-vals' scalac compile (scala3-library_sjs1, scalajs-javalib, scalajs-scalalib: scala-cli's own compiler
# for -S 3.8.4 stays the tool's, which fetches it).
maven_extras() {
  printf '%s\n' \
    "$M2/com/lihaoyi/sourcecode_3/0.4.2/sourcecode_3-0.4.2-sources.jar" \
    "$M2/com/lihaoyi/sourcecode_3/0.4.4/sourcecode_3-0.4.4-sources.jar" \
    "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4-sources.jar" \
    "$M2/org/scala-lang/scala3-library_3/3.8.4/scala3-library_3-3.8.4.jar" \
    "$M2/org/scala-lang/scala3-library_sjs1_3/3.8.4/scala3-library_sjs1_3-3.8.4.jar" \
    "$M2/org/scala-js/scalajs-javalib/1.22.0/scalajs-javalib-1.22.0.jar" \
    "$M2/org/scala-js/scalajs-scalalib_2.13/3.8.4/scalajs-scalalib_2.13-3.8.4.jar" \
    "$M2/io/github/cquiroz/scala-java-locales_3/1.5.4/scala-java-locales_3-1.5.4.jar" \
    "$M2/dev/zio/zio_3/2.1.25/zio_3-2.1.25.jar" \
    "$M2/dev/zio/zio-internal-macros_3/2.1.25/zio-internal-macros_3-2.1.25.jar" \
    "$M2/dev/zio/zio-stacktracer_3/2.1.25/zio-stacktracer_3-2.1.25.jar" \
    "$M2/org/scalameta/munit_3/1.3.4/munit_3-1.3.4.jar" \
    "$M2/org/scalameta/munit-diff_3/1.3.4/munit-diff_3-1.3.4.jar" \
    "$M2/org/scalameta/junit-interface/1.3.4/junit-interface-1.3.4.jar" \
    "$M2/junit/junit/4.13.2/junit-4.13.2.jar" \
    "$M2/org/hamcrest/hamcrest-core/1.3/hamcrest-core-1.3.jar" \
    "$M2/org/scala-sbt/test-interface/1.0/test-interface-1.0.jar" \
    "$M2/org/scala-sbt/worker/2.0.8/worker-2.0.8.jar" \
    "$M2/org/scala-sbt/gson/shaded-gson/2.13.1/shaded-gson-2.13.1.jar" \
    "$M2/org/slf4j/slf4j-api/2.0.18/slf4j-api-2.0.18.jar" \
    "$M2/org/slf4j/slf4j-simple/2.0.18/slf4j-simple-2.0.18.jar" \
    "$M2/org/portable-scala/portable-scala-reflect_2.13/1.1.3/portable-scala-reflect_2.13-1.1.3.jar" \
    "$M2/org/scalameta/munit_sjs1_3/1.2.1/munit_sjs1_3-1.2.1.jar" \
    "$M2/org/scalameta/munit-diff_sjs1_3/1.2.1/munit-diff_sjs1_3-1.2.1.jar" \
    "$M2/org/scalatest/scalatest_sjs1_3/3.2.20/scalatest_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-diagrams_sjs1_3/3.2.20/scalatest-diagrams_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-featurespec_sjs1_3/3.2.20/scalatest-featurespec_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-flatspec_sjs1_3/3.2.20/scalatest-flatspec_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-freespec_sjs1_3/3.2.20/scalatest-freespec_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-funspec_sjs1_3/3.2.20/scalatest-funspec_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-funsuite_sjs1_3/3.2.20/scalatest-funsuite_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-matchers-core_sjs1_3/3.2.20/scalatest-matchers-core_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-mustmatchers_sjs1_3/3.2.20/scalatest-mustmatchers_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-propspec_sjs1_3/3.2.20/scalatest-propspec_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-refspec_sjs1_3/3.2.20/scalatest-refspec_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-shouldmatchers_sjs1_3/3.2.20/scalatest-shouldmatchers_sjs1_3-3.2.20.jar" \
    "$M2/org/scalatest/scalatest-wordspec_sjs1_3/3.2.20/scalatest-wordspec_sjs1_3-3.2.20.jar" \
    "$M2/com/lihaoyi/utest_sjs1_3/0.9.1/utest_sjs1_3-0.9.1.jar" \
    "$M2/com/lihaoyi/sourcecode_sjs1_3/0.4.3-M5/sourcecode_sjs1_3-0.4.3-M5.jar" \
    "$M2/io/github/cquiroz/scala-java-time_sjs1_3/2.6.0/scala-java-time_sjs1_3-2.6.0.jar" \
    "$M2/io/github/cquiroz/scala-java-time-tzdb_sjs1_3/2.6.0/scala-java-time-tzdb_sjs1_3-2.6.0.jar" \
    "$M2/io/github/cquiroz/scala-java-locales_sjs1_3/1.5.4/scala-java-locales_sjs1_3-1.5.4.jar" \
    "$M2/io/github/cquiroz/cldr-api_sjs1_3/4.5.0/cldr-api_sjs1_3-4.5.0.jar" \
    "$M2/org/scala-native/javalib_native0.5_3/0.5.12/javalib_native0.5_3-0.5.12.jar" \
    "$M2/org/scala-native/scalalib_native0.5_3/3.8.4%2B0.5.12/scalalib_native0.5_3-3.8.4%2B0.5.12.jar" \
    "$M2/org/scala-native/nativelib_native0.5_3/0.5.12/nativelib_native0.5_3-0.5.12.jar" \
    "$M2/org/scala-native/posixlib_native0.5_3/0.5.12/posixlib_native0.5_3-0.5.12.jar" \
    "$M2/org/scala-native/clib_native0.5_3/0.5.12/clib_native0.5_3-0.5.12.jar" \
    "$M2/org/scala-native/windowslib_native0.5_3/0.5.12/windowslib_native0.5_3-0.5.12.jar" \
    "$M2/org/scala-native/auxlib_native0.5_3/0.5.12/auxlib_native0.5_3-0.5.12.jar"
}
# The scala-library jar a JVM build links against when --classpath names none, for `run_jvm`: the jar the compiler
# takes from the coursier caches by src/scala_release.rs's rule, whose tracked release and TASTy minor this reads
# there, the two held to the layouts of tests/classpath/library/layouts.txt (tests/classpath.sh, which names the
# roots: `scala_library_jar --roots <root>...`; else the environment's). The caches COURSIER_CACHE when it is set
# (even empty), ~/Library/Caches/Coursier/v1 and ~/.cache/coursier/v1, in that order (on Windows coursier's own, a
# non-empty COURSIER_CACHE, else %LOCALAPPDATA%/Coursier/cache/v1); of the versions whose dot-separated parts all
# read as numbers (`u32`) with 3 the first and whose jar is a file, those of a minor at most the reader's; of them
# the tracked release where there is one, else the greatest, the first found on a tie. Nothing is printed when there
# is none, as the compiler then refuses the build.
scala_library_jar() {
  python3 - "$@" <<'PY'
import os, re, sys
source = open("src/scala_release.rs").read()
def constant(name, kind):
    m = re.search(rf'^pub const {name}: {re.escape(kind)} = "?([0-9.]+)"?;$', source, re.M)
    if not m:
        sys.exit(f"scala_library_jar: no `pub const {name}: {kind}` in src/scala_release.rs")
    return m.group(1)
def numbers(version):
    parts = version.split(".")
    return [int(p) for p in parts] if all(re.fullmatch(r"\+?[0-9]+", p) and int(p) < 2 ** 32 for p in parts) else None
env = os.environ
if sys.argv[1:2] == ["--roots"]:
    caches = sys.argv[2:]
elif os.name == "nt":
    cache = env.get("COURSIER_CACHE") or (os.path.join(env["LOCALAPPDATA"], "Coursier", "cache", "v1") if env.get("LOCALAPPDATA") else None)
    caches = [cache] if cache else []
else:
    home = env.get("HOME", "")
    caches = ([env["COURSIER_CACHE"]] if "COURSIER_CACHE" in env else []) + [os.path.join(home, "Library/Caches/Coursier/v1"), os.path.join(home, ".cache/coursier/v1")]
tracked, minor = numbers(constant("TRACKED", "&str")), int(constant("TASTY_MINOR", "u32"))
best = None
for cache in caches:
    d = os.path.join(cache, "https/repo1.maven.org/maven2/org/scala-lang/scala-library")
    try:
        entries = os.listdir(d)
    except OSError:
        continue
    for version in entries:
        parts = numbers(version)
        jar = os.path.join(d, version, f"scala-library-{version}.jar")
        if parts is None or parts[0] != 3 or not os.path.isfile(jar) or (len(parts) > 1 and parts[1] > minor):
            continue
        rank = (parts == tracked, parts)
        if best is None or rank > best[0]:
            best = (rank, jar)
if best:
    print(best[1])
PY
}
# run_js <seconds> <out> <build arguments...> [-- <program arguments...>]: `teq compiler build ... -o <out>`,
# then node on the file with the program's arguments, their streams in that order (the raw `teq run`, retired
# with the project verbs at the top level, printed the same stream); a build that fails keeps its exit code and
# message, and node does not run. The build and the run are under one bound, as the raw run that did both was:
# the timeout ends them, and whatever they started, at <seconds> (exit 124). With RUN_DIAGNOSTICS naming a file,
# the build's streams go to that file instead, the compiler's diagnostics apart from the program's output (an
# expectation that real Scala recorded is the program's stdout alone). Self-contained, so that it runs as well in
# a shell it is exported to.
run_js() {
  local seconds=$1
  shift
  TEQ=$TEQ RUN_DIAGNOSTICS=${RUN_DIAGNOSTICS-} timeout "$seconds" bash -c 'out=$1 build=()
    shift
    while [ $# -gt 0 ] && [ "$1" != -- ]; do build+=("$1"); shift; done
    [ $# = 0 ] || shift
    if [ -n "$RUN_DIAGNOSTICS" ]; then
      "$TEQ" compiler build "${build[@]}" -o "$out" > "$RUN_DIAGNOSTICS" 2>&1
    else
      "$TEQ" compiler build "${build[@]}" -o "$out"
    fi && exec node "$out" "$@"' run_js "$@"
}
# run_jvm <seconds> <jar or class directory> [<class path>] [--build <build arguments...>] [-- <program
# arguments...>]: java on a JVM build's output as the raw `teq run --target jvm` started it: -Xss512m (the std's
# recursion needs the stack), -Xshare:auto, the output first on the class path, then the jars the build was given,
# with the scala-library jar the build linked against put first where they name none (as the compiler puts it on
# its own class path, `scala_library_jar`, looked up before the bound), and TeqMain, the entry point of a build
# without --all-mains. With --build, `teq compiler build <build arguments...> -o <out>` first, under the same one
# bound (the build arguments give --target jvm), its failure keeping its exit code and message, its streams in the
# file RUN_DIAGNOSTICS names where it names one (as `run_js`); without, the output is built already and java alone
# has the bound.
run_jvm() {
  local seconds=$1 out=$2 cp=
  shift 2
  if [ $# -gt 0 ] && [ "$1" != -- ] && [ "$1" != --build ]; then
    cp=$1
    shift
  fi
  case ":$cp:" in *"/scala-library-"*) ;; *) cp="$(scala_library_jar)${cp:+:$cp}" ;; esac
  TEQ=$TEQ RUN_DIAGNOSTICS=${RUN_DIAGNOSTICS-} timeout "$seconds" bash -c 'out=$1 cp=$2
    shift 2
    if [ "${1-}" = --build ]; then
      shift
      build=()
      while [ $# -gt 0 ] && [ "$1" != -- ]; do build+=("$1"); shift; done
      if [ -n "$RUN_DIAGNOSTICS" ]; then
        "$TEQ" compiler build "${build[@]}" -o "$out" > "$RUN_DIAGNOSTICS" 2>&1 || exit
      else
        "$TEQ" compiler build "${build[@]}" -o "$out" || exit
      fi
    fi
    [ $# = 0 ] || shift
    exec java -Xss512m -Xshare:auto -cp "$out:$cp" TeqMain "$@"' run_jvm "$out" "$cp" "$@"
}
# jars_warm: every jar this file builds (the cases of jar_of that call a builder), built now rather than at its first
# use inside a suite's bound, as a fresh machine needs (bench/ship.sh before its steps); then the dependencies the
# suites' scala-cli runs resolve offline (`--dep`, `//> using dep`), which need their poms in coursier's cache as well
# as their jars, resolved here with the network: junit 4.13.2 (tests/tasty/annotations/check.sh) and
# scala3-tasty-inspector 3.8.4 (tests/tasty/positions/Oracle.scala). Fails naming what could not be built or resolved.
jars_warm() {
  local name path failed=
  for name in $(sed -n 's/^    \([a-z0-9-]*\)) [a-z0-9_]*_jar ;;$/\1/p' "${BASH_SOURCE[0]}"); do
    path=$(jar_of "$name") && [ -e "$path" ] || failed="$failed $name"
  done
  local deps=$scratch/deps.$$
  mkdir -p "$deps" && printf 'object Deps\n' > "$deps/Deps.scala" &&
    (cd "$deps" && timeout 300 scala-cli --power compile -S 3.8.4 --jvm system --server=false -q \
      --dep junit:junit:4.13.2 --dep org.scala-lang::scala3-tasty-inspector:3.8.4 Deps.scala > deps.log 2>&1) ||
    failed="$failed scala-cli's-dependencies($(tail -3 "$deps/deps.log" 2> /dev/null | tr '\n' ' '))"
  rm -rf "$deps"
  [ -z "$failed" ] || { echo "jars: not built:$failed" >&2; return 1; }
}
