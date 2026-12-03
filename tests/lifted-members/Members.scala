// The members each class of a pickle declares, read from the TASTy files given: a line
// `member\t<binary class name>\t<encoded member name>\t<flags: private, lazy, mutable, deferred, param accessor>` for every term
// definition of a class body (methods, vals and vars, the constructor `<init>`), and `class\t<binary class name>\t<kind>`
// for every class the pickle holds at a member's place (`kind` is `trait`, `module`, `class`), after a line
// `file\t<path>` of the TASTy file they come from. A class inside a term (a local or anonymous class) is not a member of
// anything and its definition is left out: lifting names it. The pickle is written before lifting, so a method a
// class file holds that no pickle declares in its class was added after the pickler.
//
// `Members <groups file> --classpath <class path>`: a group a line (its TASTy files, tab-separated), each read by a
// run of its own (one program's classes share names with another's), after a line `group\t<n>`; a group whose reading
// fails prints `error\t<message>`. The reading is dotty's `scala.tasty.inspector.TastyInspector` driver at 3.8.4
// (tasty-inspector/src/scala/tasty/inspector/TastyInspector.scala 57-127) with `-Xallow-outline-from-tasty` added, so
// that a pickle holding outline signatures is read.
package liftedmembers

import scala.quoted.*
import scala.quoted.runtime.impl.QuotesImpl
import dotty.tools.dotc.{CompilationUnit, Compiler, Driver, Run}
import dotty.tools.dotc.core.Contexts.Context
import dotty.tools.dotc.core.Mode
import dotty.tools.dotc.core.Phases.Phase
import dotty.tools.dotc.fromtasty.*
import dotty.tools.dotc.quoted.QuotesCache
import java.io.File.pathSeparator

object Members:
  def main(args: Array[String]): Unit =
    val classpath = args.toList.dropWhile(_ != "--classpath").drop(1)
    val groups = scala.io.Source.fromFile(args(0)).getLines().toList
    for (line, n) <- groups.zipWithIndex do
      println(s"group\t$n")
      if line.nonEmpty then
        try
          if !read(line.split('\t').toList, classpath) then println("error\tthe reading reported errors")
        catch case e: Throwable =>
          println(s"error\t${e.getClass.getName}: ${String.valueOf(e.getMessage).linesIterator.toList.headOption.getOrElse("")}")
    println("end")

  def read(files: List[String], classpath: List[String]): Boolean =
    val args = ("-from-tasty" :: "-Yretain-trees" :: "-Xallow-outline-from-tasty" :: "-classpath" ::
      classpath.mkString(pathSeparator) :: files).toArray
    !driver.process(args).hasErrors

  def show(using q: Quotes)(t: q.reflect.Tree, path: String): Unit =
    import q.reflect.*
    def binary(s: Symbol): String =
      if s.owner.isPackageDef then
        val pkg = s.owner.fullName
        (if pkg == "<empty>" || pkg.isEmpty then "" else pkg.replace('.', '/') + "/") + s.name
      else
        val outer = binary(s.owner)
        if outer.endsWith("$") then outer + s.name else outer + "$" + s.name
    def encode(n: String): String = scala.reflect.NameTransformer.encode(n)
    def flags(s: Symbol): String =
      List(Flags.Private -> "private", Flags.Lazy -> "lazy", Flags.Mutable -> "mutable", Flags.Deferred -> "deferred",
        Flags.ParamAccessor -> "param accessor")
        .collect { case (f, n) if s.flags.is(f) => n }.mkString(",")
    def walk(t: Tree): Unit = t match
      case p: PackageClause => p.stats.foreach(walk)
      case c: ClassDef =>
        val name = binary(c.symbol)
        val kind = if c.symbol.flags.is(Flags.Trait) then "trait" else if c.symbol.flags.is(Flags.Module) then "module" else "class"
        println(s"class\t$name\t$kind")
        println(s"member\t$name\t<init>\t")
        c.body.foreach {
          case d: DefDef => println(s"member\t$name\t${encode(d.name)}\t${flags(d.symbol)}")
          case v: ValDef => println(s"member\t$name\t${encode(v.name)}\t${flags(v.symbol)}")
          case cd: ClassDef => walk(cd)
          case _ =>
        }
      case _ =>
    println(s"file\t$path")
    walk(t)

  private def driver =
    class ReadPhase extends Phase:
      override def phaseName: String = "liftedMembers"
      override def runOn(units: List[CompilationUnit])(using ctx0: Context): List[CompilationUnit] =
        given Context = QuotesCache.init(ctx0.fresh)
        val q = QuotesImpl()
        units.foreach(u => Members.show(using q)(u.tpdTree.asInstanceOf[q.reflect.Tree], u.source.path))
        units
      override def run(implicit ctx: Context): Unit = ()
    class FromTasty extends TASTYCompiler:
      override protected def frontendPhases: List[List[Phase]] = List(new ReadTasty) :: Nil
      override protected def picklerPhases: List[List[Phase]] = Nil
      override protected def transformPhases: List[List[Phase]] = Nil
      override protected def backendPhases: List[List[Phase]] = List(new ReadPhase) :: Nil
      override def newRun(implicit ctx: Context): Run =
        reset()
        new TASTYRun(this, ctx.fresh.addMode(Mode.ReadPositions))
    new Driver:
      override protected def newCompiler(implicit ctx: Context): Compiler = new FromTasty
