import asyncio
import socket
import struct

import pytest
from asyncua import Server

from app.connectors.readonly import poll
from app.schemas.inputs import Tag


def unused():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def tag():
    return dict(
        Tag(
            site_id="s", device_id="d", name="Emulator", register_address=1, scale=0.1
        ).model_dump(),
        id="test",
    )


@pytest.mark.asyncio
async def test_modbus_loopback(monkeypatch):
    async def emulator(reader, writer):
        packet = await reader.readexactly(12)
        assert packet[7] == 3
        writer.write(packet[:4] + struct.pack(">HBBBH", 5, packet[6], 3, 2, 375))
        await writer.drain()
        writer.close()

    port = unused()
    device = dict(host="127.0.0.1", port=port, connector="modbus_tcp", unit_id=1)
    monkeypatch.setenv("READ_ENDPOINTS", "")
    assert (await poll(device, [tag()]))[0]["quality"] == "blocked"
    monkeypatch.setenv("READ_ENDPOINTS", f"127.0.0.1:{port}")
    async with await asyncio.start_server(emulator, "127.0.0.1", port):
        assert (await poll(device, [tag()]))[0]["value"] == 37.5


@pytest.mark.asyncio
async def test_opcua_loopback(monkeypatch):
    url = f"opc.tcp://127.0.0.1:{unused()}/sim/"
    monkeypatch.setenv("READ_ENDPOINTS", url)
    server = Server()
    await server.init()
    server.set_endpoint(url)
    idx = await server.register_namespace("urn:scada:local-test")
    node = await server.nodes.objects.add_variable(idx, "Temperature", 413)
    t = tag()
    t["opcua_node_id"] = node.nodeid.to_string()
    async with server:
        assert (await poll(dict(connector="opcua", opcua_url=url), [t]))[0][
            "value"
        ] == 41.3
