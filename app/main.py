"""
Employee Attendance & Analytics API - STARTER

Run:  uvicorn app.main:app --port 8000
Env:  MONGO_URI, MONGO_DB (a local .env is loaded for convenience)

This file was written quickly by a colleague who has left the company. The happy path
works, but nobody has reviewed it. Read PROBLEM_STATEMENT.docx for what is expected of you,
openapi.yaml for the contract and DATA_MODEL.md for what is stored in MongoDB.
"""
import os
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, EmailStr, field_validator
from pymongo import MongoClient
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = client[os.getenv("MONGO_DB", "attendance_db")]

IST = timezone(timedelta(hours=5, minutes=30))

app = FastAPI(title="Employee Attendance & Analytics API", version="2.0.0")

@app.on_event("startup")
def create_indexes():
    db.employees.create_index("emp_code", unique=True)

    db.attendance_logs.create_index(
        [("emp_code", 1), ("date", 1)],
        unique=True
    )

    db.attendance_logs.create_index([("date", -1)])
    db.employees.create_index([("joined_on", 1)])
    db.employees.create_index([("department", 1), ("joined_on", 1)])



# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #



def compute_late_minutes(
    punch_in: datetime, shift_start: str, shift_end: str
) -> int:
    h, m = map(int, shift_start.split(":"))
    end_h, end_m = map(int, shift_end.split(":"))

    start = punch_in.replace(
        hour=h, minute=m, second=0, microsecond=0
    )

    overnight = (end_h, end_m) <= (h, m)

    if overnight and (punch_in.hour, punch_in.minute) < (end_h, end_m):
        start -= timedelta(days=1)

    seconds_late = (punch_in - start).total_seconds()

    if seconds_late <= 600:
        return 0

    return int(seconds_late // 60)


def compute_work_hours(punch_in: datetime, punch_out: datetime) -> float:
    seconds = int((punch_out - punch_in).total_seconds())
    hours = Decimal(seconds) / Decimal(3600)

    return float(
        hours.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )


def compute_overtime(
    punch_out: datetime, shift_start: str, shift_end: str, date_str: str
) -> int:
    start_h, start_m = map(int, shift_start.split(":"))
    end_h, end_m = map(int, shift_end.split(":"))

    attendance_date = datetime.strptime(date_str, "%Y-%m-%d").date()

    shift_end_date = attendance_date
    if (end_h, end_m) <= (start_h, start_m):
        shift_end_date += timedelta(days=1)

    shift_end_time = datetime(
        shift_end_date.year,
        shift_end_date.month,
        shift_end_date.day,
        end_h,
        end_m,
        tzinfo=IST,
    )

    minutes = int((punch_out - shift_end_time).total_seconds() // 60)
    return minutes if minutes >= 30 else 0




# --------------------------------------------------------------------------- #
# Models
# --------------------------------------------------------------------------- #

class EmployeeIn(BaseModel):
    emp_code: str
    name: str
    email: EmailStr
    department: str
    shift_start: str = "09:30"
    shift_end: str = "18:30"
    joined_on: str

    @field_validator("emp_code", "name", "department")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")
        return value

    @field_validator("shift_start", "shift_end")
    @classmethod
    def validate_shift_time(cls, value: str) -> str:
        try:
            parsed = datetime.strptime(value, "%H:%M")
        except ValueError:
            raise ValueError("Time must use HH:MM format")

        if parsed.strftime("%H:%M") != value:
            raise ValueError("Time must use HH:MM format")

        return value

    @field_validator("joined_on")
    @classmethod
    def validate_joined_on(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            raise ValueError("joined_on must use YYYY-MM-DD format")

        return value



class PunchInIn(BaseModel):
    emp_code: str
    punched_at: Optional[int] = None
    status: str = "PRESENT"

class PunchOutIn(BaseModel):
    emp_code: str
    punched_at: Optional[int] = None
    
class RegularizeIn(BaseModel):
    status: Optional[str] = None
    punch_in: Optional[int] = None
    punch_out: Optional[int] = None
    reason: str
    regularized_by: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if not 5 <= len(value) <= 200:
            raise ValueError("reason must contain 5 to 200 characters")
        return value

    @field_validator("regularized_by")
    @classmethod
    def validate_regularized_by(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= 50:
            raise ValueError("regularized_by must contain 1 to 50 characters")
        return value

# --------------------------------------------------------------------------- #
# Endpoints provided
# --------------------------------------------------------------------------- #

@app.get("/health")
def health():
    try:
        client.admin.command("ping")
        return {"status": "ok"}
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )




@app.post("/employees", status_code=201)
def create_employee(body: EmployeeIn):
    doc = body.model_dump()
    doc["created_at"] = datetime.now(timezone.utc)

    try:
        db.employees.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="emp_code already exists"
        )

    doc.pop("_id", None)
    return doc



@app.get("/employees")
def list_employees(department: Optional[str] = None, page: int = 1, page_size: int = 20):
    q = {}
    if department:
        q["department"] = department
    skip = (page - 1) * page_size
    total = db.employees.count_documents(q)
    items = list(db.employees.find(q, {"_id": 0}).skip(skip).limit(page_size))
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@app.post("/attendance/punch-in", status_code=201)
def punch_in(body: PunchInIn):
    emp = db.employees.find_one({"emp_code": body.emp_code})
    if not emp:
        raise HTTPException(404, "Employee not found")
    ts = (
    datetime.fromtimestamp(body.punched_at / 1000, tz=IST)
    if body.punched_at is not None
    else datetime.now(IST)
    ).replace(microsecond=0)
    shift_start = emp["shift_start"]
    shift_end = emp["shift_end"]

    d = ts.date()
    overnight = shift_end <= shift_start

    if overnight and ts.strftime("%H:%M") < shift_end:
        d -= timedelta(days=1)

    d = d.isoformat()
    
    doc = {
        "emp_code": body.emp_code,
        "date": d,
        "status": body.status,
        "punch_in": ts,
        "punch_out": None,
        "work_hours": None,
        "late_minutes": compute_late_minutes(
            ts, shift_start, shift_end
        ),
        "overtime_minutes": 0,
        "half_day": False,
        "history": [],
    }
    
    try:
        db.attendance_logs.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="already punched in for this date"
        )

    doc.pop("_id", None)
    return doc





@app.get("/attendance")
def list_attendance(
    emp_code: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
):
    if page < 1:
        raise HTTPException(400, "page must be at least 1")

    if page_size < 1 or page_size > 100:
        raise HTTPException(400, "page_size must be between 1 and 100")

    q = {}

    if emp_code:
        q["emp_code"] = emp_code

    if date_from or date_to:
        q["date"] = {}
        if date_from:
            q["date"]["$gte"] = date_from
        if date_to:
            q["date"]["$lte"] = date_to

    if status:
        q["status"] = status

    total = db.attendance_logs.count_documents(q)

    items = list(
        db.attendance_logs.find(q, {"_id": 0, "history": 0})
        .sort("date", -1)
        .skip((page - 1) * page_size)
        .limit(page_size)
    )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }



