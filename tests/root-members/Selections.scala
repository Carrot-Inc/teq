//> using dep org.scala-lang::scala3-compiler:3.8.4
import scala.quoted.*
import scala.quoted.runtime.impl.QuotesImpl
import dotty.tools.dotc.{Compiler, Driver}
import dotty.tools.dotc.core.Contexts.Context
import dotty.tools.dotc.core.Phases.Phase
import dotty.tools.dotc.fromtasty.TASTYCompiler

object Selections:
  val names = Set("==", "!=", "equals", "hashCode", "toString", "##", "getClass",
    "isInstanceOf", "asInstanceOf", "$isInstanceOf$", "$asInstanceOf$", "eq", "ne",
    "synchronized", "clone", "finalize", "notify", "notifyAll", "wait")

  def inspect(using quotes: Quotes)(tree: quotes.reflect.Tree): Unit =
    import quotes.reflect.*
    val reader = new TreeTraverser:
      def visit(term: Term, owner: Symbol): Unit =
        def selection(t: Term): Term = t match
          case Apply(f, _) => selection(f)
          case TypeApply(f, _) => selection(f)
          case _ => t
        val selected = selection(term)
        val sym = selected.symbol
        if sym.exists && names(sym.name) then
          val (kind, receiver) = selected match
            case Select(s: Super, _) => ("super", s.tpe.show)
            case Select(r, _) => ("select", r.tpe.widen.show)
            case _ => ("reference", "")
          val instantiated = term match
            case Apply(f, _) => f.tpe.widenTermRefByName.show
            case _ => term.tpe.widenTermRefByName.show
          def typeArgs(t: Term): List[String] = t match
            case Apply(f, _) => typeArgs(f)
            case TypeApply(_, ts) => ts.map(_.tpe.show)
            case _ => Nil
          val fields = List(owner.fullName, sym.owner.fullName, sym.name, sym.signature.toString,
            receiver, typeArgs(term).mkString("[", ",", "]"), instantiated, term.tpe.widenTermRefByName.show, kind)
          println(fields.map(_.replace("\t", " ").replace("\n", " ")).mkString("\t"))

      override def traverseTree(tree: Tree)(owner: Symbol): Unit =
        tree match
          case d: DefDef if argsApi && d.symbol.owner.fullName == "RootCalls$" =>
            val info = d.symbol.termRef.widen.show.replace("\n", " ")
            println(List("API", d.name, d.symbol.signature, d.symbol.flags.show, info).mkString("\t"))
            super.traverseTree(tree)(owner)
          case t: Apply =>
            visit(t, owner)
            arguments(t)(owner)
          case t: TypeApply =>
            visit(t, owner)
            arguments(t)(owner)
          case t: Ident => visit(t, owner)
          case t: Select =>
            visit(t, owner)
            super.traverseTree(t)(owner)
          case _ => super.traverseTree(tree)(owner)

      def arguments(t: Term)(owner: Symbol): Unit = t match
        case Apply(f, args) =>
          arguments(f)(owner)
          args.foreach(traverseTree(_)(owner))
        case TypeApply(f, _) => arguments(f)(owner)
        case Select(r, _) => traverseTree(r)(owner)
        case x => super.traverseTree(x)(owner)
    reader.traverseTree(tree)(Symbol.spliceOwner)

  private var argsApi = false

  object ReadSelections extends Phase:
    def phaseName = "rootSelections"
    def run(using ctx: Context): Unit =
      val quotes = QuotesImpl()
      inspect(using quotes)(ctx.compilationUnit.tpdTree.asInstanceOf[quotes.reflect.Tree])

  def main(args: Array[String]): Unit =
    val driver = new Driver:
      override def newCompiler(using Context): Compiler = new TASTYCompiler:
        override protected def picklerPhases = Nil
        override protected def transformPhases = Nil
        override protected def backendPhases = List(List(ReadSelections))
    argsApi = args.contains("--api")
    val cp = args.head + java.io.File.pathSeparator + sys.props("java.class.path")
    val flags = Array("-from-tasty", "-Xallow-outline-from-tasty", "-color:never", "-classpath", cp)
    if driver.process(flags ++ args.tail.filterNot(_ == "--api")).hasErrors then sys.exit(1)
