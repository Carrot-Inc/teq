class Root { type T;
  class L1 {
    class L2 {
      class L3 {
        class L4 {
          class L5 {
            class L6 {
              class L7 {
                class L8 {
                  class L9 {
                    class L10 {
                      class L11 {
                        class L12 {
                          class L13 {
                            class L14 {
                              class L15 {
                                class L16 {
                                  class L17 {
                                    class L18 {
                                      class L19 {
                                        class L20 {
                                          class L21 {
                                            class L22 {
                                              class L23 {
                                                class L24 {
                                                  class L25 {
                                                    class L26 {
                                                      class L27 {
                                                        class L28 {
                                                          class L29 {
                                                            class L30 {
                                                              class L31 {
                                                                class L32 {
                                                                  class L33 {
                                                                    def get: Root.this.T = ???
                                                                  }
                                                                }
                                                              }
                                                            }
                                                          }
                                                        }
                                                      }
                                                    }
                                                  }
                                                }
                                              }
                                            }
                                          }
                                        }
                                      }
                                    }
                                  }
                                }
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
trait Client {
  val r: Root
  val p1: r.L1
  val p2: p1.L2
  val p3: p2.L3
  val p4: p3.L4
  val p5: p4.L5
  val p6: p5.L6
  val p7: p6.L7
  val p8: p7.L8
  val p9: p8.L9
  val p10: p9.L10
  val p11: p10.L11
  val p12: p11.L12
  val p13: p12.L13
  val p14: p13.L14
  val p15: p14.L15
  val p16: p15.L16
  val p17: p16.L17
  val p18: p17.L18
  val p19: p18.L19
  val p20: p19.L20
  val p21: p20.L21
  val p22: p21.L22
  val p23: p22.L23
  val p24: p23.L24
  val p25: p24.L25
  val p26: p25.L26
  val p27: p26.L27
  val p28: p27.L28
  val p29: p28.L29
  val p30: p29.L30
  val p31: p30.L31
  val p32: p31.L32
  class Child extends p32.L33
  def read(x: Child): r.T = x.get
}
@main def run(): Unit = println(1)