@app.post("/attendance/punch-out")
def punch_out(body: PunchOutIn):
    # 1. Check whether the employee exists.
    emp = db.employees.find_one({"emp_code": body.emp_code})
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    # 2. Get the punch-out time in IST and truncate to whole seconds.
    ts = (
        datetime.fromtimestamp(body.punched_at / 1000, tz=IST)
        if body.punched_at is not None
        else datetime.now(IST)
    ).replace(microsecond=0)

    # 3. Find the most recent attendance record punched in by this time.
    record = db.attendance_logs.find_one(
        {
            "emp_code": body.emp_code,
            "punch_in": {"$lte": ts},
        },
        sort=[("punch_in", -1)],
    )

    if record is None:
        raise HTTPException(status_code=404, detail="No punch-in found")

    if record.get("punch_out") is not None:
        raise HTTPException(
            status_code=409,
            detail="This attendance record is already punched out",
        )

    # MongoDB returns stored datetimes as naive UTC datetimes.
    punch_in = record["punch_in"]
    if punch_in.tzinfo is None:
        punch_in = punch_in.replace(tzinfo=timezone.utc)
    punch_in = punch_in.astimezone(IST)

    # 4. Validate the punch-out time.
    elapsed_seconds = (ts - punch_in).total_seconds()

    if elapsed_seconds <= 0 or elapsed_seconds > 24 * 60 * 60:
        raise HTTPException(
            status_code=422,
            detail="Punch-out must be after punch-in and within 24 hours",
        )

    # 5. Calculate the derived attendance fields.
    work_hours = compute_work_hours(punch_in, ts)
    overtime_minutes = compute_overtime(
        ts,
        emp["shift_start"],
        emp["shift_end"],
        record["date"],
    )
    half_day = work_hours < 4.50

    # 6. Atomically update the record.
    # Only one simultaneous request can change punch_out from None.
    updated = db.attendance_logs.find_one_and_update(
        {
            "_id": record["_id"],
            "punch_out": None,
        },
        {
            "$set": {
                "punch_out": ts,
                "work_hours": work_hours,
                "overtime_minutes": overtime_minutes,
                "half_day": half_day,
            }
        },
        return_document=ReturnDocument.AFTER,
    )

    if updated is None:
        raise HTTPException(
            status_code=409,
            detail="This attendance record was already punched out",
        )

    # 7. Convert timestamps to epoch milliseconds for the API response.
    def to_epoch_millis(value):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return int(value.timestamp() * 1000)

    updated.pop("_id", None)
    updated.setdefault("history", [])

    updated["punch_in"] = to_epoch_millis(updated["punch_in"])
    updated["punch_out"] = to_epoch_millis(updated["punch_out"])

    return updated


