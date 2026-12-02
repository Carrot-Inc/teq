//> using dep org.scala-lang:scala3-compiler_3:3.8.4
// Cell (d) asked of dotty's compiler API directly: two type variables at UNEQUAL nesting levels made equal (both
// edges added), in both creation orders and with the edges added in both orders, then a lower bound added to the one
// kept. Printed: which parameter stays in the constraint, its entry, each variable's nesting level and what the removed
// one now stands for. dotty keeps the lower level's parameter whatever the order (ConstraintHandling.unify, CH 432-474).
import dotty.tools.dotc.core.*
import Contexts.*, Types.*, Symbols.*, Names.*
import dotty.tools.dotc.Compiler

object OracleLevels:
  def main(args: Array[String]): Unit =
    val base = new ContextBase
    val c = base.initialCtx.fresh
    c.setSetting(c.settings.classpath, System.getProperty("java.class.path"))
    c.setSetting(c.settings.YstopAfter, List("typer"))
    base.initialize()(using c)
    given Context = c
    val run = new Compiler().newRun
    run.compileFromStrings(List("class Marker"))
    inContext(run.runContext):
      def scoped(name: String)(op: TypeComparer => Unit): Unit =
        val old = ctx.typerState.constraint
        try comparing: cmp =>
          println("-- " + name)
          op(cmp)
        finally ctx.typerState.constraint = old
      def variable(cmp: TypeComparer, name: String, level: Int): TypeVar =
        val tl = PolyType(List(typeName(name)))(_ => List(TypeBounds.empty), _ => defn.AnyType)
        val tv = TypeVar(tl.paramRefs.head, ctx.typerState, level)
        cmp.addToConstraint(tl, List(tv))
        tv
      def report(t: TypeVar, u: TypeVar): Unit =
        val cons = ctx.typerState.constraint
        for (n, v) <- List(("T", t), ("U", u)) do
          val kept = cons.contains(v.origin)
          println(s"$n level ${v.nestingLevel}: in the constraint = $kept" +
            (if kept then s", entry ${cons.entry(v.origin).show}" else s", stands for ${v.underlying.show}"))
      for created <- List("T (level 1) made first", "U (level 2) made first") do
        for edges <- List("T <: U first", "U <: T first") do
          scoped(s"$created, $edges"): cmp =>
            val (t, u) =
              if created.startsWith("T") then
                val t0 = variable(cmp, "T", 1); val u0 = variable(cmp, "U", 2); (t0, u0)
              else
                val u0 = variable(cmp, "U", 2); val t0 = variable(cmp, "T", 1); (t0, u0)
            val (a, b) = if edges.startsWith("T") then (t, u) else (u, t)
            println(s"first edge = ${cmp.isSubType(a, b)}; second edge = ${cmp.isSubType(b, a)}")
            report(t, u)
            println(s"String <: U = ${cmp.isSubType(defn.StringType, u)}")
            report(t, u)
