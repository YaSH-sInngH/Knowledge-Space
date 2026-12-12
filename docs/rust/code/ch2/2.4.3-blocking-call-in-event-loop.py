import asyncio, time

async def good():
    await asyncio.sleep(0.2)

async def bad():
    time.sleep(0.2)                  # a blocking call inside a coroutine

async def main(coro, n=10):
    t = time.perf_counter()
    await asyncio.gather(*[coro() for _ in range(n)])
    return time.perf_counter() - t

print(f"10 x await asyncio.sleep(0.2): {asyncio.run(main(good)):.2f}s")
print(f"10 x time.sleep(0.2):          {asyncio.run(main(bad)):.2f}s")