@app.patch("/attendance/{emp_code}/{date}")
def regularize_attendance(
    emp_code: str,
    date: str,
    body: RegularizeIn,
):
    # Validate the attendance date.
    try:
        parsed_date = datetime.strptime(date, "%Y-%m-%d")
        if parsed_date.strftime("%Y-%m-%d") != date:
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "date must use YYYY-MM-DD format")

    # Find the employee and attendance record.
    emp = db.employees.find_one({"emp_code": emp_code})
    if emp is None:
        raise HTTPException(404, "Employee not found")

    record = db.attendance_logs.find_one(
        {"emp_code": emp_code, "date": date}
    )
    if record is None:
        raise HTTPException(404, "Attendance record not found")

    # Convert MongoDB datetimes to IST.
    def as_ist(value):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(IST).replace(microsecond=0)

    def to_epoch_millis(value):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return int(value.timestamp() * 1000)

    # Only fields actually supplied by the client can be changed.
    supplied = body.model_fields_set
    requested_status = body.status if "status" in supplied else record["status"]

    if requested_status not in {
        "PRESENT", "WFH", "ON_DUTY", "ABSENT", "LEAVE"
    }:
        raise HTTPException(422, "Invalid status")

    # A status of ABSENT or LEAVE clears both punch times.
    if requested_status in {"ABSENT", "LEAVE"}:
        if "punch_in" in supplied or "punch_out" in supplied:
            raise HTTPException(
                422, "ABSENT and LEAVE cannot include punch times"
            )
        new_in = None
        new_out = None
    else:
        old_in = as_ist(record.get("punch_in"))
        old_out = as_ist(record.get("punch_out"))

        new_in = (
            datetime.fromtimestamp(body.punch_in / 1000, tz=timezone.utc)
            .astimezone(IST).replace(microsecond=0)
            if "punch_in" in supplied and body.punch_in is not None
            else old_in
        )
        new_out = (
            datetime.fromtimestamp(body.punch_out / 1000, tz=timezone.utc)
            .astimezone(IST).replace(microsecond=0)
            if "punch_out" in supplied and body.punch_out is not None
            else old_out
        )

        if new_in is None:
            raise HTTPException(
                422, "A presence status requires a punch_in"
            )

        # The punch-in must belong to this attendance date,
        # including the overnight-shift rule.
        start_h, start_m = map(int, emp["shift_start"].split(":"))
        end_h, end_m = map(int, emp["shift_end"].split(":"))
        overnight = (end_h, end_m) <= (start_h, start_m)

        expected_date = new_in.date()
        if overnight and (new_in.hour, new_in.minute) < (end_h, end_m):
            expected_date -= timedelta(days=1)

        if expected_date.isoformat() != date:
            raise HTTPException(
                422, "punch_in must belong to the attendance date"
            )

        if new_out is not None:
            elapsed = (new_out - new_in).total_seconds()
            if elapsed <= 0 or elapsed > 24 * 60 * 60:
                raise HTTPException(
                    422, "punch_out must be after punch_in and within 24 hours"
                )

    # Recalculate derived values from the final punch times.
    if new_in is None:
        late_minutes = 0
    else:
        late_minutes = compute_late_minutes(
            new_in, emp["shift_start"], emp["shift_end"]
        )

    if new_in is not None and new_out is not None:
        work_hours = compute_work_hours(new_in, new_out)
        overtime_minutes = compute_overtime(
            new_out, emp["shift_start"], emp["shift_end"], date
        )
        half_day = work_hours < 4.50
    else:
        work_hours = None
        overtime_minutes = 0
        half_day = False

    final_values = {
        "status": requested_status,
        "punch_in": new_in,
        "punch_out": new_out,
        "late_minutes": late_minutes,
        "work_hours": work_hours,
        "overtime_minutes": overtime_minutes,
        "half_day": half_day,
    }

    # Record only fields whose values actually changed.
    changes = {}
    for field, new_value in final_values.items():
        old_value = record.get(field)
        if field in {"punch_in", "punch_out"}:
            old_value = as_ist(old_value)
            if old_value != new_value:
                changes[field] = {
                    "from": to_epoch_millis(old_value),
                    "to": to_epoch_millis(new_value),
                }
        elif old_value != new_value:
            changes[field] = {"from": old_value, "to": new_value}

    if not changes:
        raise HTTPException(422, "The request does not change anything")

    # Append one audit entry. $push preserves earlier history entries.
    history_entry = {
        "at": datetime.now(timezone.utc).replace(microsecond=0),
        "by": body.regularized_by,
        "reason": body.reason,
        "changes": changes,
    }

    update_values = {
        field: value.astimezone(timezone.utc) if value is not None
        and field in {"punch_in", "punch_out"} else value
        for field, value in final_values.items()
    }

    # Prevent a concurrent correction from overwriting this correction.
    history_filter = (
        {"history": record["history"]}
        if "history" in record
        else {"history": {"$exists": False}}
    )

    updated = db.attendance_logs.find_one_and_update(
        {"_id": record["_id"], **history_filter},
        {
            "$set": update_values,
            "$push": {"history": history_entry},
        },
        return_document=ReturnDocument.AFTER,
    )

    if updated is None:
        raise HTTPException(
            409, "Attendance record changed concurrently; please retry"
        )

    updated.pop("_id", None)
    updated.setdefault("history", [])

    # Return all timestamps as epoch milliseconds.
    for field in ("punch_in", "punch_out"):
        updated[field] = to_epoch_millis(updated.get(field))

    for entry in updated["history"]:
        entry["at"] = to_epoch_millis(entry["at"])
        for field in ("punch_in", "punch_out"):
            if field in entry["changes"]:
                for side in ("from", "to"):
                    value = entry["changes"][field][side]
                    if isinstance(value, datetime):
                        entry["changes"][field][side] = to_epoch_millis(value)

    return updated


