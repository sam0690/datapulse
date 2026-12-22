import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.audit import audit
from app.core.rbac import require_role
from app.modules.auth.deps import CurrentUser, Session
from app.modules.teams.models import Team, TeamMember
from app.modules.users.models import User

router = APIRouter(prefix="/teams", tags=["teams"])
Lead = Depends(require_role("lead"))


class TeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    slack_channel: str | None = None


class TeamOut(BaseModel):
    id: uuid.UUID
    name: str
    slack_channel: str | None
    member_ids: list[uuid.UUID]


class MembersIn(BaseModel):
    user_ids: list[uuid.UUID]


async def _out(s: Session, t: Team) -> TeamOut:
    ids = (await s.scalars(select(TeamMember.user_id).where(TeamMember.team_id == t.id))).all()
    return TeamOut(id=t.id, name=t.name, slack_channel=t.slack_channel, member_ids=sorted(ids))


@router.get("", response_model=list[TeamOut])
async def list_teams(s: Session, _: CurrentUser) -> list[TeamOut]:
    return [await _out(s, t) for t in await s.scalars(select(Team).order_by(Team.name))]


@router.post("", response_model=TeamOut, status_code=201)
async def create_team(body: TeamIn, s: Session, request: Request, me: User = Lead) -> TeamOut:
    t = Team(id=uuid.uuid4(), name=body.name, slack_channel=body.slack_channel)
    s.add(t)
    try:
        await s.flush()
    except IntegrityError:
        raise HTTPException(409, "Team name already exists") from None
    await audit(s, request, actor_id=me.id, action="create", entity_type="team", entity_id=t.id,
                after={"name": t.name})  # fmt: skip
    await s.commit()
    return await _out(s, t)


@router.put("/{team_id}/members", response_model=TeamOut)
async def set_members(
    team_id: uuid.UUID, body: MembersIn, s: Session, request: Request, me: User = Lead
) -> TeamOut:
    t = await s.get(Team, team_id)
    if t is None:
        raise HTTPException(404, "Team not found")
    wanted = set(body.user_ids)
    found = set((await s.scalars(select(User.id).where(User.id.in_(wanted)))).all())
    if found != wanted:
        raise HTTPException(422, "Unknown user id in user_ids")
    before = (await _out(s, t)).member_ids
    await s.execute(delete(TeamMember).where(TeamMember.team_id == team_id))
    s.add_all(TeamMember(team_id=team_id, user_id=u) for u in wanted)
    await audit(s, request, actor_id=me.id, action="update", entity_type="team", entity_id=team_id,
                before={"members": before}, after={"members": sorted(wanted)})  # fmt: skip
    await s.commit()
    return await _out(s, t)
