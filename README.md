# 🌙 NIGHT WATCH
### Banking Fraud Detection and Risk Management API

**Team:** Fourbit Warriors  
**Language:** Python  
**Framework:** FastAPI  

## About the Project

NIGHT WATCH is a banking fraud detection system designed to identify suspicious transactions and make appropriate decisions.

It analyzes banking events, transaction history, and predefined rules to determine whether a transaction should be:

- **APPROVE** – Allow the transaction.
- **HOLD** – Hold the transaction for further review.
- **DECLINE** – Reject the transaction.

## Key Features

- Rule-based fraud detection.
- Historical transaction analysis.
- Event sequence management.
- Duplicate transaction handling.
- Account balance management.
- Account freezing and hold management.
- API-based transaction decisions.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check API status |
| POST | `/decide` | Process banking events and return decisions |

## Technologies

- Python
- FastAPI
- Uvicorn
- Pytest
- Git and GitHub
- Render (deployment target)

## Installation

```bash
git clone https://github.com/MehediHossain2021/Fourbit_Warrioirs.git
cd Fourbit_Warrioirs

python -m venv venv
source venv/Scripts/activate

pip install -r requirements.txt
```

## Run the Application

```bash
uvicorn main:app --reload
```

Open API documentation:

`http://127.0.0.1:8000/docs`

## Team Members' Responsibilities

- **Member 1:** Team Leadership and Project Management
- **Member 2:** Rule Engine
- **Member 3:** Event Processing and Bank Logic
- **Member 4:** API Integration and Deployment

---

**NIGHT WATCH – Making Every Transaction Count.**