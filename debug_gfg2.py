import httpx, asyncio, re

async def test():
    url = 'https://www.geeksforgeeks.org/user/amithadcrzk/'
    async with httpx.AsyncClient() as c:
        r = await c.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=20, follow_redirects=True)
        # Save HTML for inspection
        with open('debug_gfg.html', 'w', encoding='utf-8') as f:
            f.write(r.text)
        print(f'Saved to debug_gfg.html ({len(r.text)} chars)')
        # Search for any data patterns
        for term in ['problems', 'solved', 'coding', 'score', 'rank', 'streak', 'language']:
            matches = re.findall(rf'[>\s]({term}[^<\s]*)[<\s]', r.text, re.IGNORECASE)
            if matches:
                print(f'{term}: {matches[:5]}')

asyncio.run(test())