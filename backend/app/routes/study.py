from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Response, status

from app.dependencies import get_current_user, get_db, require_student
from app.schemas.study import *
from app.services import study_service

router = APIRouter(
    prefix="/study",
    tags=["Advanced Study Planning"],
    dependencies=[Depends(require_student)],
)


@router.post("/subjects", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(payload: SubjectCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.create_subject(db, current_user["_id"], payload)

@router.get("/subjects", response_model=List[SubjectResponse])
def list_subjects(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.list_subjects(db, current_user["_id"])

@router.get("/subjects/{item_id}", response_model=SubjectResponse)
def get_subject(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.get_subject(db, current_user["_id"], item_id)

@router.put("/subjects/{item_id}", response_model=SubjectResponse)
def update_subject(item_id: str, payload: SubjectUpdateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.update_subject(db, current_user["_id"], item_id, payload)

@router.delete("/subjects/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    study_service.delete_subject(db, current_user["_id"], item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/topics", response_model=TopicResponse, status_code=status.HTTP_201_CREATED)
def create_topic(payload: TopicCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.create_topic(db, current_user["_id"], payload)

@router.get("/topics", response_model=List[TopicResponse])
def list_topics(subject_id: Optional[str] = Query(default=None), current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.list_topics(db, current_user["_id"], subject_id)

@router.get("/topics/{item_id}", response_model=TopicResponse)
def get_topic(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.get_topic(db, current_user["_id"], item_id)

@router.put("/topics/{item_id}", response_model=TopicResponse)
def update_topic(item_id: str, payload: TopicUpdateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.update_topic(db, current_user["_id"], item_id, payload)

@router.delete("/topics/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    study_service.delete_topic(db, current_user["_id"], item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/examinations", response_model=ExaminationResponse, status_code=status.HTTP_201_CREATED)
def create_exam(payload: ExaminationCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.create_exam(db, current_user["_id"], payload)

@router.get("/examinations", response_model=List[ExaminationResponse])
def list_exams(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.list_exams(db, current_user["_id"])

@router.get("/examinations/{item_id}", response_model=ExaminationResponse)
def get_exam(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.get_exam(db, current_user["_id"], item_id)

@router.put("/examinations/{item_id}", response_model=ExaminationResponse)
def update_exam(item_id: str, payload: ExaminationUpdateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.update_exam(db, current_user["_id"], item_id, payload)

@router.delete("/examinations/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    study_service.delete_exam(db, current_user["_id"], item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sessions", response_model=StudySessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(payload: StudySessionCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.create_session(db, current_user["_id"], payload)

@router.get("/sessions", response_model=List[StudySessionResponse])
def list_sessions(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.list_sessions(db, current_user["_id"])

@router.put("/sessions/{item_id}", response_model=StudySessionResponse)
def update_session(item_id: str, payload: StudySessionUpdateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.update_session(db, current_user["_id"], item_id, payload)

@router.delete("/sessions/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    study_service.delete_session(db, current_user["_id"], item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/revisions", response_model=RevisionResponse, status_code=status.HTTP_201_CREATED)
def create_revision(payload: RevisionCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.create_revision(db, current_user["_id"], payload)

@router.get("/revisions", response_model=List[RevisionResponse])
def list_revisions(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.list_revisions(db, current_user["_id"])

@router.put("/revisions/{item_id}", response_model=RevisionResponse)
def update_revision(item_id: str, payload: RevisionUpdateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.update_revision(db, current_user["_id"], item_id, payload)

@router.delete("/revisions/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_revision(item_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    study_service.delete_revision(db, current_user["_id"], item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/schedule/preview")
def preview_schedule(payload: StudySchedulePreviewRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.preview_study_schedule(db, current_user, payload)

@router.post("/schedule/apply")
def apply_schedule(payload: StudyScheduleApplyRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.apply_study_schedule_preview(db, current_user["_id"], payload)

@router.get("/schedule/adapt-missed")
def adapt_missed(from_date: Optional[str] = Query(default=None), current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    target = date.fromisoformat(from_date) if from_date else date.today()
    return study_service.adapt_missed_sessions(db, current_user["_id"], target)

@router.get("/analytics")
def study_analytics(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return study_service.get_study_analytics(db, current_user["_id"])
