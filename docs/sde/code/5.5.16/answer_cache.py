"""Async exact-answer reuse and single-flight; deterministic fake inference."""
import asyncio


class Chatbot:
    def __init__(self):
        self.members = {('alice','Acme'),('bob','Beta')}
        self.corpus = {'Acme':1,'Beta':1}
        self.policy = {'Acme':1,'Beta':1}
        self.cache, self.inflight = {}, {}
        self.calls = 0
        self.gate = None
        self.started = asyncio.Event()

    def key(self, user, tenant, question, history):
        if (user,tenant) not in self.members:
            raise PermissionError('current membership required')
        return (user,tenant,question.strip(),tuple(history),self.corpus[tenant],
                self.policy[tenant],'model-v1','prompt-v2','en')

    async def ask(self, user, tenant, question, history=()):
        key = self.key(user,tenant,question,history)
        if key in self.cache:
            return self.cache[key]
        if key not in self.inflight:
            task = asyncio.create_task(self.generate_and_store(key))
            self.inflight[key] = task
            task.add_done_callback(lambda _: self.inflight.pop(key,None))
        return await asyncio.shield(self.inflight[key])

    async def generate_and_store(self, key):
        user,tenant,question,history,corpus,policy,*_ = key
        self.calls += 1
        self.started.set()
        await asyncio.sleep(0)
        if self.gate is not None:
            await self.gate.wait()
        # Stable deterministic fake; no factual quality claim.
        answer = f'{tenant}: {question}; corpus={corpus}; history={history}'
        if self.key(user,tenant,question,history) != key:
            raise RuntimeError('eligibility/configuration changed during generation')
        self.cache[key] = answer
        return answer


async def main():
    bot = Chatbot()
    first, second = await asyncio.gather(bot.ask('alice','Acme','policy?'),bot.ask('alice','Acme','policy?'))
    assert first == second and bot.calls == 1
    assert await bot.ask('alice','Acme','policy?') == first and bot.calls == 1
    assert 'Beta:' in await bot.ask('bob','Beta','policy?')
    bot.corpus['Acme'] = 2
    assert await bot.ask('alice','Acme','policy?') != first
    bot.gate = asyncio.Event(); bot.started.clear()
    pending = asyncio.create_task(bot.ask('alice','Acme','new question'))
    await bot.started.wait()
    bot.members.remove(('alice','Acme'))
    bot.gate.set()
    try:
        await pending
    except PermissionError:
        pass
    else:
        raise AssertionError('revoked result was served')
    assert not any(key[2] == 'new question' for key in bot.cache)
    print('single-flight, exact hits, tenant/corpus keys, and in-flight revocation passed')


if __name__ == '__main__':
    asyncio.run(main())
