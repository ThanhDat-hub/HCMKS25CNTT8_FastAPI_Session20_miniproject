from datetime import datetime, timezone

from fastapi import FastAPI, Depends, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, joinedload

import models
from database import Base, engine, get_db
from schemas import StudentCreate, StudentUpdate


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Student Management API"
)


def response_data(
    status_code,
    message,
    data,
    path,
    error=None
):
    return {
        "statusCode": status_code,
        "message": message,
        "data": data,
        "error": error,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "path": path
    }


@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request,
    exc: RequestValidationError
):
    return JSONResponse(
        status_code=422,
        content=response_data(
            422,
            "Dữ liệu không hợp lệ",
            None,
            request.url.path,
            exc.errors()
        )
    )


@app.exception_handler(Exception)
async def global_error(
    request: Request,
    exc: Exception
):
    return JSONResponse(
        status_code=500,
        content=response_data(
            500,
            "Có lỗi xảy ra",
            None,
            request.url.path,
            str(exc)
        )
    )


@app.get("/students")
def get_students(
    request: Request,
    search: str | None = Query(default=None),
    class_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db)
):
    query = db.query(
        models.Student
    ).options(
        joinedload(models.Student.classroom)
    )

    if search:
        keyword = f"%{search}%"

        query = query.filter(
            (models.Student.student_code.like(keyword))
            |
            (models.Student.full_name.like(keyword))
            |
            (models.Student.email.like(keyword))
        )

    if class_id:
        query = query.filter(
            models.Student.class_id == class_id
        )

    students = query.all()

    return response_data(
        200,
        "Lấy danh sách sinh viên thành công",
        students,
        request.url.path
    )


@app.get("/students/{student_id}")
def get_student(
    student_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    student = (
        db.query(models.Student)
        .options(
            joinedload(models.Student.classroom)
        )
        .filter(
            models.Student.id == student_id
        )
        .first()
    )

    if not student:
        return JSONResponse(
            status_code=404,
            content=response_data(
                404,
                "Không tìm thấy sinh viên",
                None,
                request.url.path,
                "Student not found"
            )
        )

    return response_data(
        200,
        "Lấy thông tin sinh viên thành công",
        student,
        request.url.path
    )


@app.post("/students", status_code=201)
def create_student(
    student: StudentCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    classroom = (
        db.query(models.Classroom)
        .filter(
            models.Classroom.id == student.class_id
        )
        .first()
    )

    if not classroom:
        return JSONResponse(
            status_code=404,
            content=response_data(
                404,
                "Lớp học không tồn tại",
                None,
                request.url.path,
                "Classroom not found"
            )
        )

    if classroom.status != "active":
        return JSONResponse(
            status_code=400,
            content=response_data(
                400,
                "Lớp học không hoạt động",
                None,
                request.url.path,
                "Classroom is inactive"
            )
        )

    student_count = (
        db.query(models.Student)
        .filter(
            models.Student.class_id == student.class_id
        )
        .count()
    )

    if student_count >= classroom.max_students:
        return JSONResponse(
            status_code=400,
            content=response_data(
                400,
                "Lớp học đã đủ số lượng sinh viên",
                None,
                request.url.path,
                "Classroom is full"
            )
        )

    code_exists = (
        db.query(models.Student)
        .filter(
            models.Student.student_code
            == student.student_code
        )
        .first()
    )

    if code_exists:
        return JSONResponse(
            status_code=400,
            content=response_data(
                400,
                "Mã sinh viên đã tồn tại",
                None,
                request.url.path,
                "Student code already exists"
            )
        )

    email_exists = (
        db.query(models.Student)
        .filter(
            models.Student.email
            == student.email
        )
        .first()
    )

    if email_exists:
        return JSONResponse(
            status_code=400,
            content=response_data(
                400,
                "Email đã tồn tại",
                None,
                request.url.path,
                "Email already exists"
            )
        )

    new_student = models.Student(
        student_code=student.student_code,
        full_name=student.full_name,
        email=student.email,
        age=student.age,
        gender=student.gender,
        class_id=student.class_id
    )

    db.add(new_student)
    db.commit()
    db.refresh(new_student)

    new_student = (
        db.query(models.Student)
        .options(
            joinedload(models.Student.classroom)
        )
        .filter(
            models.Student.id == new_student.id
        )
        .first()
    )

    return response_data(
        201,
        "Thêm sinh viên thành công",
        new_student,
        request.url.path
    )


@app.put("/students/{student_id}")
def update_student(
    student_id: int,
    student: StudentUpdate,
    request: Request,
    db: Session = Depends(get_db)
):
    old_student = (
        db.query(models.Student)
        .filter(
            models.Student.id == student_id
        )
        .first()
    )

    if not old_student:
        return JSONResponse(
            status_code=404,
            content=response_data(
                404,
                "Không tìm thấy sinh viên",
                None,
                request.url.path,
                "Student not found"
            )
        )

    data = student.model_dump(
        exclude_unset=True
    )

    if "student_code" in data:
        code_exists = (
            db.query(models.Student)
            .filter(
                models.Student.student_code
                == data["student_code"],
                models.Student.id != student_id
            )
            .first()
        )

        if code_exists:
            return JSONResponse(
                status_code=400,
                content=response_data(
                    400,
                    "Mã sinh viên đã tồn tại",
                    None,
                    request.url.path,
                    "Student code already exists"
                )
            )

    if "email" in data:
        email_exists = (
            db.query(models.Student)
            .filter(
                models.Student.email
                == data["email"],
                models.Student.id != student_id
            )
            .first()
        )

        if email_exists:
            return JSONResponse(
                status_code=400,
                content=response_data(
                    400,
                    "Email đã tồn tại",
                    None,
                    request.url.path,
                    "Email already exists"
                )
            )

    if "class_id" in data:
        new_class_id = data["class_id"]

        if new_class_id != old_student.class_id:
            new_class = (
                db.query(models.Classroom)
                .filter(
                    models.Classroom.id == new_class_id
                )
                .first()
            )

            if not new_class:
                return JSONResponse(
                    status_code=404,
                    content=response_data(
                        404,
                        "Lớp học mới không tồn tại",
                        None,
                        request.url.path,
                        "Classroom not found"
                    )
                )

            if new_class.status != "active":
                return JSONResponse(
                    status_code=400,
                    content=response_data(
                        400,
                        "Lớp học mới không hoạt động",
                        None,
                        request.url.path,
                        "Classroom is inactive"
                    )
                )

            student_count = (
                db.query(models.Student)
                .filter(
                    models.Student.class_id
                    == new_class_id,
                    models.Student.id
                    != student_id
                )
                .count()
            )

            if student_count >= new_class.max_students:
                return JSONResponse(
                    status_code=400,
                    content=response_data(
                        400,
                        "Lớp học mới đã đủ số lượng",
                        None,
                        request.url.path,
                        "Classroom is full"
                    )
                )

    for key, value in data.items():
        setattr(
            old_student,
            key,
            value
        )

    db.commit()
    db.refresh(old_student)

    old_student = (
        db.query(models.Student)
        .options(
            joinedload(models.Student.classroom)
        )
        .filter(
            models.Student.id == student_id
        )
        .first()
    )

    return response_data(
        200,
        "Cập nhật sinh viên thành công",
        old_student,
        request.url.path
    )


@app.get("/")
def home():
    return {
        "message": "Student Management API is running"
    }