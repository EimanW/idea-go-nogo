"""Forward the dedicated Phase 4 loopback endpoints."""

import asyncio
import sys

ENDPOINTS = {
    "registry": ("127.0.0.1", 5014, "idea-phase4-registry", 5000),
    "final-jenkins": ("0.0.0.0", 8080, "idea-final-jenkins", 8080),
    "jenkins": ("0.0.0.0", 8080, "idea-phase4-jenkins", 8080),
    "compose": ("0.0.0.0", 8080, "ui", 8080),
}


async def copy(source, target):
    while chunk := await source.read(65536):
        target.write(chunk)
        await target.drain()
    if target.can_write_eof():
        target.write_eof()


async def relay(reader, writer, target):
    try:
        upstream_reader, upstream_writer = await asyncio.open_connection(*target)
        try:
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(copy(reader, upstream_writer))
                tasks.create_task(copy(upstream_reader, writer))
        finally:
            upstream_writer.close()
    finally:
        writer.close()


async def main():
    endpoint = sys.argv[1] if len(sys.argv) == 2 else "registry"
    bind, port, host, upstream = ENDPOINTS[endpoint]
    server = await asyncio.start_server(lambda reader, writer: relay(reader, writer, (host, upstream)), bind, port)
    async with server:
        await server.serve_forever()


asyncio.run(main())
