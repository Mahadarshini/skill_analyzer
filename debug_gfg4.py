import httpx, asyncio, re

async def test():
    url = 'https://www.geeksforgeeks.org/user/amithadcrzk/'
    async with httpx.AsyncClient() as c:
        r = await c.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=20, follow_redirects=True)
        # Search for all text that looks like stats
        # Look for common patterns in the HTML
        text = r.text
        # Find any section with numbers that could be stats
        # Look for <div> or <span> with numbers
        patterns = [
            r'Problems Solved[^0-9]*([0-9,]+)',
            r'Total Problems[^0-9]*([0-9,]+)',
            r'Coding Score[^0-9]*([0-9,]+)',
            r'Institute Rank[^0-9]*([0-9,]+)',
            r'Current Streak[^0-9]*([0-9,]+)',
            r'Max Streak[^0-9]*([0-9,]+)',
            r'Difficulty[^0-9]*([0-9,]+)',
            r'Easy[^0-9]*([0-9,]+)',
            r'Medium[^0-9]*([0-9,]+)',
            r'Hard[^0-9]*([0-9,]+)',
            r'School[^0-9]*([0-9,]+)',
            r'Basic[^0-9]*([0-9,]+)',
        ]
        for pat in patterns:
            matches = re.findall(pat, text, re.IGNORECASE)
            if matches:
                print(f'{pat}: {matches[:10]}')

asyncio.run(test())