@app.get("/analytics/employees/{emp_code}/monthly")
def employee_monthly(emp_code: str, month: str):
    # 1. Validate the month format.
    try:
        month_start = datetime.strptime(month, "%Y-%m")
        if month_start.strftime("%Y-%m") != month:
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "month must use YYYY-MM format")

    # 2. Find the employee.
    emp = db.employees.find_one({"emp_code": emp_code})
    if emp is None:
        raise HTTPException(404, "Employee not found")

    # 3. Find the first and last dates of the requested month.
    year = month_start.year
    month_number = month_start.month

    if month_number == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month_number + 1, 1)

    first_day = month_start.strftime("%Y-%m-%d")
    last_day = (next_month - timedelta(days=1)).strftime("%Y-%m-%d")

    # 4. Count working days, starting from the joining date.
    joined_on = emp["joined_on"]
    start_date = max(first_day, joined_on)
    working_days = 0

    if start_date <= last_day:
        current = datetime.strptime(start_date, "%Y-%m-%d").date()
        end_date = datetime.strptime(last_day, "%Y-%m-%d").date()

        while current <= end_date:
            if current.weekday() < 5:
                working_days += 1
            current += timedelta(days=1)

    # 5. Calculate attendance statistics in MongoDB.
    pipeline = [
        {
            "$match": {
                "emp_code": emp_code,
                "date": {"$gte": first_day, "$lte": last_day},
            }
        },
        {
            "$addFields": {
                "_is_weekday": {
                    "$in": [
                        {
                            "$dayOfWeek": {
                                "$dateFromString": {"dateString": "$date"}
                            }
                        },
                        [2, 3, 4, 5, 6],
                    ]
                }
            }
        },
        {
            "$group": {
                "_id": None,
                "present_days": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$in": ["$status", ["PRESENT", "WFH", "ON_DUTY"]]},
                                    "$_is_weekday",
                                ]
                            },
                            {
                                "$cond": [
                                    {"$eq": [{"$ifNull": ["$half_day", False]}, True]},
                                    0.5,
                                    1,
                                ]
                            },
                            0,
                        ]
                    }
                },
                "leave_days": {
                    "$sum": {"$cond": [{"$eq": ["$status", "LEAVE"]}, 1, 0]}
                },
                "late_count": {
                    "$sum": {"$cond": [{"$gt": ["$late_minutes", 0]}, 1, 0]}
                },
                "total_late_minutes": {"$sum": "$late_minutes"},
                "total_overtime_minutes": {"$sum": "$overtime_minutes"},
            }
        },
    ]


    results = list(db.attendance_logs.aggregate(pipeline))

    # 6. If the employee has no attendance records this month,
    # return zero totals rather than an empty response.
    stats = results[0] if results else {
        "present_days": 0,
        "leave_days": 0,
        "late_count": 0,
        "total_late_minutes": 0,
        "total_overtime_minutes": 0,
    }

    present_days = stats["present_days"]

    # Attendance percentage is a rate: round half-up to 4 decimals.
    attendance_pct = None
    if working_days > 0:
        percentage = (
            Decimal(str(present_days)) / Decimal(working_days) * Decimal(100)
        )
        attendance_pct = float(
            percentage.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        )

    return {
        "emp_code": emp_code,
        "month": month,
        "working_days": working_days,
        "present_days": present_days,
        "leave_days": stats["leave_days"],
        "late_count": stats["late_count"],
        "total_late_minutes": stats["total_late_minutes"],
        "total_overtime_minutes": stats["total_overtime_minutes"],
        "attendance_pct": attendance_pct,
    }



