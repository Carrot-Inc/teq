// dotty leaves the tie between `a` and `b` to the order of the class's implicit members: compareEligibles ranks
// them alike (Implicits 1584-1595) and the sort is stable (1648-1660); the members are computeMemberNames'
// Set[Name] (SymDenotations 2409-2432). The coherent CanEqual search takes the first success; a nested
// ambiguity before it stands unless a strictly better candidate follows (healAmbiguous, Implicits 1474-1493).
// Here the class has four implicit names: a set of at most four keeps its insertion order, the order of
// declaration, so dotty's rule decides; teq takes the order of declaration and the expectation holds scalac
// 3.8.4's exit and place (its record: canequal_order_four_names.scalac.txt).
object Test:
  trait M
  trait N
  given m1: M = new M {}
  given m2: M = new M {}
  given a(using M): CanEqual[String, Int] = CanEqual.derived
  given b(using N): CanEqual[String, Int] = CanEqual.derived
  object NN:
    given n: N = new N {}
  import NN.given
  val x = summon[CanEqual[String, Int]]
// expect: 18:40: error: ambiguous given instances for M: m1, m2
// expect: 1 error found
