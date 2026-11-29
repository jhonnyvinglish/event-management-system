"""
Dataset Generation Script for KLS VDIT Event Management System
Generates comprehensive synthetic datasets for:
1. Campus Events (historical and upcoming)
2. Student Feedback with Sentiment & Aspects
3. Attendance & Turnout Prediction (ML training data)
4. Student Profiles with Interest Tags
"""

import os
import csv
import random
from datetime import datetime, timedelta

random.seed(42)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
os.makedirs(DATASET_DIR, exist_ok=True)

DEPARTMENTS = ["AI & ML", "CSE", "ECE", "MECH", "CIVIL", "All"]
EVENT_CATEGORIES = ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"]
VENUES = [
    {"name": "Main Auditorium", "capacity": 500},
    {"name": "Sir MV Seminar Hall", "capacity": 180},
    {"name": "AI & ML High Performance Lab", "capacity": 70},
    {"name": "Central Computing Center", "capacity": 120},
    {"name": "Electronics Innovation Lab", "capacity": 60},
    {"name": "Campus Amphitheatre", "capacity": 350},
    {"name": "Sports Complex Ground", "capacity": 600}
]
SPEAKER_TIERS = ["Industry Expert (MNC)", "Startup Founder", "Academic Professor (IIT/NIT/VTU)", "Alumni Mentor", "Student Tech Lead"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

STUDENT_NAMES = [
    "Aarav Sharma", "Aditya Patil", "Sneha Deshpande", "Praveen Naik",
    "Pooja Joshi", "Abhishek Hegde", "Ananya Bhat", "Karthik Rao",
    "Deepa Hiremath", "Sohan Rao", "Neha Goudar", "Darshan Patil",
    "Varun Bellary", "Megha Shastry", "Nikhil Kamat", "Priyanka Naik",
    "Vinay Angadi", "Ritu Nayak", "Chetan Biradar", "Aishwarya Mane",
    "Ganesh Hukkeri", "Keerthi Pujar", "Manoj Shiraguppi", "Rashmi Hubballi",
    "Sachin Belagavi", "Kavya Dharwad", "Sunil Hosmani", "Preeti Kittur"
]

ALL_TAGS = [
    "Python", "Deep Learning", "Neural Networks", "FastAPI", "Web Dev",
    "Robotics", "IoT", "Cybersecurity", "Cloud AWS", "Data Science",
    "Dance", "Music", "Drama", "Photography", "Cricket", "Badminton",
    "Competitive Coding", "UI/UX Design", "Generative AI", "Blockchain"
]

def generate_students():
    students_file = os.path.join(DATASET_DIR, "students_dataset.csv")
    students = []
    
    sample_students = [
        ("2VD24CI059", "Student User A", "AI & ML", 3, ["Deep Learning", "Neural Networks", "Python", "Web Dev"]),
        ("2VD24CI012", "Student User B", "AI & ML", 3, ["Data Science", "Python", "Cloud AWS", "Competitive Coding"]),
        ("2VD24CI043", "Student User C", "CSE", 3, ["UI/UX Design", "Generative AI", "Web Dev", "Robotics"]),
        ("2VD24CI052", "Student User D", "ECE", 3, ["Cybersecurity", "IoT", "Python", "Data Science"])
    ]
    
    for usn, name, dept, year, tags in sample_students:
        email = f"{usn.lower()}@klsvdit.edu.in"
        students.append({
            "usn": usn,
            "name": name,
            "email": email,
            "department": dept,
            "year": year,
            "interests": ";".join(tags),
            "events_attended_count": random.randint(4, 12)
        })
        
    for i in range(1, 201):
        dept = random.choice(["AI & ML", "CSE", "ECE", "MECH", "CIVIL"])
        prefix = "CI" if dept == "AI & ML" else "CS" if dept == "CSE" else "EC" if dept == "ECE" else "ME" if dept == "MECH" else "CV"
        year = random.randint(1, 4)
        num = str(i).zfill(3)
        usn = f"2VD2{5-year}{prefix}{num}"
        name = random.choice(STUDENT_NAMES) + f" {chr(65 + (i % 26))}"
        email = f"{usn.lower()}@klsvdit.edu.in"
        k_tags = random.sample(ALL_TAGS, k=random.randint(2, 5))
        students.append({
            "usn": usn,
            "name": name,
            "email": email,
            "department": dept,
            "year": year,
            "interests": ";".join(k_tags),
            "events_attended_count": random.randint(0, 10)
        })
        
    with open(students_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=students[0].keys())
        writer.writeheader()
        writer.writerows(students)
    print(f"[OK] Generated {len(students)} student profiles in {students_file}")
    return students

EVENT_TITLES = [
    ("Neural Networks & Deep Learning with PyTorch", "Technical Workshop", "AI & ML", ["Neural Networks", "Deep Learning", "Python"]),
    ("DevQuest 36-Hour Hackathon 2026", "Hackathon", "All", ["Competitive Coding", "Web Dev", "Cloud AWS"]),
    ("National Conference on Applied AI & Robotics", "Seminar / Guest Lecture", "AI & ML", ["Generative AI", "Robotics", "IoT"]),
    ("CyberShield: Ethical Hacking & Security Bootcamp", "Technical Workshop", "CSE", ["Cybersecurity", "Python", "Cloud AWS"]),
    ("VTU Tarang Cultural Fest - Battle of Bands", "Cultural Fest", "All", ["Music", "Dance", "Photography"]),
    ("CodeSprint: Algorithmic Problem Solving", "Coding Contest", "All", ["Competitive Coding", "Python"]),
    ("IoT & Embedded Intelligence with ESP32", "Technical Workshop", "ECE", ["IoT", "Robotics", "Python"]),
    ("Modern Fullstack Web Development (React + FastAPI)", "Technical Workshop", "CSE", ["Web Dev", "UI/UX Design", "Python"]),
    ("Annual Inter-Branch Cricket Championship", "Sports Meet", "All", ["Cricket"]),
    ("Generative AI & LLM Applications Masterclass", "Seminar / Guest Lecture", "AI & ML", ["Generative AI", "Deep Learning", "Python"]),
    ("Smart Mobility & Electric Vehicle Technologies", "Seminar / Guest Lecture", "MECH", ["Robotics", "IoT"]),
    ("Sustainable Smart Infrastructure Summit", "Seminar / Guest Lecture", "CIVIL", ["IoT", "Data Science"]),
    ("Badminton Doubles Inter-Collegiate Clash", "Sports Meet", "All", ["Badminton"]),
    ("KLS VDIT Innovation & Project Expo 2026", "Hackathon", "All", ["Generative AI", "Web Dev", "Robotics", "IoT"]),
    ("UI/UX Design & Figma Prototyping Workshop", "Technical Workshop", "All", ["UI/UX Design", "Web Dev"]),
    ("Cloud Architecture on AWS & Microservices", "Technical Workshop", "CSE", ["Cloud AWS", "Web Dev"]),
    ("Classical & Western Fusion Dance Night", "Cultural Fest", "All", ["Dance", "Music"]),
    ("Data Science with Python & Scikit-Learn", "Technical Workshop", "AI & ML", ["Data Science", "Python", "Neural Networks"])
]

def generate_events():
    events_file = os.path.join(DATASET_DIR, "events_dataset.csv")
    events = []
    base_date = datetime(2026, 8, 1)
    
    for idx, (title, category, dept, tags) in enumerate(EVENT_TITLES, 1):
        venue_info = random.choice(VENUES)
        capacity = venue_info["capacity"]
        event_date = base_date + timedelta(days=idx * 6)
        day_of_week = DAYS[event_date.weekday()]
        duration = random.choice([2, 3, 4, 6, 8, 24, 36])
        fee = 0 if random.random() > 0.4 else random.choice([50, 100, 150, 200, 300])
        speaker = random.choice(SPEAKER_TIERS)
        
        if idx <= 6:
            status = "Completed"
            registered = random.randint(int(capacity * 0.7), int(capacity * 1.1))
            turnout_pct = round(random.uniform(0.72, 0.94), 2)
            actual_turnout = int(registered * turnout_pct)
        elif idx <= 8:
            status = "Ongoing"
            registered = random.randint(int(capacity * 0.6), capacity)
            actual_turnout = int(registered * 0.85)
        else:
            status = "Upcoming"
            registered = random.randint(15, int(capacity * 0.8))
            actual_turnout = 0
            
        events.append({
            "event_id": f"EVT-{str(idx).zfill(3)}",
            "title": title,
            "category": category,
            "department": dept,
            "venue": venue_info["name"],
            "venue_capacity": capacity,
            "date": event_date.strftime("%Y-%m-%d"),
            "time": "10:00 AM",
            "day_of_week": day_of_week,
            "duration_hours": duration,
            "fee": fee,
            "speaker_tier": speaker,
            "tags": ";".join(tags),
            "status": status,
            "registered_count": registered,
            "actual_turnout": actual_turnout,
            "description": f"{title} hosted by Department of {dept} at KLS VDIT Haliyal. Open for students seeking hands-on learning and exposure."
        })
        
    with open(events_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=events[0].keys())
        writer.writeheader()
        writer.writerows(events)
    print(f"[OK] Generated {len(events)} events in {events_file}")
    return events

def generate_attendance_dataset():
    attendance_file = os.path.join(DATASET_DIR, "attendance_prediction_dataset.csv")
    records = []
    
    categories = ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    speaker_weights = {
        "Industry Expert (MNC)": 1.15,
        "Startup Founder": 1.10,
        "Academic Professor (IIT/NIT/VTU)": 1.02,
        "Alumni Mentor": 1.08,
        "Student Tech Lead": 0.95
    }
    category_base_turnout = {
        "Hackathon": 0.92,
        "Coding Contest": 0.88,
        "Cultural Fest": 0.94,
        "Technical Workshop": 0.84,
        "Seminar / Guest Lecture": 0.76,
        "Sports Meet": 0.89,
        "Webinar": 0.62
    }
    
    for i in range(1, 1501):
        cat = random.choice(categories)
        capacity = random.choice([60, 70, 120, 180, 350, 500, 600])
        day = random.choice(days)
        is_weekend = 1 if day in ["Saturday", "Sunday"] else 0
        duration = random.choice([2, 3, 4, 6, 8, 12, 24, 36])
        fee = random.choice([0, 0, 50, 100, 150, 200, 300])
        speaker = random.choice(list(speaker_weights.keys()))
        
        reg_ratio = random.uniform(0.6, 1.2)
        registered = max(20, min(int(capacity * reg_ratio), capacity + 50))
        
        base = category_base_turnout[cat]
        spk_mod = speaker_weights[speaker]
        weekend_mod = 1.05 if (is_weekend and cat in ["Cultural Fest", "Hackathon", "Sports Meet"]) else (0.94 if (is_weekend and cat == "Seminar / Guest Lecture") else 1.0)
        fee_mod = 1.08 if fee > 0 else 0.96
        dur_mod = 0.92 if (duration > 6 and cat not in ["Hackathon", "Cultural Fest"]) else 1.0
        
        noise = random.gauss(0, 0.04)
        turnout_pct = max(0.40, min(0.99, base * spk_mod * weekend_mod * fee_mod * dur_mod * 0.88 + noise))
        actual_attendance = max(10, min(int(registered * turnout_pct), capacity))
        turnout_pct = round(actual_attendance / registered, 4)
        
        records.append({
            "sample_id": f"ATT-{i}",
            "category": cat,
            "venue_capacity": capacity,
            "registered_count": registered,
            "duration_hours": duration,
            "fee": fee,
            "day_of_week": day,
            "is_weekend": is_weekend,
            "speaker_tier": speaker,
            "turnout_percentage": turnout_pct,
            "actual_attendance": actual_attendance
        })
        
    with open(attendance_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    print(f"[OK] Generated {len(records)} records in {attendance_file}")
    return records

POSITIVE_TEMPLATES = [
    "The hands-on session on {topic} was exceptional! The practical exercises really helped solidify the core concepts.",
    "Outstanding event organized by the Department of {dept}. The guest speaker explained everything with crystal clarity.",
    "Loved every minute of the {event}! Mentors were extremely supportive during debugging and problem-solving.",
    "Very well coordinated event. Venue, audio setup, and digital materials provided were top-notch.",
    "Great initiative by VDIT CSE(AI&ML) faculty. Looking forward to more deep dive workshops like this.",
    "Excellent real-world code demonstrations. The instructor answered all doubts with immense patience.",
    "Highly informative and interactive session. Gained immense clarity on career pathways and toolchains.",
    "Superb hackathon experience! Great competition, fantastic judging panel, and smooth QR check-in process."
]

NEUTRAL_TEMPLATES = [
    "The content was okay, but the session felt slightly rushed due to tight schedule constraints.",
    "Decent presentation on {topic}. Basic fundamentals were covered well, but needed more advanced topics.",
    "The workshop was average. Wi-Fi connectivity in the lab had intermittent dropouts.",
    "Good concepts discussed, but duration was somewhat long for a single day seminar.",
    "Event management was satisfactory, but seating arrangements could be improved slightly.",
    "Fair session overall. Slides were informative though practical time was a bit limited."
]

NEGATIVE_TEMPLATES = [
    "Disappointed with the audio acoustics in the hall; back benches could barely hear the speaker.",
    "Too much theoretical slides without sufficient live practical examples on {topic}.",
    "The event started almost 45 minutes late. Time management was poorly handled by organizers.",
    "Prerequisites were not communicated in advance, making it hard for junior students to follow along.",
    "Projector kept flickering throughout the live coding demonstration. Needs better lab maintenance.",
    "Rushed pace and speaker skipped crucial architectural explanations. Not worth the registration fee."
]

TOPICS = ["PyTorch Neural Networks", "FastAPI and Backend Architecture", "Robotics and Microcontrollers", "Cybersecurity Tools", "Fullstack Web Development", "Cloud Deployment on AWS", "Competitive Algorithms"]

def generate_feedback_dataset():
    feedback_file = os.path.join(DATASET_DIR, "student_feedback_dataset.csv")
    reviews = []
    aspects = ["Content Quality", "Speaker/Instructor", "Event Organization", "Venue & Facilities"]
    
    for i in range(1, 1201):
        topic = random.choice(TOPICS)
        dept = random.choice(["AI & ML", "CSE", "ECE"])
        event_name = f"{topic} Workshop"
        
        prob = random.random()
        if prob < 0.60:
            sentiment = "Positive"
            rating = random.choice([4, 5])
            template = random.choice(POSITIVE_TEMPLATES)
            aspect = random.choice(["Content Quality", "Speaker/Instructor", "Event Organization"])
        elif prob < 0.82:
            sentiment = "Neutral"
            rating = 3
            template = random.choice(NEUTRAL_TEMPLATES)
            aspect = random.choice(aspects)
        else:
            sentiment = "Negative"
            rating = random.choice([1, 2])
            template = random.choice(NEGATIVE_TEMPLATES)
            aspect = random.choice(["Venue & Facilities", "Event Organization", "Content Quality"])
            
        review_text = template.format(topic=topic, dept=dept, event=event_name)
        reviews.append({
            "feedback_id": f"FB-{str(i).zfill(4)}",
            "event_id": f"EVT-{str(random.randint(1, 10)).zfill(3)}",
            "review_text": review_text,
            "sentiment": sentiment,
            "rating": rating,
            "aspect": aspect
        })
        
    with open(feedback_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=reviews[0].keys())
        writer.writeheader()
        writer.writerows(reviews)
    print(f"[OK] Generated {len(reviews)} feedback samples in {feedback_file}")
    return reviews

if __name__ == "__main__":
    print("=" * 60)
    print("Generating Datasets for KLS VDIT Event Management System...")
    print("=" * 60)
    generate_students()
    generate_events()
    generate_attendance_dataset()
    generate_feedback_dataset()
    print("All datasets generated successfully!")