@app.get("/analytics/departments/summary")
def department_summary(month: str, department: Optional[str] = None):
    # Validate YYYY-MM.
    try:
        month_start = datetime.strptime(month, "%Y-%m")
        if month_start.strftime("%Y-%m") != month:
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "month must use YYYY-MM format")

    year, month_number = month_start.year, month_start.month
    if month_number == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month_number + 1, 1)

    first_day = month_start.strftime("%Y-%m-%d")
    last_day = (next_month - timedelta(days=1)).strftime("%Y-%m-%d")

    employee_match = {"joined_on": {"$lte": last_day}}
    if department is not None:
        employee_match["department"] = department

    pipeline = [
        {"$match": employee_match},
        {
            "$lookup": {
                "from": "attendance_logs",
                "let": {"employee_code": "$emp_code"},
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {
                                "$and": [
                                    {"$eq": ["$emp_code", "$$employee_code"]},
                                    {"$gte": ["$date", first_day]},
                                    {"$lte": ["$date", last_day]},
                                ]
                            }
                        }
                    },
                    {
                        "$addFields": {
                            "_is_weekday": {
                                "$in": [
                                    {
                                        "$dayOfWeek": {
                                            "$dateFromString": {
                                                "dateString": "$date"
                                            }
                                        }
                                    },
                                    [2, 3, 4, 5, 6],
                                ]
                            }
                        }
                    },
                    {
                        "$group": {
                            "_id": None,
                            "present_days": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$and": [
                                                {
                                                    "$in": [
                                                        "$status",
                                                        ["PRESENT", "WFH", "ON_DUTY"],
                                                    ]
                                                },
                                                "$_is_weekday",
                                            ]
                                        },
                                        {
                                            "$cond": [
                                                {
                                                    "$eq": [
                                                        {"$ifNull": ["$half_day", False]},
                                                        True,
                                                    ]
                                                },
                                                0.5,
                                                1,
                                            ]
                                        },
                                        0,
                                    ]
                                }
                            },
                            "work_hours_sum": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$and": [
                                                {
                                                    "$in": [
                                                        "$status",
                                                        ["PRESENT", "WFH", "ON_DUTY"],
                                                    ]
                                                },
                                                {"$ne": ["$work_hours", None]},
                                            ]
                                        },
                                        "$work_hours",
                                        0,
                                    ]
                                }
                            },
                            "work_hours_count": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$and": [
                                                {
                                                    "$in": [
                                                        "$status",
                                                        ["PRESENT", "WFH", "ON_DUTY"],
                                                    ]
                                                },
                                                {"$ne": ["$work_hours", None]},
                                            ]
                                        },
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "late_count": {
                                "$sum": {
                                    "$cond": [
                                        {"$gt": [{"$ifNull": ["$late_minutes", 0]}, 0]},
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "total_late_minutes": {
                                "$sum": {
                                    "$cond": [
                                        {"$gt": [{"$ifNull": ["$late_minutes", 0]}, 0]},
                                        "$late_minutes",
                                        0,
                                    ]
                                }
                            },
                            "leave_count": {
                                "$sum": {"$cond": [{"$eq": ["$status", "LEAVE"]}, 1, 0]}
                            },
                            "on_duty_count": {
                                "$sum": {"$cond": [{"$eq": ["$status", "ON_DUTY"]}, 1, 0]}
                            },
                        }
                    },
                ],
                "as": "attendance_stats",
            }
        },
        {
            "$unwind": {
                "path": "$attendance_stats",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$group": {
                "_id": "$department",
                "headcount": {"$sum": 1},
                "present_days": {
                    "$sum": {"$ifNull": ["$attendance_stats.present_days", 0]}
                },
                "work_hours_sum": {
                    "$sum": {"$ifNull": ["$attendance_stats.work_hours_sum", 0]}
                },
                "work_hours_count": {
                    "$sum": {"$ifNull": ["$attendance_stats.work_hours_count", 0]}
                },
                "late_count": {
                    "$sum": {"$ifNull": ["$attendance_stats.late_count", 0]}
                },
                "total_late_minutes": {
                    "$sum": {"$ifNull": ["$attendance_stats.total_late_minutes", 0]}
                },
                "leave_count": {
                    "$sum": {"$ifNull": ["$attendance_stats.leave_count", 0]}
                },
                "on_duty_count": {
                    "$sum": {"$ifNull": ["$attendance_stats.on_duty_count", 0]}
                },
            }
        },
        {
            "$project": {
                "_id": 0,
                "department": "$_id",
                "headcount": 1,
                "present_days": 1,
                "avg_work_hours": {
                    "$cond": [
                        {"$gt": ["$work_hours_count", 0]},
                        {"$divide": ["$work_hours_sum", "$work_hours_count"]},
                        None,
                    ]
                },
                "late_count": 1,
                "total_late_minutes": 1,
                "leave_count": 1,
                "on_duty_count": 1,
            }
        },
        {"$sort": {"department": 1}},
    ]

    items = list(db.employees.aggregate(pipeline))

    # Apply the assignment's half-up rounding rule to returned averages.
    for item in items:
        item["present_days"] = float(
            Decimal(str(item["present_days"])).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )
        if item["avg_work_hours"] is not None:
            item["avg_work_hours"] = float(
                Decimal(str(item["avg_work_hours"])).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )

    return {"month": month, "items": items}



