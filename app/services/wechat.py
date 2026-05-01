from httpx import AsyncClient

from app.core.config import settings

WECHAT_API_BASE = "https://api.weixin.qq.com"


async def exchange_code_for_openid(code: str) -> dict[str, object]:
    url = f"{WECHAT_API_BASE}/sns/jscode2session"
    params = {
        "appid": settings.WECHAT_APP_ID,
        "secret": settings.WECHAT_APP_SECRET,
        "js_code": code,
        "grant_type": "authorization_code",
    }
    async with AsyncClient() as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        if "errcode" in data and data["errcode"] != 0:
            raise ValueError(f"WeChat API error: {data.get('errmsg', 'unknown')}")
        return data  # type: ignore[no-any-return]


async def get_access_token() -> str:
    url = f"{WECHAT_API_BASE}/cgi-bin/token"
    params = {
        "grant_type": "client_credential",
        "appid": settings.WECHAT_APP_ID,
        "secret": settings.WECHAT_APP_SECRET,
    }
    async with AsyncClient() as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        if "errcode" in data and data["errcode"] != 0:
            raise ValueError(f"WeChat token API error: {data.get('errmsg', 'unknown')}")
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError("WeChat access_token missing")
        return token
