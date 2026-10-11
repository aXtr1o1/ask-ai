import asyncio

from adapters.hermes_adapter import HermesAdapter


async def main():
    adapter = HermesAdapter()

    try:
        result = await adapter.chat(
            "Hello Hermes, introduce yourself."
        )
        print(result)
    finally:
        await adapter.close()


if __name__ == "__main__":
    asyncio.run(main())