@app.get("/analytics/leaderboard/late")
def late_leaderboard(
    month: str,
    limit: int = 10,
    department: Optional[str] = None,
):
    # Validate month format.
    try:
        month_start = datetime.strptime(month, "%Y-%m")
        if month_start.strftime("%Y-%m") != month:
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "month must use YYYY-MM format")

    if limit < 1 or limit > 50:
        raise HTTPException(422, "limit must be between 1 and 50")

    year, month_number = month_start.year, month_start.month

    if month_number == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month_number + 1, 1)

    first_day = month_start.strftime("%Y-%m-%d")
    last_day = (next_month - timedelta(days=1)).strftime("%Y-%m-%d")

    pipeline = [
        {
            "$match": {
                "date": {"$gte": first_day, "$lte": last_day},
                "late_minutes": {"$gt": 0},
            }
        },
        {
            "$group": {
                "_id": "$emp_code",
                "late_count": {"$sum": 1},
                "total_late_minutes": {"$sum": "$late_minutes"},
            }
        },
        {
            "$lookup": {
                "from": "employees",
                "localField": "_id",
                "foreignField": "emp_code",
                "as": "employee",
            }
        },
        # Ignore attendance records without a matching employee.
        {"$unwind": "$employee"},
        {
            "$project": {
                "_id": 0,
                "emp_code": "$_id",
                "name": "$employee.name",
                "department": "$employee.department",
                "late_count": 1,
                "total_late_minutes": 1,
            }
        },
    ]

    # Apply department filtering before ranking.
    if department is not None:
        pipeline.append({"$match": {"department": department}})

    pipeline.extend([
        # Employees with equal total late minutes receive equal ranks.
        {"$sort": {"total_late_minutes": -1}},
        {
            "$setWindowFields": {
                "sortBy": {"total_late_minutes": -1},
                "output": {
                    "rank": {"$rank": {}}
                },
            }
        },
        # Keep every employee whose rank is within the requested limit.
        {"$match": {"rank": {"$lte": limit}}},
        # Make the returned order deterministic.
        {"$sort": {"total_late_minutes": -1, "emp_code": 1}},
    ])

    items = list(db.attendance_logs.aggregate(pipeline))

    return {
        "month": month,
        "items": items,
    }




