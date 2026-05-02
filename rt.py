import asyncio, aiohttp

async def test():
    got429 = 0
    accepted = 0
    connector = aiohttp.TCPConnector(limit=300)
    async with aiohttp.ClientSession(connector=connector) as s:
        tasks = [s.post('http://127.0.0.1:8000/signals', json={'component_id':'RATE_FINAL','component_type':'RDBMS','severity':'LOW','error_type':'TEST','message':'rate'}) for _ in range(500)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, Exception): continue
            if hasattr(r, 'status'):
                if r.status == 429: got429 += 1
                elif r.status == 202: accepted += 1
                await r.release()
    print('Accepted: ' + str(accepted) + ' | Got 429: ' + str(got429))
    print('PASS' if got429 > 0 else 'FAIL')

asyncio.run(test())
