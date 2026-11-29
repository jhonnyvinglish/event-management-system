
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


