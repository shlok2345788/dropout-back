from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.ml.schema import APPLICATION_MODES, PARENT_QUALIFICATION_GROUP, PREVIOUS_QUALIFICATION_GROUP
from app.schemas.common import APIModel

StudentStatus = Literal["active", "withdrawn", "graduated"]
RiskBand = Literal["Low", "Medium", "High"]


class EnrolmentData(APIModel):
    """Information known when the student enrols (model inputs)."""
    admission_grade: float = Field(ge=0, le=200, description="Admission grade, 0-200 scale")
    previous_qualification_grade: float = Field(ge=0, le=200)
    age_at_enrollment: int = Field(ge=15, le=80)
    application_order: int = Field(ge=0, le=9, description="Preference order of this programme (0 = first)")
    application_mode: int
    previous_qualification: int
    mother_qualification: int
    father_qualification: int
    daytime_attendance: bool
    displaced: bool = Field(description="Living away from the family home")
    scholarship_holder: bool

    @field_validator("application_mode")
    @classmethod
    def _mode(cls, v: int) -> int:
        if v not in APPLICATION_MODES:
            raise ValueError("Unknown application mode code")
        return v

    @field_validator("previous_qualification")
    @classmethod
    def _prev(cls, v: int) -> int:
        if v not in PREVIOUS_QUALIFICATION_GROUP:
            raise ValueError("Unknown previous qualification code")
        return v

    @field_validator("mother_qualification", "father_qualification")
    @classmethod
    def _parent(cls, v: int) -> int:
        if v not in PARENT_QUALIFICATION_GROUP:
            raise ValueError("Unknown qualification code")
        return v


class FinancialStatus(APIModel):
    """Current status; None = not recorded."""
    tuition_fees_up_to_date: bool | None = None
    debtor: bool | None = None


class StudentCreate(APIModel):
    student_number: str = Field(pattern=r"^[A-Za-z0-9\-]{3,32}$")
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    department_code: str = Field(max_length=10)
    intake_year: int = Field(ge=1990, le=2100)
    current_semester: int = Field(ge=1, le=12)
    status: StudentStatus = "active"
    enrolment: EnrolmentData
    financial: FinancialStatus = FinancialStatus()


class StudentUpdate(APIModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    department_code: str | None = Field(default=None, max_length=10)
    current_semester: int | None = Field(default=None, ge=1, le=12)
    status: StudentStatus | None = None
    enrolment: EnrolmentData | None = None
    financial: FinancialStatus | None = None


class LatestRisk(BaseModel):
    probability: float
    risk_band: RiskBand
    stage: str
    model_version: str
    assessed_at: datetime


class StudentSummary(BaseModel):
    id: str
    student_number: str
    first_name: str
    last_name: str
    department_code: str
    department_name: str | None = None
    intake_year: int
    current_semester: int
    status: StudentStatus
    latest_risk: LatestRisk | None = None
    open_follow_ups: int = 0
    attendance_rate: float | None = None


class StudentDetail(StudentSummary):
    enrolment: EnrolmentData
    financial: FinancialStatus
    created_at: datetime
    updated_at: datetime


class AcademicRecordIn(APIModel):
    semester: int = Field(ge=1, le=12)
    academic_year: str = Field(pattern=r"^\d{4}/\d{2}$", description="e.g. 2025/26")
    units_credited: int = Field(ge=0, le=40)
    units_enrolled: int = Field(ge=0, le=40)
    units_evaluations: int = Field(ge=0, le=60)
    units_approved: int = Field(ge=0, le=40)
    grade_avg: float = Field(ge=0, le=20, description="Average grade, 0-20 scale")
    units_without_evaluations: int = Field(ge=0, le=40)

    @model_validator(mode="after")
    def _consistent(self) -> "AcademicRecordIn":
        if self.units_approved > self.units_enrolled + self.units_credited:
            raise ValueError("units_approved cannot exceed units_enrolled + units_credited")
        return self


class AcademicRecordOut(AcademicRecordIn):
    model_config = {"extra": "ignore"}
    id: str
    student_id: str
    approval_rate: float | None = None


class AttendanceWeek(BaseModel):
    semester: int
    week: int
    sessions_scheduled: int
    sessions_attended: int
    rate: float


class AttendanceSummary(BaseModel):
    student_id: str
    overall_rate: float | None
    weeks: list[AttendanceWeek]
    source: str | None = None
