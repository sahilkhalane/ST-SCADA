import asyncio
import os
from urllib.parse import urlsplit

from asyncua import Client
from pymodbus.client import AsyncModbusTcpClient

from app.database.db import now
from app.services.readings import sample


async def poll(d, tags):
    allowed = os.environ.get("READ_ENDPOINTS", "").split(",")
    modbus = d["connector"] == "modbus_tcp"
    address = f"{d['host']}:{d['port']}" if modbus else d["opcua_url"]
    if not address or address not in allowed:
        return [sample(t, None, now(), d["connector"], "blocked") for t in tags]

    async def read(client, t):
        try:
            if modbus:
                fn = {
                    "holding": client.read_holding_registers,
                    "input": client.read_input_registers,
                    "coil": client.read_coils,
                    "discrete": client.read_discrete_inputs,
                }[t["register_type"]]
                r = await fn(
                    t["register_address"],
                    count=t["register_count"],
                    device_id=d["unit_id"],
                )
                if r.isError():
                    raise ValueError()
                v = (
                    r.bits
                    if t["register_type"] in ("coil", "discrete")
                    else r.registers
                )[0]
            else:
                v = await client.get_node(t["opcua_node_id"]).read_value()
            return sample(t, v, now(), d["connector"])
        except Exception:
            return sample(t, None, now(), d["connector"], "bad")

    try:
        async with asyncio.timeout(15):
            if modbus:
                client = AsyncModbusTcpClient(
                    d["host"], port=d["port"], timeout=3, retries=0
                )
                try:
                    if not await client.connect():
                        raise ConnectionError()
                    return [await read(client, t) for t in tags]
                finally:
                    client.close()
            if urlsplit(address).scheme != "opc.tcp":
                raise ValueError()
            async with Client(address, timeout=4) as client:
                return [await read(client, t) for t in tags]
    except Exception:
        return [sample(t, None, now(), d["connector"], "offline") for t in tags]
