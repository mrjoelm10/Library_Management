import mysql.connector

print("Connecting to MySQL...")

db = mysql.connector.connect(
    host="localhost",
    port=3306,
    user="root",
    password="joel@2187",
    database="library_db"
)

cursor = db.cursor()

print("Database connected successfully!")

# Create table
cursor.execute("""
CREATE TABLE IF NOT EXISTS students (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100),
    age INT
)
""")

print("Table created successfully!")

# Insert record
cursor.execute(
    "INSERT INTO students (name, age) VALUES (%s, %s)",
    ("Akash", 20)
)

db.commit()

# Display records
cursor.execute("SELECT * FROM students")

for row in cursor.fetchall():
    print(row)

cursor.close()
db.close()