from __future__ import annotations
from pymongo import ASCENDING

class ConfigStore:
    def __init__(self, database):
        self.collection = database["suggestx_config"]

    def initialize(self):
        self.collection.create_index([("guild_id", ASCENDING)], unique=True)

    def get(self, guild_id: int) -> dict | None:
        return self.collection.find_one({"guild_id": str(guild_id)})

    def ensure(self, guild_id: int) -> dict:
        self.collection.update_one(
            {"guild_id": str(guild_id)},
            {"$setOnInsert": {"guild_id": str(guild_id), "staff_role_ids": [],
                              "audit_channel_id": None, "enabled": True}},
            upsert=True,
        )
        return self.get(guild_id) or {}

    def set_staff_roles(self, guild_id: int, role_ids: list[int]):
        self.ensure(guild_id)
        self.collection.update_one({"guild_id": str(guild_id)},
                                   {"$set": {"staff_role_ids": [str(x) for x in role_ids]}})

    def add_staff_role(self, guild_id: int, role_id: int):
        self.ensure(guild_id)
        self.collection.update_one({"guild_id": str(guild_id)},
                                   {"$addToSet": {"staff_role_ids": str(role_id)}})

    def remove_staff_role(self, guild_id: int, role_id: int):
        self.collection.update_one({"guild_id": str(guild_id)},
                                   {"$pull": {"staff_role_ids": str(role_id)}})

    def set_audit_channel(self, guild_id: int, channel_id: int | None):
        self.ensure(guild_id)
        self.collection.update_one({"guild_id": str(guild_id)},
                                   {"$set": {"audit_channel_id": str(channel_id) if channel_id else None}})

    def set_enabled(self, guild_id: int, enabled: bool):
        self.ensure(guild_id)
        self.collection.update_one({"guild_id": str(guild_id)}, {"$set": {"enabled": bool(enabled)}})
