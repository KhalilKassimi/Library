# Kassimi Library Service

## Overview
Kassimi Library Service is a web application that allows users to manage and search for books in a library.

## Features
- User Registration and Authentication
- Book Search
- Add New Books (for authenticated users)
- Responsive Design

## Prerequisites
- Python 3.8+
- pip (Python Package Manager)

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/kassimi-library.git
cd kassimi-library
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Initialize the database:
```bash
flask db upgrade
```

5. Run the application:
```bash
flask run
```

## Technologies Used
- Flask
- SQLAlchemy
- Flask-Login
- Bootstrap 5

## Contributing
Please read CONTRIBUTING.md for details on our code of conduct and the process for submitting pull requests.

## License
This project is licensed under the MIT License - see the LICENSE.md file for details.
