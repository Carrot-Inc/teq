# Trait super accessors

## Raw Java overloads in a Scala 2 jar

In `2.13.18/java_raw/jvm`, the Java class `grid_java_raw.Parent` declares
`f(java.util.List)` and `f(java.util.Map)`, both returning `String`. Scala
2.13.18's `-Xprint:superaccessors` shows that the trait `Calls` acquires two
`super$f` methods taking `java.util.List[_]` and `java.util.Map[_, _]`.
Scala 2 reflection on the jar shows that each of the three
pickled existential arguments ranges from `Nothing` to `java.lang.Object`.
Their class-file descriptors erase those bounds.

On a jar client, `jar_trait_mixins` in `src/jvm/callable.rs` reads each
abstract `grid_java_raw$Calls$$super$f` method from the trait's class file.
It calls `concrete_after` on the base classes following `Calls` in
`Mixed`'s linearisation. For a jar class, `defines` compares the name and
complete JVM descriptor with the class file's concrete instance methods.
The two raw Java overloads have distinct descriptors, and each matches
exactly one method in `Parent`.

The mismatch appears when comparing parameter types before erasure.
`map_jclass` in `src/typer/loader/javaclass.rs` fills a raw Java class's
missing arguments with `WILD`. The Scala 2 reader's `type_arg` in
`src/scala2/transcode.rs` preserves the bounds of an existential in the
pickle. A lookup by `matching_method_infos` needs equal parameter types.
A source override of either Java overload with unbounded wildcards passes
teq's checker. Spelling the pickle's `? <: Object` bounds in those same
overrides gives `method f overrides nothing` for both. Scalac 3.8.4
accepts both bounded overrides. The jar client's
descriptor lookup succeeds because both forms erase to the same row.

Scalac 3.8.4 expands raw Java types to wildcard applications
(`ClassfileParser.scala` 63–70) and disambiguates the pickled accessor's alias against the
alternatives as seen from the trait (`Scala2Unpickler.scala` 663–668).
For the mixing class, `ResolveSuper.rebindSuper` searches for a concrete
matching declaration after the trait (`ResolveSuper.scala` 85–127).
`javap -p -c -s` on each compiler's `Mixed.class` gives these calls inside
the two accessors. Both clients print `left,right`.

| Accessor parameter | teq call | scalac call |
| --- | --- | --- |
| `List` | `invokespecial grid_java_raw/Parent.f:(Ljava/util/List;)Ljava/lang/String;` | `invokespecial grid_java_raw/Parent.f:(Ljava/util/List;)Ljava/lang/String;` |
| `Map` | `invokespecial grid_java_raw/Parent.f:(Ljava/util/Map;)Ljava/lang/String;` | `invokespecial grid_java_raw/Parent.f:(Ljava/util/Map;)Ljava/lang/String;` |

## A jar class's mixin forwarder

Both cells compile `A.scala` to `a.jar`, then compile `B.scala` against
`a.jar` with scalac 3.8.4 to produce `b.jar`. The scalac 3.8.4 oracle
and both teq legs use the two jars to run the client. In each case,
`S` mixes `Checks` into `Suite` and prints `Checks>Transforms`.

| Cell (producer of `a.jar`) | `Suite.transforms` | Binding difference |
| --- | --- | --- |
| `3.8.4/forwarded` | `ACC_PUBLIC` with a `Signature` | Part B (`sort/part-b/PAGE.md`): E1 calls a jar class's mixin forwarder where scalac calls the trait's static accessor. |
| `3.3.7/forwarded_lts` | `ACC_PUBLIC ACC_BRIDGE ACC_SYNTHETIC` | Part B (`sort/part-b/PAGE.md`): E1 calls a jar class's mixin forwarder where scalac calls the trait's static accessor. |
