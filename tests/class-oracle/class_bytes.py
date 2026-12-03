"""A class file assembled for the self-test and the javap check: one method whose code loads a constant of each kind
the one reader keeps from an `ldc` (a class, a method handle, a method type, a dynamic constant) and whose exception
table holds two typed handlers and a finally (`any`). Each part is a parameter, so a plant is the same bytes with one
entry changed: the constant's class, the handle's kind, the type's descriptor, the dynamic constant's name, a
handler's catch type, two handlers' order, a handler removed."""
import struct

NAME = "Planted"
CLASSES = {"string": 5, "integer": 7}
TYPES = {"(I)V": 14, "(J)V": 16}
DYNAMIC = {"value": 30, "other": 33}
CATCH = {"java/lang/RuntimeException": 19, "java/lang/Error": 21, "any": 0}


def utf8(s):
    b = s.encode()
    return struct.pack(">BH", 1, len(b)) + b


def pool(ldc_class, handle_kind, method_type, dynamic):
    entries = [
        utf8(NAME), struct.pack(">BH", 7, 1),                                   # 1, 2
        utf8("java/lang/Object"), struct.pack(">BH", 7, 3),                     # 3, 4
        utf8("java/lang/String"), struct.pack(">BH", 7, CLASSES[ldc_class]),    # 5, 6
        utf8("java/lang/Integer"), struct.pack(">BH", 7, 7),                    # 7, 8
        utf8("m"), utf8("()V"), struct.pack(">BHH", 12, 9, 10),                 # 9, 10, 11
        struct.pack(">BHH", 10, 2, 11), struct.pack(">BBH", 15, handle_kind, 12),  # 12, 13
        utf8("(I)V"), struct.pack(">BH", 16, TYPES[method_type]), utf8("(J)V"),  # 14, 15, 16
        utf8("Code"),                                                           # 17
        utf8("java/lang/RuntimeException"), struct.pack(">BH", 7, 18),          # 18, 19
        utf8("java/lang/Error"), struct.pack(">BH", 7, 20),                     # 20, 21
        utf8("BootstrapMethods"), utf8("bsm"),                                  # 22, 23
        utf8("(Ljava/lang/invoke/MethodHandles$Lookup;Ljava/lang/String;Ljava/lang/Class;)Ljava/lang/Object;"),  # 24
        struct.pack(">BHH", 12, 23, 24), struct.pack(">BHH", 10, 2, 25),        # 25, 26
        struct.pack(">BBH", 15, 6, 26),                                         # 27
        utf8("value"), utf8("Ljava/lang/Object;"), struct.pack(">BHH", 12, 28, 29),  # 28, 29, 30
        struct.pack(">BHH", 17, 0, DYNAMIC[dynamic]),                           # 31
        utf8("other"), struct.pack(">BHH", 12, 32, 29),                         # 32, 33
    ]
    return struct.pack(">H", len(entries) + 1) + b"".join(entries)


def code(body, handlers):
    table = b"".join(struct.pack(">HHHH", s, e, h, CATCH[t]) for s, e, h, t in handlers)
    inner = struct.pack(">HHI", 1, 0, len(body)) + body + struct.pack(">H", len(handlers)) + table + struct.pack(">H", 0)
    return struct.pack(">HI", 17, len(inner)) + inner


def method(access, name, desc, body, handlers=()):
    return struct.pack(">HHHH", access, name, desc, 1) + code(body, list(handlers))


HANDLERS = [(0, 12, 13, "java/lang/RuntimeException"), (0, 12, 15, "java/lang/Error"), (0, 12, 17, "any")]


def assembled(ldc_class="string", handle_kind=6, method_type="(I)V", dynamic="value", handlers=None):
    """The class file's bytes; each argument is one entry a plant changes."""
    run = bytes([0x12, 6, 0x57, 0x12, 13, 0x57, 0x12, 15, 0x57, 0x12, 31, 0x57, 0xB1, 0x57, 0xB1, 0x57, 0xB1, 0x57, 0xB1])
    methods = [method(0x0009, 9, 10, bytes([0xB1])),
               method(0x0009, 32, 10, run, HANDLERS if handlers is None else handlers)]
    bootstrap = struct.pack(">HIHHH", 22, 6, 1, 27, 0)
    return (struct.pack(">IHH", 0xCAFEBABE, 0, 61) + pool(ldc_class, handle_kind, method_type, dynamic)
            + struct.pack(">HHHHHH", 0x0021, 2, 4, 0, 0, len(methods)) + b"".join(methods)
            + struct.pack(">H", 1) + bootstrap)


PLANTS = {
    "an ldc's class changed": dict(ldc_class="integer"),
    "an ldc'd method handle's kind changed": dict(handle_kind=5),
    "an ldc'd method type's descriptor changed": dict(method_type="(J)V"),
    "an ldc'd dynamic constant's name changed": dict(dynamic="other"),
    "a handler's catch type changed": dict(handlers=[(0, 12, 13, "java/lang/Error"), *HANDLERS[1:]]),
    "two handlers' order swapped": dict(handlers=[HANDLERS[1], HANDLERS[0], HANDLERS[2]]),
    "a handler removed": dict(handlers=HANDLERS[:2]),
}
