"""Actual asyncio cancellation; independent task models external execution."""
import asyncio


async def local_wait(released):
    try:
        await asyncio.Event().wait()
    finally:
        released.set()


async def independent_effect(started, permitted, effects):
    started.set()
    await permitted.wait()
    effects.append('committed')
    return 'answer'


async def main():
    loop = asyncio.get_running_loop()
    released = asyncio.Event()
    deadline = loop.time() + 0.02
    try:
        async with asyncio.timeout_at(deadline):
            await asyncio.sleep(0)  # an earlier cooperative stage
            await local_wait(released)
    except TimeoutError:
        pass
    else:
        raise AssertionError('unbounded wait unexpectedly completed')
    assert released.is_set()

    started, permitted = asyncio.Event(), asyncio.Event()
    effects = []
    remote = asyncio.create_task(independent_effect(started, permitted, effects))
    try:
        await started.wait()
        try:
            async with asyncio.timeout(0.02):
                await asyncio.shield(remote)
        except TimeoutError:
            pass
        else:
            raise AssertionError('caller did not time out')
        assert not remote.done() and effects == []
        permitted.set()
        assert await remote == 'answer'
        assert effects == ['committed']
    finally:
        if not remote.done():
            remote.cancel()
        await asyncio.gather(remote, return_exceptions=True)
    print('local cancellation cleanup and effect after caller timeout passed')


if __name__ == '__main__':
    asyncio.run(main())
