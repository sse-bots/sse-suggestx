from __future__ import annotations
from pymongo import ASCENDING

class PanelStore:
    def __init__(self, database):
        self.collection = database["suggestx_panels"]

    def initialize(self):
        self.collection.create_index([("guild_id", ASCENDING), ("panel_id", ASCENDING)], unique=True)
        self.collection.create_index([("guild_id", ASCENDING), ("enabled", ASCENDING)])

    def create(self, guild_id: int, panel_id: str, data: dict):
        document = {"guild_id": str(guild_id), "panel_id": panel_id, **data}
        self.collection.insert_one(document)
        return document

    def get(self, guild_id: int, panel_id: str):
        return self.collection.find_one({"guild_id": str(guild_id), "panel_id": panel_id})

    def list(self, guild_id: int):
        return list(self.collection.find({"guild_id": str(guild_id)}).sort("created_at", 1))

    def update(self, guild_id: int, panel_id: str, values: dict):
        return self.collection.update_one(
            {"guild_id": str(guild_id), "panel_id": panel_id}, {"$set": values}
        ).matched_count > 0

    def delete(self, guild_id: int, panel_id: str):
        return self.collection.delete_one({"guild_id": str(guild_id), "panel_id": panel_id}).deleted_count > 0

    def delete_channel_refs(self, guild_id: int, channel_id: int):
        self.collection.update_many(
            {"guild_id": str(guild_id), "$or": [
                {"panel_channel_id": str(channel_id)}, {"destination_channel_id": str(channel_id)}
            ]},
            {"$set": {"enabled": False, "channel_missing": True}},
        )
