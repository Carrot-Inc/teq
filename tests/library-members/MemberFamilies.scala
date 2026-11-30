package members

import dotty.tools.backend.jvm.{BackendUtils, GenBCode}
import dotty.tools.backend.jvm.DottyBackendInterface.symExtensions.*
import dotty.tools.dotc.ast.tpd.*
import dotty.tools.dotc.core.Contexts.*
import dotty.tools.dotc.core.Decorators.*
import dotty.tools.dotc.core.Flags.*
import dotty.tools.dotc.core.NameKinds.*
import dotty.tools.dotc.core.Phases.genBCodePhase
import dotty.tools.dotc.core.Symbols.*
import dotty.tools.dotc.core.Types.PolyType
import dotty.tools.dotc.plugins.{PluginPhase, StandardPlugin}
import java.nio.file.{Files, Path, StandardOpenOption}
import scala.collection.mutable

class MemberFamilies extends StandardPlugin:
  val name = "member-families"
  val description = "Record the declaration kind and erased member key seen by the JVM backend"
  override def initialize(options: List[String])(using Context): List[PluginPhase] =
    List(FamiliesPhase(Path.of(options.head)))

class FamiliesPhase(output: Path) extends PluginPhase:
  val phaseName = "memberFamilies"
  override val runsAfter = Set(dotty.tools.dotc.transform.RepeatableAnnotations.name)
  override val runsBefore = Set(GenBCode.name)

  override def prepareForUnit(tree: Tree)(using Context): Context =
    val types = genBCodePhase.asInstanceOf[GenBCode].bTypes
    val lines = mutable.TreeSet.empty[String]
    def module(cls: Symbol): Unit =
      if cls.isClass && !cls.isOneOf(JavaDefined | Package) && cls.isStaticModuleClass then
        val owner = types.internalName(cls)
        lines += s"$owner\tMODULE$$\tL$owner;\tmodule field"
    def method(sym: Symbol): Unit =
      val cls = sym.owner
      if cls.isClass && !cls.is(Package) && cls != defn.ArrayClass && !defn.ScalaValueClasses().contains(cls) then
        module(cls)
        val family =
          if sym.name.is(DefaultGetterName) then "default getter"
          else if sym.name.is(InlineAccessorName) then "inline accessor"
          else if sym.name.is(SuperAccessorName) then "super accessor"
          else if sym.name.is(ExtMethName) || sym.name.is(UniqueExtMethName) then "value class extension"
          else if sym.is(JavaDefined) then "Java member"
          else if cls.is(Scala2x) then "Scala 2 member"
          else if sym.isConstructor then "constructor"
          else "plain method"
        val owner = types.internalName(cls)
        val desc = types.asmMethodType(sym).descriptor
        lines += s"$owner\t${sym.javaSimpleName}\t$desc\t$family"
    new TreeTraverser:
      def traverse(t: Tree)(using Context): Unit =
        val sym = t.symbol
        t match
          case dd: DefDef if sym.owner.isClass =>
            method(sym)
            // BCodeSkelBuilder.scala 713-722 generates this additional trait entry.
            if sym.owner.isInterface && !dd.rhs.isEmpty && !sym.isPrivate && !sym.isStaticMember then
              val owner = types.internalName(sym.owner)
              val helper = BackendUtils.makeStatifiedDefSymbol(sym.asTerm, BackendUtils.traitSuperAccessorName(sym).toTermName)
              lines += s"$owner\t${helper.javaSimpleName}\t${types.asmMethodType(helper).descriptor}\ttrait static helper"
          case _: TypeDef if sym.isClass => module(sym)
          case _: RefTree if sym.exists && sym.is(Method) && !sym.info.isInstanceOf[PolyType] => method(sym)
          case _: RefTree if sym.exists && sym.is(Module) => module(sym.moduleClass)
          case _ => ()
        traverseChildren(t)
    .traverse(tree)
    Files.writeString(output, lines.mkString("", "\n", "\n"), StandardOpenOption.CREATE, StandardOpenOption.APPEND)
    ctx
