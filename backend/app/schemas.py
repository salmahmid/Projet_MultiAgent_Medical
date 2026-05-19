"""Schémas Pydantic pour l'API REST."""

from pydantic import BaseModel, Field


class SessionStartResponse(BaseModel):
  thread_id: str
  message: str


class ConsultationStartRequest(BaseModel):
  thread_id: str
  patient_case: str = Field(..., min_length=10, description="Description des symptômes ou du cas")


class ConsultationResumeRequest(BaseModel):
  thread_id: str
  patient_answer: str | None = None
  physician_treatment: str | None = None


class PatientAnswerItem(BaseModel):
  question: str
  answer: str


class ConsultationStatusResponse(BaseModel):
  thread_id: str
  status: str
  question_count: int
  pending_question: str | None
  patient_case: str | None = None
  patient_answers: list[PatientAnswerItem] = []
  diagnostic_summary: str | None
  interim_care: str | None
  physician_treatment: str | None
  final_report: str | None
  red_flags: list[str]


class ReportResponse(BaseModel):
  thread_id: str
  final_report: str
  disclaimer: str = "Ce système ne remplace pas une consultation médicale."
