"""Fill the cache of who-europe-mcp at build time with the server's own download code.

What it fetches: the seven raw files of the WHO Mortality Database, WHO's documentation of their cause lists and the
PDF with WHO's loss function for years of life lost. Nothing from the WHO/Europe API is stored: the server keeps
those answers for one to seven days only, so a stored copy would be stale in the main run.
"""

import asyncio

from who_europe_mcp import _wmd, _wmd_docs, _yll


async def main() -> None:
    files = _wmd.MortalityFiles()
    for name in _wmd.ALL_FILES:
        meta = await files.download(name)
        print(meta["file"], meta["bytes"], meta["last_modified"], flush=True)
    await _wmd_docs.load()
    await _yll.load_who_ghe()


asyncio.run(main())
