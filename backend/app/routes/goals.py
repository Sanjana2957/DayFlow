from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Response, status

from app.dependencies import get_current_user, get_db
from app.schemas.goal import GoalCreateRequest, GoalResponse, GoalUpdateRequest
from app.schemas.goal import GoalMilestoneCreateRequest, GoalMilestoneResponse, GoalMilestoneUpdateRequest
from app.services import goal_service

router = APIRouter(prefix="/goals", tags=["Goals"])


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> GoalResponse:
    return goal_service.create_goal(db=db, user_id=current_user["_id"], payload=payload)


@router.get("", response_model=List[GoalResponse])
def list_goals(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> List[GoalResponse]:
    return goal_service.list_goals(db=db, user_id=current_user["_id"])


@router.post("/milestones", response_model=GoalMilestoneResponse, status_code=status.HTTP_201_CREATED)
def create_milestone(payload: GoalMilestoneCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return goal_service.create_milestone(db, current_user["_id"], payload)


@router.get("/milestones", response_model=List[GoalMilestoneResponse])
def list_milestones(goal_id: Optional[str] = None, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return goal_service.list_milestones(db, current_user["_id"], goal_id)


@router.put("/milestones/{milestone_id}", response_model=GoalMilestoneResponse)
def update_milestone(milestone_id: str, payload: GoalMilestoneUpdateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return goal_service.update_milestone(db, current_user["_id"], milestone_id, payload)


@router.delete("/milestones/{milestone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_milestone(milestone_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    goal_service.delete_milestone(db, current_user["_id"], milestone_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{goal_id}", response_model=GoalResponse)
def get_goal(
    goal_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> GoalResponse:
    return goal_service.get_goal(db=db, user_id=current_user["_id"], goal_id=goal_id)


@router.put("/{goal_id}", response_model=GoalResponse)
def update_goal(
    goal_id: str,
    payload: GoalUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> GoalResponse:
    return goal_service.update_goal(
        db=db, user_id=current_user["_id"], goal_id=goal_id, payload=payload
    )


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> Response:
    goal_service.delete_goal(db=db, user_id=current_user["_id"], goal_id=goal_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