@app.get("/analytics/departments/{department}/trend")
def department_trend(
    department: str,
    from_date: str = __import__("fastapi").Query(..., alias="from"),
    to: str = __import__("fastapi").Query(...),
):
    from datetime import date
    from decimal import Decimal, ROUND_HALF_UP

    # Validate the dates.
    try:
        start = date.fromisoformat(from_date)
        end = date.fromisoformat(to)
    except ValueError:
        raise HTTPException(422, "Dates must use YYYY-MM-DD format")

    if start.isoformat() != from_date or end.isoformat() != to:
        raise HTTPException(422, "Dates must use YYYY-MM-DD format")

    if end < start:
        raise HTTPException(422, "'to' must be on or after 'from'")

    if (end - start).days + 1 > 92:
        raise HTTPException(422, "Date range cannot exceed 92 days")

    if db.employees.count_documents({"department": department}) == 0:
        raise HTTPException(404, "Department not found")

    start_dt = datetime.combine(start, datetime.min.time())
    end_dt = datetime.combine(end, datetime.min.time())

    pipeline = [
        {
            "$match": {
                "department": department,
                "joined_on": {"$lte": to},
            }
        },
        {
            "$addFields": {
                "_joined_date": {
                    "$dateFromString": {"dateString": "$joined_on"}
                }
            }
        },
        {
            "$addFields": {
                "_effective_start": {
                    "$cond": [
                        {"$gt": ["$_joined_date", start_dt]},
                        "$_joined_date",
                        start_dt,
                    ]
                }
            }
        },
        {
            "$addFields": {
                "_day_offsets": {
                    "$range": [
                        0,
                        {
                            "$add": [
                                {
                                    "$dateDiff": {
                                        "startDate": "$_effective_start",
                                        "endDate": end_dt,
                                        "unit": "day",
                                    }
                                },
                                1,
                            ]
                        },
                    ]
                }
            }
        },
        {"$unwind": "$_day_offsets"},
        {
            "$addFields": {
                "_day": {
                    "$dateAdd": {
                        "startDate": "$_effective_start",
                        "unit": "day",
                        "amount": "$_day_offsets",
                    }
                }
            }
        },
        {
            "$lookup": {
                "from": "attendance_logs",
                "let": {
                    "code": "$emp_code",
                    "day_str": {
                        "$dateToString": {
                            "format": "%Y-%m-%d",
                            "date": "$_day",
                        }
                    },
                },
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {
                                "$and": [
                                    {"$eq": ["$emp_code", "$$code"]},
                                    {"$eq": ["$date", "$$day_str"]},
                                ]
                            }
                        }
                    }
                ],
                "as": "_logs",
            }
        },
        {
            "$unwind": {
                "path": "$_logs",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$group": {
                "_id": "$_day",
                "headcount": {"$sum": 1},
                "present_count": {
                    "$sum": {
                        "$cond": [
                            {
                                "$in": [
                                    "$_logs.status",
                                    ["PRESENT", "WFH", "ON_DUTY"],
                                ]
                            },
                            {
                                "$cond": [
                                    {
                                        "$eq": [
                                            {
                                                "$ifNull": [
                                                    "$_logs.half_day",
                                                    False,
                                                ]
                                            },
                                            True,
                                        ]
                                    },
                                    0.5,
                                    1,
                                ]
                            },
                            0,
                        ]
                    }
                },
                "late_count": {
                    "$sum": {
                        "$cond": [
                            {"$gt": ["$_logs.late_minutes", 0]},
                            1,
                            0,
                        ]
                    }
                },
            }
        },
        {
            "$set": {
                "is_working_day": {
                    "$in": [{"$dayOfWeek": "$_id"}, [2, 3, 4, 5, 6]]
                }
            }
        },
        {
            "$set": {
                "attendance_rate": {
                    "$cond": [
                        {
                            "$and": [
                                "$is_working_day",
                                {"$gt": ["$headcount", 0]},
                            ]
                        },
                        {
                            "$round": [
                                {"$divide": ["$present_count", "$headcount"]},
                                4,
                            ]
                        },
                        None,
                    ]
                }
            }
        },
        {
            "$setWindowFields": {
                "sortBy": {"_id": 1},
                "output": {
                    "moving_avg_7d": {
                        "$avg": "$attendance_rate",
                        "window": {"documents": [-6, 0]},
                    }
                },
            }
        },
        {
            "$project": {
                "_id": 0,
                "date": {
                    "$dateToString": {
                        "format": "%Y-%m-%d",
                        "date": "$_id",
                    }
                },
                "is_working_day": 1,
                "headcount": 1,
                "present_count": 1,
                "late_count": 1,
                "attendance_rate": 1,
                "moving_avg_7d": {"$round": ["$moving_avg_7d", 4]},
            }
        },
        {"$sort": {"date": 1}},
    ]

    items = list(db.employees.aggregate(pipeline))

    # Apply half-up rounding to the returned rate fields.
    for item in items:
        for field in ("attendance_rate", "moving_avg_7d"):
            value = item.get(field)
            if value is not None:
                item[field] = float(
                    Decimal(str(value)).quantize(
                        Decimal("0.0001"),
                        rounding=ROUND_HALF_UP,
                    )
                )

    return {"department": department, "items": items}


    
