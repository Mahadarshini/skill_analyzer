import httpx, asyncio, re

async def test():
    url = 'https://www.geeksforgeeks.org/user/amithadcrzk/'
    async with httpx.AsyncClient() as c:
        r = await c.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=20, follow_redirects=True)
        # Search for numeric patterns that look like stats
        # Look for patterns like "Total Problems Solved" followed by number
        for term in ['Total Problems', 'Problems Solved', 'Coding Score', 'Institute Rank', 'Current Streak', 'Max Streak', 'Coding Score']:
            pattern = rf'{re.escape(term)}[^0-9]*([0-9,]+)'
            matches = re.findall(pattern, r.text, re.IGNORECASE)
            if matches:
                print(f'{term}: {matches[:5]}')

asyncio.run(test())