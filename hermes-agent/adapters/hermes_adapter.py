
import os

from dotenv import load_dotenv
import httpx

load_dotenv()


class HermesAdapter:
    def __init__(self):
        self.base_url = os.environ["HERMES_BASE_URL"].rstrip("/")
        self.api_key = os.environ["HERMES_API_KEY"]

        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}"
            },
            timeout=120.0,
        )

    async def chat(self, message: str) -> str:
        response = await self.client.post(
            "/chat/completions",
            json={
                "model": "hermes-agent",
                "messages": [
                    {
                        "role": "user",
                        "content": message,
                    }
                ],
            },
        )

        response.raise_for_status()
        data = response.json()

        return data["choices"][0]["message"]["content"]

    async def close(self):
        await self.client.aclose()
