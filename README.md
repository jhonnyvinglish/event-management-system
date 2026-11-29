# KLS VDIT Event Management System
### Intelligent Campus Platform Powered by Neural Networks & Deep Learning
**Department of Computer Science and Engineering (AI & ML)**  
**Karnatak Law Society's Vishwanathrao Deshpande Institute of Technology (KLS VDIT), Haliyal**  
*Affiliated to Visvesvaraya Technological University (VTU), Belagavi – 590 018*  
*Scheme: 2022*

---

## 1. System Overview & Core Capabilities

A modern, full-stack campus **Event Management System** built to digitalize college events, workshops, hackathons, and symposiums. The system incorporates custom **Deep Neural Networks (NLP & Regression)**, **Machine Learning**, **Cryptographic QR Code Passes**, **Camera-based Check-In Scanner**, and **Executive Data Visualizations**.

### Core Functional Modules:
1. **Digital Registration & Notification Dispatcher**: Enables rapid student registration with multi-channel alerts and event schedule broadcasts.
2. **Cryptographic QR Code Pass Generation**: Generates unique, secure digital passes with QR codes for registered participants.
3. **Camera-Based Attendance Check-In Terminal**: Real-time door check-in scanner verifying QR codes and tracking venue attendance.
4. **Deep Neural Network Feedback Classifier (NLP)**: Multi-layer perceptron analyzing participant reviews in real time with aspect scoring.
5. **AI Turnout & Resource Allocation Predictor**: Deep neural regressor forecasting actual student turnout, hall capacity utilization, and catering needs.
6. **Executive Data Visualizations & Usability Tracking**: Dynamic analytics charts and standardized System Usability Scale (SUS) assessment.

---

## 2. Artificial Intelligence, Neural Networks & Deep Learning

The application features dedicated custom neural network models engineered within the **Department of CSE (AI & ML)**:

### Model 1: Deep Neural Network for NLP Feedback Sentiment Analysis
- **Architecture**: 3-Layer Multi-Layer Perceptron (MLP)
  $$\text{Input } (300) \xrightarrow{\text{Dense}} \text{Hidden } 1\,(96, \text{ReLU}) \xrightarrow{\text{Dense}} \text{Hidden } 2\,(48, \text{ReLU}) \xrightarrow{\text{Dense}} \text{Output } (3, \text{Softmax})$$
- **Feature Pipeline**: TF-IDF tokenization with unigram + bigram n-grams, sublinear term-frequency scaling, and L2 normalization.
- **Optimizer**: Adam ($\beta_1=0.9, \beta_2=0.999$) with categorical cross-entropy loss.
- **Live Capability**: Real-time keystroke debouncing in the web UI dynamically evaluates student feedback as they type, displaying sentiment polarity (0.0 to 1.0) and aspect classification (Speaker, Venue, Organization, Content).

### Model 2: Deep Neural Regressor for Attendance & Turnout Prediction
- **Architecture**: Deep Neural Regressor
  $$\text{Input } (24) \xrightarrow{\text{Dense}} 48\,(\text{ReLU}) \xrightarrow{\text{Dense}} 24\,(\text{ReLU}) \xrightarrow{\text{Dense}} 1\,(\text{Linear})$$
- **Features**: Event category, venue capacity, registrations, duration (hours), registration fee, day of week, weekend indicator, speaker tier.
- **Trained on**: 1,500 historical campus records with an average test error margin of 5.39%.

### Model 3: Neural Collaborative Event Recommender
- **Input Matcher**: Computes personalized student-event affinity vectors based on branch, year, interest tags (Python, Deep Learning, Robotics, Cloud, etc.) and event characteristics to deliver a "Recommended for You" feed.

---

## 3. Directory Layout

```
c:\Users\vedan\event-management-system\
├── dataset\
│   ├── events_dataset.csv                  # 18 college events (workshops, hackathons, fests)
│   ├── student_feedback_dataset.csv        # 1,200 labeled student feedback reviews
│   ├── attendance_prediction_dataset.csv   # 1,500 historical records for turnout regression
│   └── students_dataset.csv                # 204 student profiles from KLS VDIT
├── ml\
│   ├── generate_datasets.py                # Synthetic dataset generation pipeline
│   ├── neural_net.py                       # Vectorized NumPy Deep Neural Network & Regressor
│   ├── train_models_numpy.py               # Model training script
│   └── saved_models\                       # Serialized weights, TF-IDF vocab, and metadata
├── backend\
│   ├── app.py                             # FastAPI REST application
│   ├── database.py                        # SQLite schema & automatic seeding
│   ├── ai_service.py                      # Real-time neural network inference engine
│   ├── qr_service.py                      # Digital QR ticket generator & attendance check-in
│   └── notification_service.py            # Automated notification dispatcher
├── static\
│   ├── css\style.css                      # Tailwind styling & digital pass card styles
│   ├── js\app.js                          # Client SPA controller (Charts, QR scanner, Live NLP)
│   └── index.html                         # Modern Single Page Application
├── main.py                                # Web server runner (FastAPI / Uvicorn)
├── run.bat                                # 1-click Windows start script
├── run.ps1                                # PowerShell launch script
└── requirements.txt                       # Project dependencies
```

---

## 4. User Authentication & Access Roles

The platform provides a real-time authentication system allowing users to sign up and sign in dynamically:

### Account Creation (Sign Up):
- **Fields**: Full Name, College USN / ID, Email Address, Password, Department (AI & ML, CSE, ECE, MECH, CIVIL), Year of Study (1st to 4th Year), Role (`student` or `admin`), and Interest Tags.
- **Neural Personalization**: When students sign up with their interest tags, the neural collaborative recommender dynamically ranks upcoming events based on their profile.

### Authentication & Sessions (Sign In):
- **Sign In**: Login with USN or Email and Password. Secure session token is generated and stored locally in `localStorage`.
- **Quick Demo Helpers**:
  - **Demo Student**: USN: `2VD24CI059` | Password: `pass123`
  - **Demo Admin**: USN: `ADMIN01` | Password: `admin123`
- **Role-Gated Features**:
  - **Student**: Personalized AI event feed, 1-click registration, digital QR ticket pass viewing/printing, attendance notification, and real-time neural feedback submission.
  - **Administrator / Coordinator**: Create new events, real-time camera door check-in scanner, campus-wide broadcast alerts, turnout forecasting simulator, and executive visualizations.

---

## 5. How to Run the Application

### Step 1: Install Dependencies
Open PowerShell or Command Prompt in the project directory:
```powershell
pip install -r requirements.txt
```

### Step 2: (Optional) Re-train the Neural Networks
```powershell
python ml/train_models_numpy.py
```

### Step 3: Start the Web Application
```powershell
python main.py
```
Or simply double-click `run.bat`!

### Step 4: Open in Your Browser
- Application URL: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- Interactive API Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

