import httpx, asyncio, re

async def test():
    url = 'https://www.geeksforgeeks.org/user/amithadcrzk/'
    async with httpx.AsyncClient() as c:
        r = await c.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=20, follow_redirects=True)
        print(f'Final URL: {r.url}')
        print(f'Status: {r.status_code}')
        print(f'Length: {len(r.text)}')
        patterns = ['totalProblemsSolved', 'codingScore', 'instituteRank', 'currentStreak', 'maxStreak', 'languagesUsed']
        for p in patterns:
            m = re.search(rf'"{p}"\s*:\s*"?(\d+)"?', r.text)
            if m:
                print(f'  {p}: {m.group(1)}')
            else:
                print(f'  {p}: NOT FOUND')

asyncio.run(test())