"""Local dry run only: a TCP pass-through in front of the local Postgres that counts bytes in each direction.

  python pg_byte_proxy.py <listen_port> <pg_port> <stats.json>

Point the local API server and LT_DATABASE_URL at <listen_port>; the runner reads <stats.json> (LT_PG_PROXY_STATS) before
and after each phase. "to_client" is what Neon bills as egress (public network transfer, Free: 5 GB per project and
month, then the compute is suspended), so the dry run gives the database egress per student for the cost estimate.
Plain TCP (no TLS locally); Neon's TLS adds a few per cent. Listens on 127.0.0.1 only.
"""
import asyncio
import json
import sys
import time

stats = {"to_client": 0, "to_server": 0, "connections": 0}


async def pipe(reader, writer, key):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            stats[key] += len(data)
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle(cr, cw, pg_port):
    stats["connections"] += 1
    try:
        sr, sw = await asyncio.open_connection("127.0.0.1", pg_port)
    except OSError:
        cw.close()
        return
    await asyncio.gather(pipe(cr, sw, "to_server"), pipe(sr, cw, "to_client"))


async def dump(path):
    while True:
        stats["t"] = time.time()
        json.dump(stats, open(path + ".tmp", "w"))
        import os
        os.replace(path + ".tmp", path)
        await asyncio.sleep(0.5)


async def main(listen, pg_port, path):
    srv = await asyncio.start_server(lambda r, w: handle(r, w, pg_port), "127.0.0.1", listen)
    async with srv:
        await asyncio.gather(srv.serve_forever(), dump(path))


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]))
