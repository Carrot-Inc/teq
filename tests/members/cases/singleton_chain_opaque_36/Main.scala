trait O { opaque type T = Int; def make: T = 1 }
object A extends O
def check(v: A.T): A.T = {
  val p1: A.type = A
  val p2: p1.type = p1
  val p3: p2.type = p2
  val p4: p3.type = p3
  val p5: p4.type = p4
  val p6: p5.type = p5
  val p7: p6.type = p6
  val p8: p7.type = p7
  val p9: p8.type = p8
  val p10: p9.type = p9
  val p11: p10.type = p10
  val p12: p11.type = p11
  val p13: p12.type = p12
  val p14: p13.type = p13
  val p15: p14.type = p14
  val p16: p15.type = p15
  val p17: p16.type = p16
  val p18: p17.type = p17
  val p19: p18.type = p18
  val p20: p19.type = p19
  val p21: p20.type = p20
  val p22: p21.type = p21
  val p23: p22.type = p22
  val p24: p23.type = p23
  val p25: p24.type = p24
  val p26: p25.type = p25
  val p27: p26.type = p26
  val p28: p27.type = p27
  val p29: p28.type = p28
  val p30: p29.type = p29
  val p31: p30.type = p30
  val p32: p31.type = p31
  val p33: p32.type = p32
  val p34: p33.type = p33
  val p35: p34.type = p34
  val p36: p35.type = p35
  val result: p36.T = v
  result
}
@main def run(): Unit = println(1)
