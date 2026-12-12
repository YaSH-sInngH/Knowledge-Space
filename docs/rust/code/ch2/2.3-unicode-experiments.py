import unicodedata
names = {"Zoe-diaeresis": "Zoë", "Yamada": "山田", "thumbs": "👍", "plain": "Zoe"}
for k, s in names.items():
    b = s.encode("utf-8")
    print(f"{k:14} str={s!r:10} len(str)={len(s)} utf8_bytes={len(b)} {b.hex(' ')}  codepoints={[hex(ord(c)) for c in s]}")
s = "Zoë"
print("latin-1 bytes:", s.encode("latin-1"), len(s.encode("latin-1")))
print("utf-8 decoded as latin-1:", s.encode("utf-8").decode("latin-1"))
try:
    s.encode("ascii")
except UnicodeEncodeError as e:
    print("UnicodeEncodeError:", e)
try:
    b"Zo\xeb".decode("utf-8")
except UnicodeDecodeError as e:
    print("UnicodeDecodeError:", e)
print("ord/chr:", ord("A"), ord("a"), ord("0"), chr(0x7f).encode("ascii"), [hex(ord(c)) for c in "A a"])
print("ascii table checks: 'A'^'a' =", ord('A')^ord('a'))
e1 = "é"; e2 = "é"
print(e1, e2, len(e1), len(e2), e1 == e2, unicodedata.normalize("NFC", e2) == e1, e1.encode().hex(' '), e2.encode().hex(' '))
for enc in ["utf-8", "utf-16-le", "utf-16-be", "utf-16", "utf-32-le"]:
    print(f"{enc:10}", "Zoë👍".encode(enc).hex(" "))
print(unicodedata.name("ë"), unicodedata.name("👍"), unicodedata.category("́"))
import sys
print(sys.getdefaultencoding())
for cp in (0xEB, 0x5C71, 0x1F44D):
    c = chr(cp); print(f"U+{cp:04X}", f"{cp:b}", c.encode().hex(" "), " ".join(f"{x:08b}" for x in c.encode()))
