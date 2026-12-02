//> using dep org.scala-lang:scala3-compiler_3:3.8.4
import dotty.tools.dotc.core.*
import Contexts.*, Types.*, Symbols.*, Names.*, Flags.*
import dotty.tools.dotc.Compiler
object Oracle:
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
   def param(cmp: TypeComparer, lo: Type, hi: Type): TypeParamRef =
    val tl = PolyType(List(typeName("T")))(_ => List(TypeBounds(lo, hi)), _ => defn.AnyType)
    cmp.addToConstraint(tl, Nil)
    tl.paramRefs.head
   scoped("ordinary upper"): cmp =>
    val p = param(cmp,defn.NothingType,defn.StringType)
    val before=ctx.typerState.constraint
    println(cmp.isSubType(p,requiredClass("java.lang.CharSequence").typeRef))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
   scoped("ordinary lower"): cmp =>
    val p = param(cmp,defn.StringType,defn.AnyType)
    val before=ctx.typerState.constraint
    println(cmp.isSubType(defn.StringType,p))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
   scoped("path retry"): cmp =>
    val p = param(cmp,defn.NothingType,defn.AnyType)
    val sym = newSymbol(defn.RootClass, termName("x"), EmptyFlags, p)
    val x = sym.termRef
    val before=ctx.typerState.constraint
    println("whole frozen = " + cmp.isSubTypeWhenFrozen(x,p))
    println("lower only frozen = " + cmp.isSubTypeWhenFrozen(x,cmp.bounds(p).lo))
    println("ordinary = " + cmp.isSubType(x,p))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
   scoped("ordered variables"): cmp =>
    val tl=PolyType(List(typeName("A"),typeName("B")))(_=>List(TypeBounds.empty,TypeBounds.empty),_=>defn.AnyType)
    cmp.addToConstraint(tl,Nil)
    val a=tl.paramRefs(0);val b=tl.paramRefs(1)
    println("ordinary order = " + cmp.isSubType(a,b))
    val before=ctx.typerState.constraint
    println("frozen order = " + cmp.isSubTypeWhenFrozen(a,b))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
   scoped("HK open"): cmp =>
    val kind=HKTypeLambda(List(typeName("X")))(_=>List(TypeBounds.empty),_=>defn.AnyType)
    val p=param(cmp,defn.NothingType,kind)
    val list=requiredClass("scala.collection.immutable.List").typeRef.appliedTo(defn.StringType)
    val applied=p.appliedTo(defn.StringType)
    val before=ctx.typerState.constraint
    println("frozen List[String] <: F[String] = " + cmp.isSubTypeWhenFrozen(list,applied))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
    println("ordinary List[String] <: F[String] = " + cmp.isSubType(list,applied))
   scoped("failed equality"): cmp =>
    val p=param(cmp,defn.NothingType,defn.StringType)
    val cs=requiredClass("java.lang.CharSequence").typeRef
    val before=ctx.typerState.constraint
    println("same = " + cmp.isSameType(p,cs))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
    println("after frozen CharSequence <: T = " + cmp.isSubTypeWhenFrozen(cs,p))
   scoped("instantiated TypeVar and bare origin"): cmp =>
    val tl=PolyType(List(typeName("T")))(_=>List(TypeBounds.empty),_=>defn.AnyType)
    val p=tl.paramRefs.head
    val tv=TypeVar(p,ctx.typerState)
    cmp.addToConstraint(tl,List(tv))
    tv.instantiateWith(defn.StringType)
    println("TypeVar <: CharSequence frozen = " + cmp.isSubTypeWhenFrozen(tv,requiredClass("java.lang.CharSequence").typeRef))
    println("origin <: CharSequence frozen = " + cmp.isSubTypeWhenFrozen(p,requiredClass("java.lang.CharSequence").typeRef))
   scoped("frozen restoration after throw"): cmp =>
    val p=param(cmp,defn.NothingType,defn.AnyType)
    try cmp.inFrozenConstraint { throw new RuntimeException("plant") }
    catch case _: RuntimeException => ()
    println("canConstrain restored = " + cmp.canConstrain(p))
   scoped("bounds meet"): cmp =>
    val p=param(cmp,defn.NothingType,defn.AnyType)
    val before=ctx.typerState.constraint
    val m=TypeBounds(defn.NothingType,p) & TypeBounds(defn.NothingType,defn.StringType)
    println("meet upper same String = " + cmp.isSameTypeWhenFrozen(m.hi,defn.StringType))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
    println("after frozen String <: T = " + cmp.isSubTypeWhenFrozen(defn.StringType,p))
   scoped("alias within"): cmp =>
    val p=param(cmp,defn.NothingType,defn.AnyType)
    val before=ctx.typerState.constraint
    val m=TypeBounds(defn.NothingType,p) & TypeAlias(defn.StringType)
    println("meet upper same String = " + cmp.isSameTypeWhenFrozen(m.hi,defn.StringType))
    println("constraint unchanged = " + (before eq ctx.typerState.constraint))
    println("after frozen String <: T = " + cmp.isSubTypeWhenFrozen(defn.StringType,p))
