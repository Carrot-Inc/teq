// dotty leaves the tie between `a` and `b` to the order of the class's implicit members: compareEligibles ranks
// them alike (Implicits 1584-1595) and the sort is stable (1648-1660); the members are computeMemberNames'
// Set[Name] (SymDenotations 2409-2432). The coherent CanEqual search takes the first success; a nested
// ambiguity before it stands unless a strictly better candidate follows (healAmbiguous, Implicits 1474-1493).
// With five or more implicit names the set is a hash set over SimpleName.hashCode, the name table's offset
// (Names 383): scalac 3.8.4's choice then follows a hash order that moves with the file's text and with the
// directory it is compiled in. teq takes the order of declaration, dotty's own for up to four names: a named
// departure. The expectation is teq's; scalac's record of this text in one directory
// (canequal_nested_ambiguity_warm.scalac.txt) shows what the hash gave there and is no expectation.
object Test:
  trait M
  trait N
  given m1: M = new M {}
  given m2: M = new M {}
  given n: N = new N {}
  given a(using M): CanEqual[String, Int] = CanEqual.derived
  given b(using N): CanEqual[String, Int] = CanEqual.derived
  object Warm:
    given m3: M = new M {}
    val w = summon[CanEqual[String, Int]]
  val x = summon[CanEqual[String, Int]]
// expect: 21:40: error: ambiguous given instances for M: m1, m2
// expect: 1 error found
