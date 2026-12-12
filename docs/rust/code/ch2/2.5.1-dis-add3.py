import dis, sys, importlib.util, os, py_compile
def add3(x):
    return x + 3
dis.dis(add3)
print(sys.version.split()[0])
print(add3.__code__.co_code.hex(" "))
