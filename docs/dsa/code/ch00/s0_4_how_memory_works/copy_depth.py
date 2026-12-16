# File: ch00/s0_4_how_memory_works/copy_depth.py
# Run:  python copy_depth.py
import copy

# --- The classic trap: multiplying a list of lists ---------------------
grid = [[0, 0, 0]] * 3          # three names for ONE row
grid[0][0] = 9
print("grid made with * 3 :", grid)
print("rows are one object:", grid[0] is grid[1] is grid[2])

grid2 = []
for _ in range(3):
    grid2.append([0, 0, 0])     # a fresh row each time
grid2[0][0] = 9
print("grid built by loop :", grid2)

# --- Shallow copy versus deep copy ---------------------------------------
board = [[1, 2], [3, 4]]
shallow = board.copy()          # new OUTER list, same inner rows
deep = copy.deepcopy(board)     # new outer list AND new inner rows

board[0][0] = 99                # change something inside a row
print("\nafter board[0][0] = 99:")
print("   board  :", board)
print("   shallow:", shallow, "  <- the row is shared")
print("   deep   :", deep, "  <- fully independent")

board.append([5, 6])            # change the outer list instead
print("\nafter board.append([5, 6]):")
print("   board  :", board)
print("   shallow:", shallow, "  <- outer list was copied")

print("\nshallow is board       :", shallow is board)
print("shallow[0] is board[0] :", shallow[0] is board[0])
print("deep[0] is board[0]    :", deep[0] is board[0])
