from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, date
import uuid


class ForecastChartPoint(BaseModel):
    date: str
    actual: Optional[float] = None
    predicted: Optional[float] = None
    lower: Optional[float] = None
    upper: Optional[float] = None


class StaffingRecommendation(BaseModel):
    date: str
    predicted_footfall: float
    recommended_tellers: int
    expected_wait_minutes: Optional[float] = None
    arrival_rate_per_hour: float


class ForecastResultResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    model_type: str
    forecast_date: date
    predicted_footfall: float
    confidence_lower: float
    confidence_upper: float
    actual_footfall: Optional[float] = None
    mae: Optional[float] = None
    created_at: datetime
    model_config = {"from_attributes": True}


class ForecastRequest(BaseModel):
    days_ahead: int = 7
    models: List[str] = ["ARIMA", "PROPHET", "ENSEMBLE"]


class ForecastAccuracyResponse(BaseModel):
    branch_id: uuid.UUID
    model_type: str
    mae: float
    rmse: float
    mape: float
    data_points: int


class ForecastComparisonResponse(BaseModel):
    forecast_date: date
    arima_prediction: Optional[float] = None
    prophet_prediction: Optional[float] = None
    ensemble_prediction: Optional[float] = None
    confidence_lower: Optional[float] = None
    confidence_upper: Optional[float] = None
    actual: Optional[float] = None
