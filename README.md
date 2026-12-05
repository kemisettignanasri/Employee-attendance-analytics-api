# Employee Attendance & Analytics API

A backend application developed using **Python, FastAPI, and MongoDB** to manage employee information and attendance records through RESTful APIs.

## 1. Project Overview

The Employee Attendance & Analytics API is a backend application designed to simplify employee and attendance management.

The application provides REST APIs to create and retrieve employee records, record employee punch-in activities, and retrieve attendance information using different filters.

It uses FastAPI for API development and MongoDB Atlas for storing employee and attendance data.

## 2. Project Objectives

- Develop RESTful APIs using Python and FastAPI.
- Manage employee information through API endpoints.
- Store employee and attendance records in MongoDB.
- Implement employee attendance punch-in functionality.
- Retrieve attendance records using different filtering options.
- Implement pagination for efficient data retrieval.
- Validate API inputs and handle invalid requests.

## 3. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| FastAPI | REST API development |
| MongoDB Atlas | Cloud database |
| PyMongo | MongoDB connectivity |
| Pydantic | Data validation |
| Uvicorn | Running the FastAPI application |
| Swagger UI | API documentation and testing |
| Git & GitHub | Version control |

## 4. Implemented Features

### Employee Management
- Create employee records through REST APIs.
- Retrieve employee information.
- Store employee details such as employee code, name, department, joining date, and shift timings.
- Validate employee information.

### Attendance Punch-In
- Record employee punch-in timestamps.
- Associate attendance records with employee codes.
- Store attendance dates and punch-in information.
- Calculate late-arrival minutes based on employee shift timings.
- Prevent duplicate attendance entries using database constraints.

### Attendance Retrieval
- Retrieve attendance records from MongoDB.
- Filter records using employee codes.
- Filter attendance records using date ranges.
- Filter records based on attendance status.
- Sort attendance records by date.

### Pagination
- Retrieve attendance records page by page.
- Support customizable page sizes.
- Validate page numbers and page-size limits.
- Return total matching records along with pagination details.

### Input Validation
- Validate API request parameters.
- Handle invalid pagination values.
- Return appropriate HTTP error responses for invalid requests.

### Database Integration
- Connected the application to MongoDB Atlas.
- Created employee and attendance collections.
- Implemented database indexes to maintain data consistency and improve query performance.
- Used a unique employee code and a compound unique index on employee code and attendance date.

## 5. Implemented API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check application health |
| POST | `/employees` | Create a new employee |
| GET | `/employees` | Retrieve employee records |
| POST | `/attendance/punch-in` | Record employee punch-in |
| GET | `/attendance` | Retrieve and filter attendance records |

## 6. Database Design

The application uses **MongoDB Atlas** as its cloud database.

**Database Name:** `attendance_db`

Two primary collections are used.

### Employees Collection

Stores employee-related information.

| Field | Description |
|---|---|
| `emp_code` | Unique employee identification code |
| `name` | Employee name |
| `department` | Employee department |
| `joined_on` | Employee joining date |
| `shift_start` | Employee shift starting time |
| `shift_end` | Employee shift ending time |

### Attendance Logs Collection

Stores daily employee attendance information.

| Field | Description |
|---|---|
| `emp_code` | Employee identification code |
| `date` | Attendance date |
| `status` | Attendance status |
| `punch_in` | Employee punch-in timestamp |
| `punch_out` | Employee punch-out timestamp |
| `work_hours` | Total working hours |
| `late_minutes` | Late-arrival duration |
| `overtime_minutes` | Overtime duration |
| `half_day` | Half-day indicator |
| `history` | Attendance modification history |

## 7. Project Structure

```text
candidate_kit/
│
├── app/
│   ├── __init__.py
│   └── main.py
│
├── sample_data/
│   ├── attendance_logs.json
│   └── employees.json
│
├── .env
├── .gitignore
├── DATA_MODEL.md
├── DECISIONS.md
├── README.md
├── REVIEW.md
├── openapi.yaml
├── requirements.txt
└── sample_seed.py
```

## 8. Installation and Setup

### Prerequisites

- Python 3.11 or later
- MongoDB Atlas account
- Git
- Visual Studio Code or another Python IDE

### Step 1: Clone the Repository

```bash
git clone https://github.com/kemisettignanasri/Employee-attendance-analytics-api.git
```

### Step 2: Navigate to the Project Directory

```bash
cd Employee-attendance-analytics-api
```

### Step 3: Create a Virtual Environment

```bash
python -m venv .venv
```

Activate the virtual environment.

For Windows:

```powershell
.venv\Scripts\Activate.ps1
```

For macOS/Linux:

```bash
source .venv/bin/activate
```

### Step 4: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Configure Environment Variables

Create a `.env` file in the project root directory.

Add the following configuration:

```env
MONGO_URI=your_mongodb_connection_string
MONGO_DB=attendance_db
```

Replace the connection string with your own MongoDB Atlas connection string.

**Note:** Never upload database credentials or the `.env` file to GitHub.

### Step 6: Run the Application

```bash
python -m uvicorn app.main:app --reload --port 8000
```

The application will be available at:

```text
http://127.0.0.1:8000
```

## 9. API Documentation and Testing

FastAPI provides interactive API documentation through Swagger UI.

After starting the application, open:

**Swagger UI:**

http://127.0.0.1:8000/docs

**OpenAPI Specification:**

http://127.0.0.1:8000/openapi.json

Using Swagger UI, you can:

- View available API endpoints.
- Understand request and response structures.
- Provide input parameters.
- Execute API requests.
- Inspect API responses and HTTP status codes.
- Test input validation and error responses.

The implemented endpoints have been tested using Swagger UI, and database operations have been verified through MongoDB Atlas.

## 10. Future Enhancements

The following features are planned for subsequent development:

- Implement employee punch-out functionality.
- Calculate final working hours, overtime, and half-day status during punch-out.
- Implement attendance regularization with modification history.
- Develop monthly attendance analytics for individual employees.
- Generate department-wise attendance summaries.
- Implement a late-arrival leaderboard.
- Develop department-wise attendance trend analysis.
- Implement database query explanation and inspection through the admin API.
- Add automated unit and integration testing.
- Improve API documentation and error handling.
- Implement authentication and role-based access control.
- Develop a frontend dashboard for attendance visualization.

## 11. Learning Outcomes

Through this project, I have gained practical experience in:

- Developing RESTful APIs using FastAPI.
- Connecting Python applications with MongoDB Atlas.
- Performing database CRUD operations.
- Designing MongoDB collections and indexes.
- Validating API requests using Pydantic.
- Implementing filtering and pagination.
- Working with timestamps and attendance-related calculations.
- Testing APIs using Swagger UI.
- Managing source code using Git and GitHub.

## 12. Author

**Kemisetti Gnana Sri**

GitHub: [kemisettignanasri](https://github.com/kemisettignanasri)

Project Repository: [Employee Attendance & Analytics API](https://github.com/kemisettignanasri/Employee-attendance-analytics-api)

---

**Project Status:** Under Development

This project is being developed to provide employee attendance management and analytics capabilities using Python, FastAPI, and MongoDB.