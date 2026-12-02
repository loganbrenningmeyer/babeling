from pydantic import BaseModel


class MeResponse(BaseModel):
    # App database ID / Clerk account ID are both exposed to the client.
    id: int
    clerkUserId: str
    lastSeenAt: object | None
