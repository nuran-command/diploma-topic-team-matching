from app.models.enums import DevelopmentRole, UserRole

DEMO_PASSWORDS = {
    UserRole.DEPARTMENT_ADMIN: "DemoAdmin2026!",
    UserRole.SUPERVISOR: "DemoTeacher2026!",
    UserRole.STUDENT: "DemoStudent2026!",
}
DEMO_DOMAIN = "astanait.edu.kz"
DEMO_PROGRAMS = (("SE", "Software Engineering"), ("IT", "Information Technology"), ("CS", "Computer Science"))
DEMO_STUDENT_PROGRAMS = ("SE", "SE", "SE", "CS", "IT", "CS", "IT", "CS", "IT", "CS")
DEMO_ADMIN = ("demo.admin", "Demo Department Administrator")
DEMO_SUPERVISORS = (
    ("demo.supervisor.web", "Aigerim Sadykova", 2),
    ("demo.supervisor.data", "Dias Omarov", 3),
    ("demo.supervisor.systems", "Madina Beketova", 1),
)
DEMO_SUPERVISOR_PROFILES = (
    ("Software Engineering", "Supervises accessible web systems, API design and explainable student project matching.", ("Web Systems", "Software Engineering", "Educational Technology")),
    ("Data Science", "Supervises reproducible learning analytics and interpretable machine learning research prototypes.", ("Data Science", "Artificial Intelligence", "Educational Technology")),
    ("Computer Systems", "Supervises secure distributed services, sensor monitoring and mobile data dashboards.", ("Cybersecurity", "Internet of Things", "Software Engineering")),
)
DEMO_STUDENTS = (
    ("demo.student.backend", "Arman Ilyasov", DevelopmentRole.BACKEND, {"Python": 5, "FastAPI": 4, "PostgreSQL": 4, "Docker": 3}, ("Web Systems", "Software Engineering")),
    ("demo.student.frontend", "Amina Serikova", DevelopmentRole.FRONTEND, {"React": 5, "TypeScript": 4, "UI/UX Design": 4, "Git": 4}, ("Web Systems", "Educational Technology")),
    ("demo.student.ml", "Daniyar Alimov", DevelopmentRole.ML, {"Python": 5, "Machine Learning": 4, "PyTorch": 4, "Data Analysis": 4}, ("Artificial Intelligence", "Healthcare Technology")),
    ("demo.student.fullstack", "Dana Askarova", DevelopmentRole.FULLSTACK, {"React": 4, "Node.js": 4, "SQL": 4, "TypeScript": 3}, ("Web Systems", "Software Engineering")),
    ("demo.student.mobile", "Adil Nurpeisov", DevelopmentRole.MOBILE, {"Flutter": 5, "UI/UX Design": 3, "Git": 4, "Software Testing": 3}, ("Internet of Things", "Healthcare Technology")),
    ("demo.student.data", "Alina Zhaksybek", DevelopmentRole.ML, {"Python": 4, "Data Analysis": 5, "SQL": 4, "Machine Learning": 3}, ("Data Science", "Educational Technology")),
    ("demo.student.api", "Timur Esenov", DevelopmentRole.BACKEND, {"Java": 4, "SQL": 4, "Docker": 3, "Cybersecurity": 3}, ("Cybersecurity", "Software Engineering")),
    ("demo.student.ui", "Kamila Aitova", DevelopmentRole.FRONTEND, {"JavaScript": 4, "Vue": 4, "UI/UX Design": 5, "Software Testing": 3}, ("Educational Technology", "Web Systems")),
    ("demo.student.platform", "Miras Tulegenov", DevelopmentRole.FULLSTACK, {"Python": 4, "FastAPI": 3, "React": 3, "Docker": 4}, ("Internet of Things", "Web Systems")),
    ("demo.student.research", "Aruzhan Bolatova", DevelopmentRole.ML, {"Python": 3, "TensorFlow": 3, "Machine Learning": 3, "Data Analysis": 4}, ("Artificial Intelligence", "Data Science")),
)
DEMO_TOPICS = (
    ("Intelligent diploma topic and team matching", 0, "Rank diploma topics and complementary teammates using explainable multi-criteria scoring.", "A tested web system, scoring specification and comparison of ranking results.", 3, {"Python": 4, "FastAPI": 3, "React": 3}, (DevelopmentRole.BACKEND, DevelopmentRole.FRONTEND, DevelopmentRole.ML), ("Web Systems", "Software Engineering")),
    ("Accessible student project collaboration portal", 0, "Help students plan milestones and review project progress through an accessible interface.", "A responsive portal, usability study and automated API tests.", 2, {"React": 4, "TypeScript": 3, "UI/UX Design": 3}, (DevelopmentRole.FRONTEND, DevelopmentRole.BACKEND), ("Web Systems", "Educational Technology")),
    ("Explainable prediction of student learning outcomes", 1, "Compare interpretable models for identifying students who may need learning support.", "An anonymized experimental dataset, prediction API and explanation dashboard.", 3, {"Python": 4, "Data Analysis": 4, "Machine Learning": 3}, (DevelopmentRole.ML, DevelopmentRole.FRONTEND), ("Data Science", "Educational Technology")),
    ("Medical image triage research platform", 1, "Evaluate image classification models with transparent model limitations and human review.", "A research prototype, reproducible evaluation and model report.", 2, {"Python": 4, "PyTorch": 4, "Machine Learning": 4}, (DevelopmentRole.ML, DevelopmentRole.BACKEND), ("Artificial Intelligence", "Healthcare Technology")),
    ("Secure audit service for university applications", 2, "Record application events and investigate suspicious access patterns.", "An audit API, threat model and security test results.", 2, {"Java": 3, "SQL": 4, "Cybersecurity": 3}, (DevelopmentRole.BACKEND, DevelopmentRole.FRONTEND), ("Cybersecurity", "Software Engineering")),
    ("Campus IoT monitoring and mobile dashboard", 2, "Collect sensor readings and visualize campus resource usage on mobile devices.", "A sensor-data simulator, collection service and mobile dashboard.", 3, {"Flutter": 4, "Python": 3, "Docker": 3}, (DevelopmentRole.MOBILE, DevelopmentRole.BACKEND), ("Internet of Things", "Web Systems")),
)
