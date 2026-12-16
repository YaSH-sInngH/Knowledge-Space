# File: ch00/s0_4_how_memory_works/adjacent_memory_model.py
# Run:  python adjacent_memory_model.py
#
# A MODEL of the failure in this section's industry story, not OpenSSL's
# code. One flat strip of memory: a small request sits right next to
# data that belongs to somebody else.

memory = bytearray(8)                      # 8 unrelated bytes first
PAYLOAD_START = len(memory)
memory += b"bird"                          # the 4-byte request payload
memory += b"|user=ana;password=hunter2;key=7f3a"   # its neighbours

PAYLOAD_LEN = 4
AVAILABLE = len(memory) - PAYLOAD_START    # everything from the payload on


# An "echo" service: the sender states a length, we send back that many bytes.
def echo_buggy(claimed_length):
    return bytes(memory[PAYLOAD_START:PAYLOAD_START + claimed_length])


# The fix: never trust a length the sender claims without checking it.
def echo_fixed(claimed_length):
    if claimed_length > PAYLOAD_LEN:
        return None                        # reject the request
    return bytes(memory[PAYLOAD_START:PAYLOAD_START + claimed_length])


print("honest request, length 4:")
print("   buggy ->", echo_buggy(4))
print("   fixed ->", echo_fixed(4))

print(f"\nlying request, length {AVAILABLE}:")
print("   buggy ->", echo_buggy(AVAILABLE))
print("   fixed ->", echo_fixed(AVAILABLE))

assert echo_buggy(AVAILABLE).endswith(b"key=7f3a")
assert echo_fixed(AVAILABLE) is None

# Most languages check bounds for you on their own structures:
try:
    [1, 2, 3][10]
except IndexError:
    print("\n[1, 2, 3][10] -> IndexError (the language built the wall)")