@app.get("/admin/explain/{endpoint}")
def explain_endpoint(endpoint: str):
    # Accept only the endpoint names specified in the assignment.
    allowed = {
        "attendance_list",
        "employee_monthly",
        "department_summary",
        "late_leaderboard",
        "department_trend",
    }

    if endpoint not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"endpoint must be one of: {', '.join(sorted(allowed))}",
        )

    # Use October 2026 as the representative test period.
    first_day = "2026-10-01"
    last_day = "2026-10-31"

    if endpoint == "attendance_list":
        command = {
            "find": "attendance_logs",
            "filter": {},
            "sort": {"date": -1},
            "skip": 0,
            "limit": 20,
        }
        collection = "attendance_logs"

    elif endpoint == "employee_monthly":
        command = {
            "aggregate": "attendance_logs",
            "pipeline": [
                {
                    "$match": {
                        "emp_code": "EMP001",
                        "date": {"$gte": first_day, "$lte": last_day},
                    }
                },
                {"$group": {"_id": "$emp_code", "count": {"$sum": 1}}},
            ],
            "cursor": {},
        }
        collection = "attendance_logs"

    elif endpoint == "department_summary":
        command = {
            "aggregate": "employees",
            "pipeline": [
                {"$match": {"joined_on": {"$lte": last_day}}},
                {
                    "$lookup": {
                        "from": "attendance_logs",
                        "localField": "emp_code",
                        "foreignField": "emp_code",
                        "as": "attendance",
                    }
                },
                {"$sort": {"department": 1}},
            ],
            "cursor": {},
        }
        collection = "employees"

    elif endpoint == "late_leaderboard":
        command = {
            "aggregate": "attendance_logs",
            "pipeline": [
                {
                    "$match": {
                        "date": {"$gte": first_day, "$lte": last_day},
                        "late_minutes": {"$gt": 0},
                    }
                },
                {
                    "$group": {
                        "_id": "$emp_code",
                        "total_late_minutes": {"$sum": "$late_minutes"},
                    }
                },
                {"$sort": {"total_late_minutes": -1}},
                {"$limit": 10},
            ],
            "cursor": {},
        }
        collection = "attendance_logs"

    else:  # department_trend
        command = {
            "aggregate": "employees",
            "pipeline": [
                {
                    "$match": {
                        "department": "Engineering",
                        "joined_on": {"$lte": last_day},
                    }
                },
                {
                    "$lookup": {
                        "from": "attendance_logs",
                        "localField": "emp_code",
                        "foreignField": "emp_code",
                        "as": "attendance",
                    }
                },
            ],
            "cursor": {},
        }
        collection = "employees"

    try:
        result = db.command(
            {
                "explain": command,
                "verbosity": "executionStats",
            }
        )
        from bson.json_util import dumps
        return json.loads(dumps(result))
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not explain query: {str(exc)}",
        )





# --------------------------------------------------------------------------- #
# TODO - the rest of the contract (see openapi.yaml):
#   GET   /analytics/employees/{emp_code}/monthly
#   GET   /analytics/departments/summary
#   GET   /analytics/leaderboard/late
#   GET   /analytics/departments/{department}/trend
#   GET   /admin/explain/{endpoint}
# --------------------------------------------------------------------------- #
