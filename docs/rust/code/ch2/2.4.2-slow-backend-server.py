import asyncio, sys
async def handle(r, w):
    await r.readline()
    await asyncio.sleep(float(sys.argv[2]))          # stand-in for a slow backend
    w.write(b"ok\n"); await w.drain(); w.close()
async def main(port):
    s = await asyncio.start_server(handle, "127.0.0.1", port, backlog=4096)
    async with s: await s.serve_forever()
asyncio.run(main(int(sys.argv[1])))
