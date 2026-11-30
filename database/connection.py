from pymongo import MongoClient
from sse_bot_core.activation import _configure_srv_dns

def create_mongo_client(uri: str) -> MongoClient:
    _configure_srv_dns(uri)
    client = MongoClient(
        uri, serverSelectionTimeoutMS=15000, connectTimeoutMS=10000,
        appname="SSE-SuggestX",
    )
    try:
        client.admin.command("ping")
    except Exception:
        client.close()
        raise
    return client
