from pydantic import BaseModel


class Transfer(BaseModel):
    player_out_name: str
    player_in_name: str


class Rotation(BaseModel):
    player_in_name: str
    player_out_name: str


class ChatResponse(BaseModel):
    message: str
    transfers: list[Transfer] = []
    rotations: list[Rotation] = []
    captain_name: str | None = None
    formation: str | None = None
